
import threading
from infrastructure import Cancellation
from build_system.terminal import BuildTerminal
from build_system.diagnostics import CppDiagnostics,PythonDiagnostics,BuildResult
from build_system.artifacts import CMakeArtifacts
from build_system.cpp import CppBuild
from build_system.python_build import PythonBuild
class BuildManager:
    def __init__(self,infrastructure):
        self.clipboard=infrastructure.clipboard;self.terminal=BuildTerminal();self.engines={"C++":CppBuild(infrastructure,self.terminal),"Python":PythonBuild(infrastructure,self.terminal)};self.lock=threading.Lock()
    def engine(self,language):
        name=language if isinstance(language,str) else language.name
        if name not in self.engines:raise ValueError(f"BUILD no implementado para {name}")
        return self.engines[name]
    def command(self,language):return self.engine(language).command()
    def open_terminal(self,cwd):return self.terminal.open(cwd)
    def copy_diagnostics(self,result,report):
        diagnostics=result.get("diagnostics","")
        if not result.get("success") and diagnostics:
            try:self.clipboard.write(diagnostics);report("Diagnósticos copiados al portapapeles")
            except Exception as error:report(f"No fue posible copiar los diagnósticos: {error}")
    def build(self,language,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        if not self.lock.acquire(blocking=False):raise RuntimeError("Ya existe una operación BUILD activa")
        try:
            cancel.check();engine=self.engine(language)
            try:result=engine.build(cancel,report)
            except InterruptedError:raise
            except Exception as error:result={"success":False,"code":1,"output":str(error),"diagnostics":str(error),"errors":1,"warnings":0}
            self.copy_diagnostics(result,report);report("BUILD finalizado correctamente" if result["success"] else "BUILD finalizado con errores");return result
        finally:self.lock.release()
    def close(self):self.terminal.close()
