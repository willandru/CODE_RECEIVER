import os,time,shutil,subprocess
from pathlib import Path
from infrastructure import normalize_chat_url
class BuildMixin:
    def update_build_command(self):
        try:self.interface.set_build_command(self.build_manager.command(self.language_name))
        except Exception as error:self.interface.set_build_command(str(error))
    def find_brave_executable(self):
        for process in self.browser.psutil.process_iter(["name","exe"]):
            try:
                if str(process.info.get("name","")).casefold()=="brave.exe":
                    executable=process.info.get("exe")
                    if executable and Path(executable).is_file():return executable
            except Exception:pass
        executable=shutil.which("brave.exe")
        if executable:return executable
        roots=[os.environ.get("PROGRAMFILES",""),os.environ.get("PROGRAMFILES(X86)",""),os.environ.get("LOCALAPPDATA","")]
        for root in roots:
            if not root:continue
            candidate=Path(root)/"BraveSoftware"/"Brave-Browser"/"Application"/"brave.exe"
            if candidate.is_file():return str(candidate)
        raise FileNotFoundError("No se encontró la instalación de Brave")
    def prepare_build_browser(self,cancel,report,url):
        windows=self.browser.windows()
        if windows:
            handle=self.browser.handle if self.browser.authorized() else windows[0][0]
            report("Reutilizando ventana existente de Brave")
        else:
            executable=self.find_brave_executable()
            report("Abriendo Brave automáticamente")
            subprocess.Popen([executable,"--new-window",url],close_fds=True)
            deadline=time.monotonic()+25;handle=None
            while time.monotonic()<deadline:
                cancel.check();windows=self.browser.windows()
                if windows:
                    handle=windows[0][0];break
                if cancel.wait(.2):cancel.check()
            if handle is None:raise RuntimeError("Brave no abrió una ventana dentro del tiempo esperado")
        self.browser.authorize(handle);self.browser.activate();self.browser.wait_foreground(cancel,15);report("Brave preparado automáticamente")
    def send_build_diagnostics(self,result,cancel,report):
        if result.get("success") or result.get("category")!="compilation" or result.get("compiled") is True:return False,None
        diagnostics=str(result.get("compilation_diagnostics","")).strip()
        if not diagnostics:return False,None
        try:
            cancel.check();url=normalize_chat_url(self.configuration.get("chat_url",""))
            if not url:raise RuntimeError("No hay una URL de ChatGPT configurada para el proyecto")
            self.prepare_build_browser(cancel,report,url);report("Localizando conversación de ChatGPT");self.browser.focus_composer(cancel,report,url=url);report(f"Introduciendo {len(diagnostics)} caracteres de diagnóstico de compilación")
            transferred=self.browser.paste_text([diagnostics],cancel,report,.15)
            if transferred!=len(diagnostics):raise RuntimeError("La verificación del texto insertado no coincide")
            submission=self.submit_transfer(cancel,report)
            if not submission.get("confirmed"):raise RuntimeError(submission.get("message","No se confirmó el envío"))
            report("Errores de compilación enviados correctamente a ChatGPT");return True,None
        except InterruptedError:raise
        except Exception as error:
            message=str(error);self.logger.exception("No se pudieron enviar los errores de compilación");report(f"No se pudieron enviar los diagnósticos: {message}");return False,message
        finally:self.browser.clear_composer()
    def start_build(self):
        if self.closing or "build" in self.jobs:return
        self.ensure_idle();self.ensure_project();self.stop_scanner();self.deferred_version=None;language=self.language_name;mode=self.configuration.get("build_mode","build");label="BUILD & RUN" if mode=="build_run" else "BUILD";self.last_build=None;self.interface.build.set_output("");self.interface.build.copy_button.setEnabled(False);self.update_build_command();self.status(f"Iniciando {label} de {language}","busy","build")
        def work(cancel,report):
            cancel.check();result=self.build_manager.build(language,cancel,report);cancel.check()
            if not result.get("success") and result.get("category")=="compilation" and result.get("compilation_diagnostics") and result.get("compiled") is not True:
                sent,error=self.send_build_diagnostics(result,cancel,report);result["chat_sent"]=sent;result["chat_error"]=error
            else:
                result["chat_sent"]=False;result["chat_error"]=None
            return result
        def completed(result):
            self.last_build=result;self.interface.set_build_result(result);self.project.invalidate()
            if result.get("chat_sent"):
                self.status("BUILD fallido · Errores de compilación enviados a ChatGPT","error","build")
            elif result.get("chat_error"):
                self.status(f"BUILD finalizado · No se enviaron los diagnósticos: {result['chat_error']}","warning","build")
            elif result.get("success"):
                if result.get("run_executed"):message="BUILD correcto · RUN finalizado correctamente"
                elif result.get("launched"):
                    executable=Path(result["executable"]).name;message=f"BUILD correcto · {executable} iniciado" if result.get("process_running") else f"BUILD correcto · {executable} finalizó"
                else:message="BUILD completado"
                self.status(message,"success","build")
            elif result.get("category")=="interrupted":
                self.status("BUILD correcto · RUN interrumpido · Sin envío" if result.get("compiled") else "BUILD interrumpido · Sin envío","warning","build")
            elif result.get("compiled"):self.status("BUILD correcto · Error de ejecución RUN · Sin envío","warning","build")
            elif result.get("category")=="compilation":self.status("Error de compilación","error","build")
            else:self.status("BUILD finalizado · Diagnóstico local","warning","build")
        def failed(message):
            self.last_build={"success":False,"code":1,"output":str(message),"diagnostics":str(message),"compilation_diagnostics":"","category":"infrastructure","errors":1,"warnings":0};self.interface.set_build_result(self.last_build);self.logger.warning("BUILD local: %s",message);self.status(str(message),"warning","build")
        self.run("build","build",work,completed,failed)
    def copy_build_errors(self):
        if not self.last_build or not self.last_build.get("diagnostics"):raise RuntimeError("No hay errores disponibles")
        self.clipboard.write(self.last_build["diagnostics"]);self.status("Errores copiados manualmente","success","build")
