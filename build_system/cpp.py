from infrastructure import safe_path
from .diagnostics import CppDiagnostics,BuildResult
class CppBuild:
    def __init__(self,infrastructure,terminal):
        self.project=infrastructure.project;self.configuration=infrastructure.configuration;self.terminal=terminal
    def directories(self):
        root,_=self.project.require();name=self.configuration.get("build_dir","build");build=root if name in (".","") else safe_path(root,name)
        return root,build
    def command(self):
        _,build=self.directories();command=self.configuration.get("build_command","")
        if not command.strip():command="cmake --build . --config "+self.configuration.get("cpp_build_configuration","Release")
        return {"cwd":str(build),"executable":command,"arguments":[]}
    def build(self,cancel,report):
        cancel.check();command=self.command();code,output=self.terminal.run(command["cwd"],command["executable"],[],cancel,report)
        return BuildResult.create(code,output,CppDiagnostics)
