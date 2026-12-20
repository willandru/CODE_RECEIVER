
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
            deadline=time.monotonic()+25
            handle=None
            while time.monotonic()<deadline:
                cancel.check()
                windows=self.browser.windows()
                if windows:
                    handle=windows[0][0]
                    break
                if cancel.wait(.2):cancel.check()
            if handle is None:raise RuntimeError("Brave no abrió una ventana dentro del tiempo esperado")
        self.browser.authorize(handle)
        self.browser.activate()
        self.browser.wait_foreground(cancel,15)
        report("Brave preparado automáticamente")
    def send_build_diagnostics(self,result,cancel,report):
        diagnostics=str(result.get("diagnostics","")).strip()
        if not diagnostics:return False,None
        try:
            url=normalize_chat_url(self.configuration.get("chat_url",""))
            if not url:raise RuntimeError("No hay una URL de ChatGPT configurada para el proyecto")
            self.prepare_build_browser(cancel,report,url)
            report("Localizando conversación de ChatGPT")
            self.browser.focus_composer(cancel,report,url=url)
            report(f"Introduciendo {len(diagnostics)} caracteres de diagnóstico")
            transferred=self.browser.paste_text([diagnostics],cancel,report,.15)
            if transferred!=len(diagnostics):raise RuntimeError("La verificación del texto insertado no coincide")
            submission=self.submit_transfer(cancel,report)
            if not submission.get("confirmed"):raise RuntimeError(submission.get("message","No se confirmó el envío"))
            report("Diagnósticos enviados correctamente a ChatGPT")
            return True,None
        except InterruptedError:raise
        except Exception as error:
            message=str(error)
            report(f"No se pudieron enviar los diagnósticos: {message}")
            return False,message
    def start_build(self):
        if self.closing or "build" in self.jobs:return
        self.ensure_idle();self.ensure_project();self.stop_scanner();self.deferred_version=None;language=self.language_name;self.last_build=None;self.interface.build.set_output("");self.interface.build.copy_button.setEnabled(False);self.update_build_command();self.status(f"Iniciando BUILD de {language}","busy","build")
        def work(cancel,report):
            cancel.check()
            result=self.build_manager.build(language,cancel,report)
            if not result.get("success") and result.get("diagnostics"):
                sent,error=self.send_build_diagnostics(result,cancel,report)
                result["chat_sent"]=sent
                result["chat_error"]=error
            return result
        def completed(result):
            self.last_build=result;self.interface.set_build_result(result);self.project.invalidate()
            if result.get("chat_sent"):
                self.status("BUILD fallido · Diagnósticos enviados automáticamente a ChatGPT","error","build")
            elif result.get("chat_error"):
                self.status(f"BUILD finalizado · No se enviaron los diagnósticos: {result['chat_error']}","warning","build")
            elif result.get("success"):
                if result.get("launched"):
                    executable=Path(result["executable"]).name;message=f"BUILD correcto · {executable} iniciado" if result.get("process_running") else f"BUILD correcto · {executable} finalizó"
                else:message="BUILD completado"
                self.status(message,"success","build")
            elif result.get("compiled"):self.status("Compilación correcta · Error al ejecutar","error","build")
            else:self.status("BUILD fallido","error","build")
        def failed(message):
            self.last_build={"success":False,"code":1,"output":str(message),"diagnostics":str(message),"errors":1,"warnings":0};self.interface.set_build_result(self.last_build);self.status(str(message),"error","build")
        self.run("build","build",work,completed,failed)
    def copy_build_errors(self):
        if not self.last_build or not self.last_build.get("diagnostics"):raise RuntimeError("No hay errores disponibles")
        self.clipboard.write(self.last_build["diagnostics"]);self.status("Errores copiados","success","build")
