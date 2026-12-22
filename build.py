import threading,logging
from infrastructure import Cancellation
from build_system.terminal import BuildTerminal
from build_system.diagnostics import CppDiagnostics,PythonDiagnostics,BuildResult
from build_system.artifacts import CMakeArtifacts
from build_system.cpp import CppBuild
from build_system.python_build import PythonBuild
class BuildManager:
    def __init__(self,infrastructure):
        self.configuration=infrastructure.configuration;self.project=infrastructure.project;self.clipboard=infrastructure.clipboard;self.terminal=BuildTerminal();self.engines={"C++":CppBuild(infrastructure,self.terminal),"Python":PythonBuild(infrastructure,self.terminal)};self.lock=threading.Lock();self.logger=logging.getLogger("CodeReceiver")
    def engine(self,language):
        name=language if isinstance(language,str) else language.name
        if name not in self.engines:raise ValueError(f"BUILD no implementado para {name}")
        return self.engines[name]
    def command(self,language):return self.engine(language).command()
    def open_terminal(self,cwd):return self.terminal.open(cwd)
    def copy_diagnostics(self,result,report):
        diagnostics=result.get("compilation_diagnostics","")
        if not result.get("success") and diagnostics and result.get("category")=="compilation":
            try:self.clipboard.write(diagnostics);report("Errores de compilación copiados al portapapeles")
            except Exception as error:report(f"No fue posible copiar los diagnósticos: {error}")
    def execute_run(self,command,cwd,build_result,cancel,report):
        cancel.check();report("BUILD correcto · Iniciando RUN")
        try:
            code,output=self.terminal.run(cwd,command,[],cancel,report)
            interrupted=BuildResult.interrupted(code);success=code==0
            result={"success":success,"code":code,"output":output,"diagnostics":"" if success else "\n".join(output.splitlines()[-200:]),"compilation_diagnostics":"","category":"success" if success else "interrupted" if interrupted else "execution","errors":0 if success or interrupted else 1,"warnings":0}
        except InterruptedError:raise
        except Exception as error:
            self.logger.exception("Error operativo de RUN");result={"success":False,"code":1,"output":str(error),"diagnostics":str(error),"compilation_diagnostics":"","category":"execution","errors":1,"warnings":0}
        result.update(compiled=True,run_executed=True,run_command=command,build_code=build_result["code"],build_output=build_result.get("output",""),run_output=result["output"])
        result["output"]=build_result.get("output","")+"\n"+result["output"]
        return result
    def build(self,language,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        if not self.lock.acquire(blocking=False):raise RuntimeError("Ya existe una operación BUILD activa")
        try:
            cancel.check();engine=self.engine(language);configuration=self.configuration.snapshot();identifier=configuration.get("active_project");mode=configuration.get("build_mode","build");run_command=str(configuration.get("run_command","") or "")
            try:
                if not identifier or identifier!=self.project.identifier:raise RuntimeError("El proyecto activo no coincide con la configuración BUILD")
                if mode not in ("build","build_run"):raise ValueError("Modo BUILD inválido")
                if mode=="build_run" and (not run_command.strip() or "\n" in run_command or "\r" in run_command):raise ValueError("Configura un comando RUN de una sola línea")
                command=engine.command();self.logger.info("Proyecto: %s · Modo: %s · Directorio: %s · BUILD: %s",identifier,mode,command["cwd"],command["executable"])
                result=engine.build(cancel,report);cancel.check()
                if result.get("success") and mode=="build_run":
                    if identifier!=self.project.identifier or identifier!=self.configuration.get("active_project"):raise RuntimeError("El proyecto activo cambió antes de RUN")
                    result=self.execute_run(run_command,command["cwd"],result,cancel,report)
            except InterruptedError:raise
            except Exception as error:
                self.logger.exception("Error operativo de BUILD")
                result={"success":False,"code":1,"output":str(error),"diagnostics":str(error),"compilation_diagnostics":"","category":"infrastructure","errors":1,"warnings":0}
            cancel.check();result["build_mode"]=mode;result.setdefault("run_executed",False)
            if result.get("compiled") is True and not result.get("success"):
                result["compilation_diagnostics"]=""
                if result.get("category")!="interrupted":result["category"]="execution"
            if result.get("category")=="compilation" and result.get("compilation_diagnostics"):
                self.copy_diagnostics(result,report)
            elif not result.get("success"):
                self.logger.info("BUILD local · categoría: %s · código: %s · %s",result.get("category","execution"),result.get("code"),result.get("diagnostics",""))
                report("Evento operativo registrado localmente · Sin envío a ChatGPT")
            if result["success"]:report("BUILD & RUN finalizado correctamente" if result["run_executed"] else "BUILD finalizado correctamente")
            elif result.get("category")=="interrupted":report("Operación interrumpida")
            elif result["run_executed"]:report("BUILD correcto · RUN finalizado con errores")
            else:report("BUILD finalizado con errores")
            return result
        finally:self.lock.release()
    def close(self):self.terminal.close()
