import os,sys
from pathlib import Path
from infrastructure import safe_path,Cancellation,is_link
from python import PythonFilePolicy
from .diagnostics import PythonDiagnostics,BuildResult
class PythonBuild:
    def __init__(self,infrastructure,terminal):
        self.project=infrastructure.project;self.configuration=infrastructure.configuration;self.terminal=terminal
    def interpreter(self):
        root,_=self.project.require();configured=str(self.configuration.get("python_exe","") or "").strip()
        if configured:
            configured=os.path.expandvars(os.path.expanduser(configured));path=Path(configured)
            if path.is_absolute():
                if not path.is_file():raise FileNotFoundError(f"Intérprete Python no encontrado: {path}")
                return str(path)
            if "/" in configured or "\\" in configured:
                path=safe_path(root,configured)
                if not path.is_file():raise FileNotFoundError(f"Intérprete Python no encontrado: {path}")
                return str(path)
            return configured
        for folder in (".venv","venv"):
            candidate=root/folder/"Scripts"/"python.exe"
            if candidate.is_file():return str(candidate)
        candidate=Path(sys.executable)
        if candidate.name.casefold()=="pythonw.exe" and candidate.with_name("python.exe").is_file():candidate=candidate.with_name("python.exe")
        return str(candidate)
    def entry(self):
        name=PythonFilePolicy.validate(self.configuration.get("python_entry","main.py"))
        if not PythonFilePolicy.source(name):raise ValueError("El punto de entrada debe ser un archivo Python")
        path=self.project.resolve(name)
        if not path.is_file():raise FileNotFoundError(f"Punto de entrada no encontrado: {path}")
        return path
    def arguments(self):
        arguments=self.configuration.get("python_arguments",[])
        if not isinstance(arguments,list) or not all(isinstance(argument,str) for argument in arguments):raise ValueError("Los argumentos de Python deben ser una lista de cadenas")
        return arguments
    def command(self):
        root,_=self.project.require();return {"cwd":str(root),"executable":self.interpreter(),"arguments":["-u",str(self.entry()),*self.arguments()]}
    def validate(self,cancel,report):
        root,base=self.project.require();excluded={str(name).casefold() for name in self.configuration.get("exclude",[])};errors=[];count=0
        for directory,folders,files in os.walk(base,followlinks=False):
            cancel.check();folders[:]=[name for name in folders if name.casefold() not in excluded and not is_link(Path(directory)/name)]
            for filename in files:
                cancel.check()
                if not PythonFilePolicy.source(filename):continue
                path=Path(directory)/filename
                if is_link(path):continue
                name=path.relative_to(root).as_posix();count+=1
                try:PythonFilePolicy.validate_content(name,PythonFilePolicy.read(path))
                except Exception as error:errors.append(str(error));report(str(error))
        report(f"Validación Python: {count} archivos · {len(errors)} errores");output="\n".join(errors);return {"success":not errors,"code":1 if errors else 0,"output":output,"diagnostics":"\n".join(output.splitlines()[:200]),"files":count,"errors":len(errors),"warnings":0}
    def build(self,cancel,report):
        cancel.check();command=self.command();report("Validando proyecto Python");validation=self.validate(cancel,report)
        if not validation["success"]:return validation
        cancel.check();report(f"Intérprete: {command['executable']}");code,output=self.terminal.run(command["cwd"],command["executable"],command["arguments"],cancel,report);return BuildResult.create(code,output,PythonDiagnostics)
