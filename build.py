import threading,logging
from infrastructure import Cancellation
from build_system.terminal import BuildTerminal
from build_system.diagnostics import CppDiagnostics,PythonDiagnostics,BuildResult
from build_system.artifacts import CMakeArtifacts
from build_system.cpp import CppBuild
from build_system.python_build import PythonBuild
class BuildManager:
    def __init__(self,infrastructure):
        self.clipboard=infrastructure.clipboard;self.terminal=BuildTerminal();self.engines={"C++":CppBuild(infrastructure,self.terminal),"Python":PythonBuild(infrastructure,self.terminal)};self.lock=threading.Lock();self.logger=logging.getLogger("CodeReceiver")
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
    def build(self,language,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        if not self.lock.acquire(blocking=False):raise RuntimeError("Ya existe una operación BUILD activa")
        try:
            cancel.check();engine=self.engine(language)
            try:result=engine.build(cancel,report)
            except InterruptedError:raise
            except Exception as error:
                self.logger.exception("Error operativo de BUILD")
                result={"success":False,"code":1,"output":str(error),"diagnostics":str(error),"compilation_diagnostics":"","category":"infrastructure","errors":1,"warnings":0}
            cancel.check()
            if result.get("compiled") is True and not result.get("success"):
                result["compilation_diagnostics"]="";result["category"]="execution"
            if result.get("category")=="compilation" and result.get("compilation_diagnostics"):
                self.copy_diagnostics(result,report)
            elif not result.get("success"):
                self.logger.info("BUILD local · categoría: %s · código: %s · %s",result.get("category","execution"),result.get("code"),result.get("diagnostics",""))
                report("Evento operativo registrado localmente · Sin envío a ChatGPT")
            report("BUILD finalizado correctamente" if result["success"] else "BUILD interrumpido" if result.get("category")=="interrupted" else "BUILD finalizado con errores")
            return result
        finally:self.lock.release()
    def close(self):self.terminal.close()
