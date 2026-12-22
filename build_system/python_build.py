from infrastructure import safe_path
from .diagnostics import PythonDiagnostics,BuildResult
class PythonBuild:
    def __init__(self,infrastructure,terminal):
        self.project=infrastructure.project;self.configuration=infrastructure.configuration;self.terminal=terminal
    def command(self):
        root,_=self.project.require();name=self.configuration.get("build_dir",".");cwd=root if name in (".","") else safe_path(root,name)
        command=self.configuration.get("build_command","")
        if not command.strip():command="python -u main.py";cwd=root
        return {"cwd":str(cwd),"executable":command,"arguments":[]}
    def build(self,cancel,report):
        cancel.check();command=self.command();code,output=self.terminal.run(command["cwd"],command["executable"],[],cancel,report)
        return BuildResult.create(code,output,PythonDiagnostics)
