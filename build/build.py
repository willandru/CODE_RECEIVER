import os,sys,re,time,json,base64,tempfile,subprocess,threading
from pathlib import Path
from infrastructure import Cancellation,atomic_write,normalize_text,safe_path,is_link
from python import PythonFilePolicy
class BuildTerminal:
    SCRIPT=r"""
$job=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('__JOB__')) | ConvertFrom-Json
$Host.UI.RawUI.WindowTitle=$job.title
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[Console]::OutputEncoding
$ErrorActionPreference='Continue'
$code=1
try{
    Set-Location -LiteralPath $job.cwd -ErrorAction Stop
    $exe=Get-Command -Name $job.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
    $arguments=@($job.args)
    Write-Host ('PS '+(Get-Location).Path+'> '+$exe.Source+' '+($arguments -join ' ')) -ForegroundColor Cyan
    $global:LASTEXITCODE=0
    & $exe.Source @arguments 2>&1 | ForEach-Object {
        if($_ -is [System.Management.Automation.ErrorRecord]){
            $text=$_.ToString()
            Write-Host $text -ForegroundColor Red
        }
        else{
            $text=$_.ToString()
            if($text -match '\berror\b|fatal error|Traceback|Exception'){Write-Host $text -ForegroundColor Red}
            elseif($text -match '\bwarning\b'){Write-Host $text -ForegroundColor Yellow}
            else{Write-Host $text}
        }
        [System.IO.File]::AppendAllText($job.log,$text+[Environment]::NewLine,[System.Text.UTF8Encoding]::new($false))
    }
    $code=[int]$global:LASTEXITCODE
}
catch{
    $text=$_.ToString()
    Write-Host $text -ForegroundColor Red
    [System.IO.File]::AppendAllText($job.log,$text+[Environment]::NewLine,[System.Text.UTF8Encoding]::new($false))
    $code=1
}
if($code -eq 0){Write-Host 'Proceso completado.' -ForegroundColor Green}
else{Write-Host ('Proceso finalizado con codigo '+$code) -ForegroundColor Red}
exit $code
"""
    def __init__(self):
        self.process=None;self.lock=threading.RLock();self.state_lock=threading.RLock();self.closed=False
    def running(self):
        with self.state_lock:return self.process is not None and self.process.poll() is None
    def read_log(self,path):
        if not path.is_file():return ""
        data=path.read_bytes()
        if data.startswith((b"\xff\xfe",b"\xfe\xff")):return normalize_text(data.decode("utf-16",errors="replace"))
        return normalize_text(data.decode("utf-8-sig",errors="replace"))
    def run(self,cwd,executable,arguments,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            cancel.check();cwd=Path(cwd).resolve(strict=True)
            if not cwd.is_dir():raise ValueError(f"Directorio inválido: {cwd}")
            with tempfile.TemporaryDirectory(prefix="CodeReceiver_build_") as directory:
                log=Path(directory)/"output.log";job={"cwd":str(cwd),"exe":str(executable),"args":[str(argument) for argument in arguments],"log":str(log),"title":f"{cwd.name} - {Path(executable).stem}"};payload=base64.b64encode(json.dumps(job,ensure_ascii=False).encode("utf-8")).decode("ascii");script=self.SCRIPT.replace("__JOB__",payload);encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
                with self.state_lock:
                    if self.closed:raise RuntimeError("Controlador BUILD cerrado")
                    process=subprocess.Popen(["powershell.exe","-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",encoded],cwd=str(cwd),creationflags=subprocess.CREATE_NEW_CONSOLE,close_fds=True);self.process=process
                report(f"Ejecutando: {executable} {subprocess.list2cmdline(job['args'])}")
                try:
                    while process.poll() is None:
                        cancel.check()
                        if cancel.wait(.08):cancel.check()
                    cancel.check();code=process.returncode;output=self.read_log(log)
                    if code!=0 and not output:output=f"El proceso {executable} finalizó con código {code} sin generar diagnósticos."
                    return code,output
                except InterruptedError:
                    self.stop();raise
                finally:
                    with self.state_lock:
                        if self.process is process:self.process=None
    def stop(self):
        with self.state_lock:process=self.process
        if process is None or process.poll() is not None:return
        try:subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,timeout=5,check=False)
        except Exception:pass
        if process.poll() is None:
            try:process.kill()
            except OSError:pass
        try:process.wait(timeout=3)
        except subprocess.TimeoutExpired:pass
    def close(self):
        with self.state_lock:self.closed=True
        self.stop()
class CppDiagnostics:
    FILE_PATTERN=re.compile(r'\.(?:cpp|hpp)(?=[\s(:]|$)',re.I)
    OTHER_FILE_PATTERN=re.compile(r'\.(?:cxx|cc|c|hxx|hh|h|inl|ipp|tpp|ixx|cppm)(?=[\s(:]|$)',re.I)
    ERROR_PATTERN=re.compile(r'\berror\b|\bfatal error\b|CMake Error|LNK\d{4}|MSB\d{4}|\berror\s+C\d{4}',re.I)
    WARNING_PATTERN=re.compile(r'\bwarning\b|\badvertencia\b',re.I)
    MAX_LINES=200
    @classmethod
    def extract(cls,output):
        lines=normalize_text(output).splitlines();start=next((index for index,line in enumerate(lines) if cls.FILE_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.OTHER_FILE_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.ERROR_PATTERN.search(line)),max(0,len(lines)-cls.MAX_LINES))
        return "\n".join(lines[start:start+cls.MAX_LINES]).strip()
    @classmethod
    def statistics(cls,output):
        lines=normalize_text(output).splitlines();return {"errors":sum(bool(cls.ERROR_PATTERN.search(line)) for line in lines),"warnings":sum(bool(cls.WARNING_PATTERN.search(line)) for line in lines)}
class PythonDiagnostics:
    TRACEBACK_PATTERN=re.compile(r"Traceback \(most recent call last\):")
    FILE_PATTERN=re.compile(r'File\s+["\'].+?\.pyw?["\'],\s+line\s+\d+',re.I)
    ERROR_PATTERN=re.compile(r"^\s*(?:[\w.]*Error|[\w.]*Exception|KeyboardInterrupt|SystemExit)\s*(?::|$)",re.M)
    WARNING_PATTERN=re.compile(r"\b\w*Warning\b",re.I)
    MAX_LINES=200
    @classmethod
    def extract(cls,output):
        lines=normalize_text(output).splitlines();start=next((index for index,line in enumerate(lines) if cls.TRACEBACK_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.FILE_PATTERN.search(line)),max(0,len(lines)-cls.MAX_LINES))
        selected=lines[start:]
        if len(selected)>cls.MAX_LINES:selected=selected[:20]+["..."]+selected[-(cls.MAX_LINES-21):]
        return "\n".join(selected).strip()
    @classmethod
    def statistics(cls,output):return {"errors":len(cls.ERROR_PATTERN.findall(output)),"warnings":len(cls.WARNING_PATTERN.findall(output))}
class BuildResult:
    @staticmethod
    def create(code,output,diagnostics,**extra):
        output=normalize_text(output);success=code==0;statistics=diagnostics.statistics(output);message="" if success else diagnostics.extract(output)
        if not success and statistics["errors"]==0:statistics["errors"]=1
        result={"success":success,"code":code,"output":output,"diagnostics":message,**statistics};result.update(extra);return result
class CMakeArtifacts:
    def __init__(self,configuration):self.configuration=configuration
    def query(self,build):
        path=build/".cmake"/"api"/"v1"/"query"/"codemodel-v2";fresh=not path.exists()
        if fresh:atomic_write(path,b"")
        return fresh
    def reply_directory(self,build):return build/".cmake"/"api"/"v1"/"reply"
    def read(self,path):return json.loads(path.read_text(encoding="utf-8-sig"))
    def index(self,build):
        folder=self.reply_directory(build);indices=sorted(folder.glob("index-*.json"),key=lambda path:path.name,reverse=True)
        if not indices:return None
        try:
            data=self.read(indices[0]);filename=data.get("reply",{}).get("codemodel-v2",{}).get("jsonFile")
            if filename and (folder/filename).is_file():return folder/filename
        except (OSError,ValueError):pass
        return None
    def project_name(self,root,build):
        cache=build/"CMakeCache.txt"
        if cache.is_file():
            text=cache.read_text(encoding="utf-8",errors="replace");match=re.search(r"^CMAKE_PROJECT_NAME:[^=]+=(.+)$",text,re.M)
            if match:return match.group(1).strip()
        return root.name
    def artifacts(self,build):
        index=self.index(build)
        if not index:return []
        model=self.read(index);configurations=model.get("configurations",[]);configuration=str(self.configuration.get("cpp_build_configuration","Release")).casefold();selected=next((item for item in configurations if str(item.get("name","")).casefold()==configuration),None)
        if selected is None and len(configurations)==1:selected=configurations[0]
        if selected is None:return []
        result=[];seen=set()
        for reference in selected.get("targets",[]):
            filename=reference.get("jsonFile")
            if not filename:continue
            target=self.read(index.parent/filename)
            if target.get("type")!="EXECUTABLE":continue
            for artifact in target.get("artifacts",[]):
                value=artifact.get("path")
                if not value:continue
                path=Path(value);path=(path if path.is_absolute() else build/path).resolve()
                if path.suffix.casefold()!=".exe" or not path.is_file():continue
                identity=str(path).casefold()
                if identity in seen:continue
                seen.add(identity);result.append({"name":target.get("name",reference.get("name",path.stem)),"path":path})
        return result
    def from_output(self,build,output):
        result=[];seen=set()
        for line in normalize_text(output).splitlines():
            match=re.search(r'->\s*(.+?\.exe)"?\s*$',line,re.I)
            if not match:continue
            path=Path(match.group(1).strip().strip('"'));path=(path if path.is_absolute() else build/path).resolve()
            if not path.is_file():continue
            identity=str(path).casefold()
            if identity in seen:continue
            seen.add(identity);result.append({"name":path.stem,"path":path})
        return result
    def locate(self,root,build,output):
        candidates=self.artifacts(build) or self.from_output(build,output);expected=[self.project_name(root,build),self.configuration.get("project_name",""),root.name]
        if not candidates:raise FileNotFoundError("Compilación correcta, pero no se encontró un ejecutable generado por CMake")
        for name in expected:
            if not name:continue
            matches=[item["path"] for item in candidates if item["name"].casefold()==name.casefold() or item["path"].stem.casefold()==name.casefold()]
            if len(matches)==1:return matches[0]
        if len(candidates)==1:return candidates[0]["path"]
        raise RuntimeError("No se pudo identificar el ejecutable principal:\n"+"\n".join(str(item["path"]) for item in candidates))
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
class BuildManager:
    def __init__(self,infrastructure):
        self.clipboard=infrastructure.clipboard;self.terminal=BuildTerminal();self.engines={"C++":CppBuild(infrastructure,self.terminal),"Python":PythonBuild(infrastructure,self.terminal)};self.lock=threading.Lock()
    def engine(self,language):
        name=language if isinstance(language,str) else language.name
        if name not in self.engines:raise ValueError(f"BUILD no implementado para {name}")
        return self.engines[name]
    def command(self,language):return self.engine(language).command()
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