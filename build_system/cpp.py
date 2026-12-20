import time,subprocess
from pathlib import Path
from infrastructure import safe_path,Cancellation
from .artifacts import CMakeArtifacts
from .diagnostics import CppDiagnostics,BuildResult
class CppBuild:
    def __init__(self,infrastructure,terminal):
        self.project=infrastructure.project;self.configuration=infrastructure.configuration;self.terminal=terminal;self.artifacts=CMakeArtifacts(self.configuration)
    def directories(self):
        root,_=self.project.require();name=self.configuration.get("build_dir","build");build=root if name in (".","") else safe_path(root,name)
        if build.exists() and not build.is_dir():raise ValueError(f"Directorio BUILD inválido: {build}")
        return root,build
    def command(self):
        _,build=self.directories();configuration=self.configuration.get("cpp_build_configuration","Release");return {"cwd":str(build),"executable":"cmake","arguments":["--build",".","--config",configuration]}
    def configure(self,cancel,report):
        root,build=self.directories()
        if not (root/"CMakeLists.txt").is_file():raise FileNotFoundError(f"CMakeLists.txt no encontrado en {root}")
        build.mkdir(parents=True,exist_ok=True);configuration=self.configuration.get("cpp_build_configuration","Release");arguments=["-S",str(root),"-B",str(build),f"-DCMAKE_BUILD_TYPE={configuration}"];generator=self.configuration.get("cpp_cmake_generator","")
        if generator and not (build/"CMakeCache.txt").is_file():arguments.extend(["-G",generator])
        report("Configurando proyecto CMake");return self.terminal.run(root,"cmake",arguments,cancel,report)
    def launch(self,path,cancel,report):
        cancel.check();path=Path(path).resolve(strict=True)
        if not path.is_file() or path.suffix.casefold()!=".exe":raise ValueError(f"Ejecutable inválido: {path}")
        report(f"Iniciando {path.name} en consola independiente")
        process=subprocess.Popen([str(path)],cwd=str(path.parent),creationflags=subprocess.CREATE_NEW_CONSOLE,close_fds=True);time.sleep(.35);code=process.poll()
        if code is not None and code!=0:raise RuntimeError(f"{path.name} terminó inmediatamente con código {code}")
        return {"executable":str(path),"pid":process.pid,"launched":True,"process_running":code is None}
    def build(self,cancel,report):
        root,build=self.directories();cancel.check();fresh=self.artifacts.query(build);output=""
        if not (build/"CMakeCache.txt").is_file() or fresh or not self.artifacts.index(build):
            code,output=self.configure(cancel,report)
            if code!=0:return BuildResult.create(code,output,CppDiagnostics,compiled=False,launched=False)
        cancel.check();command=self.command();report("Compilando proyecto C++");code,build_output=self.terminal.run(command["cwd"],command["executable"],command["arguments"],cancel,report);output="\n".join(part for part in (output,build_output) if part)
        if code!=0:return BuildResult.create(code,output,CppDiagnostics,compiled=False,launched=False)
        result=BuildResult.create(0,output,CppDiagnostics,compiled=True,launched=False)
        try:
            path=self.artifacts.locate(root,build,build_output);result.update(self.launch(path,cancel,report));report(f"BUILD correcto · {path.name} iniciado" if result["process_running"] else f"BUILD correcto · {path.name} finalizó");return result
        except InterruptedError:raise
        except Exception as error:
            message=str(error);result.update(success=False,code=1,diagnostics=message,output=output+"\n"+message,errors=result["errors"]+1);return result
