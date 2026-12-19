import os,sys,re,time,json,uuid,base64,tempfile,subprocess,threading,ctypes
from pathlib import Path
from ctypes import wintypes
from infrastructure import Cancellation,write_json,atomic_write,normalize_text,safe_path,is_link
from python import PythonFilePolicy
class ConsoleInput:
    KEY_EVENT=1
    VK_F12=0x7B
    class KeyEvent(ctypes.Structure):
        _fields_=[("down",wintypes.BOOL),("repeat",wintypes.WORD),("key",wintypes.WORD),("scan",wintypes.WORD),("character",wintypes.WCHAR),("control",wintypes.DWORD)]
    @classmethod
    def send(cls,pid):
        class InputUnion(ctypes.Union):
            _fields_=[("key",cls.KeyEvent),("padding",ctypes.c_byte*16)]
        class InputRecord(ctypes.Structure):
            _fields_=[("type",wintypes.WORD),("event",InputUnion)]
        kernel=ctypes.WinDLL("kernel32",use_last_error=True);user=ctypes.WinDLL("user32",use_last_error=True)
        kernel.AttachConsole.argtypes=[wintypes.DWORD];kernel.AttachConsole.restype=wintypes.BOOL
        kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];kernel.CreateFileW.restype=wintypes.HANDLE
        kernel.WriteConsoleInputW.argtypes=[wintypes.HANDLE,ctypes.POINTER(InputRecord),wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)];kernel.WriteConsoleInputW.restype=wintypes.BOOL
        kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle.restype=wintypes.BOOL
        kernel.FreeConsole()
        if not kernel.AttachConsole(int(pid)):raise ctypes.WinError(ctypes.get_last_error())
        handle=None
        try:
            handle=kernel.CreateFileW("CONIN$",0xC0000000,3,None,3,0,None)
            if not handle or handle==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
            records=(InputRecord*2)();scan=user.MapVirtualKeyW(cls.VK_F12,0)
            for index,down in enumerate((True,False)):
                records[index].type=cls.KEY_EVENT;records[index].event.key=cls.KeyEvent(down,1,cls.VK_F12,scan,"\0",0)
            written=wintypes.DWORD()
            if not kernel.WriteConsoleInputW(handle,records,2,ctypes.byref(written)) or written.value!=2:raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if handle and handle!=ctypes.c_void_p(-1).value:kernel.CloseHandle(handle)
            kernel.FreeConsole()
class InteractiveTerminal:
    SCRIPT=r"""
$global:CRFolder='__FOLDER__'
$Host.UI.RawUI.WindowTitle='CodeReceiver - PowerShell'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$global:OutputEncoding=[Console]::OutputEncoding
function global:Invoke-CodeReceiverJob {
    $jobPath=Join-Path $global:CRFolder 'job.json'
    if(-not(Test-Path -LiteralPath $jobPath)){return}
    $j=Get-Content -LiteralPath $jobPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $log=Join-Path $global:CRFolder ($j.id+'.log')
    $started=Join-Path $global:CRFolder ($j.id+'.started')
    $result=Join-Path $global:CRFolder ($j.id+'.done')
    Remove-Item -LiteralPath $jobPath -ErrorAction Stop
    [IO.File]::WriteAllText($started,'1')
    $code=1
    try{
        Set-Location -LiteralPath $j.cwd -ErrorAction Stop
        $exe=Get-Command -Name $j.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
        $arguments=@($j.args)
        Write-Host ''
        Write-Host ('> '+$exe.Source+' '+($arguments -join ' ')) -ForegroundColor Cyan
        $global:LASTEXITCODE=0
        & $exe.Source @arguments 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath $log
        $code=[int]$global:LASTEXITCODE
    }
    catch{
        $_.ToString() | Tee-Object -FilePath $log -Append
        $code=1
    }
    finally{
        if($code -eq 0){Write-Host 'Proceso completado.' -ForegroundColor Green}
        else{Write-Host ('Proceso finalizado con error '+$code) -ForegroundColor Red}
        [IO.File]::WriteAllText($result+'.tmp',[string]$code)
        Move-Item -LiteralPath ($result+'.tmp') -Destination $result -Force
    }
}
try{
    Import-Module PSReadLine -ErrorAction Stop
    Set-PSReadLineKeyHandler -Key F12 -ScriptBlock {
        if(Test-Path -LiteralPath (Join-Path $global:CRFolder 'job.json')){
            $line=$null
            $cursor=0
            [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line,[ref]$cursor)
            if([string]::IsNullOrWhiteSpace($line)){
                [Microsoft.PowerShell.PSConsoleReadLine]::RevertLine()
                [Microsoft.PowerShell.PSConsoleReadLine]::Insert('Invoke-CodeReceiverJob')
                [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
            }
        }
    }
    [IO.File]::WriteAllText((Join-Path $global:CRFolder 'ready'),'1')
}
catch{
    [IO.File]::WriteAllText((Join-Path $global:CRFolder 'terminal.error'),$_.ToString())
}
Write-Host 'CodeReceiver - PowerShell interactivo' -ForegroundColor Cyan
Invoke-CodeReceiverJob
"""
    def __init__(self):
        self.process=None;self.folder=None;self.lock=threading.RLock();self.state_lock=threading.RLock();self.closed=False
    def running(self):
        with self.state_lock:return self.process is not None and self.process.poll() is None
    def launch(self):
        with self.state_lock:
            if self.closed:raise RuntimeError("Controlador de terminal cerrado")
            script=self.SCRIPT.replace("__FOLDER__",str(self.folder).replace("'","''"));encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii");self.process=subprocess.Popen(["powershell.exe","-NoLogo","-NoProfile","-NoExit","-EncodedCommand",encoded],creationflags=subprocess.CREATE_NEW_CONSOLE);return self.process
    def notify(self,process):
        interpreter=Path(sys.executable)
        if interpreter.name.casefold()=="pythonw.exe" and interpreter.with_name("python.exe").is_file():interpreter=interpreter.with_name("python.exe")
        result=subprocess.run([str(interpreter),str(Path(__file__).resolve()),"--console-input",str(process.pid)],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=5)
        if result.returncode!=0:
            message=result.stderr.decode("utf-8",errors="replace").strip();raise RuntimeError(message or "No se pudo comunicar con PowerShell")
    def read_log(self,path):
        if not path.is_file():return ""
        data=path.read_bytes()
        if data.startswith((b"\xff\xfe",b"\xfe\xff")):return normalize_text(data.decode("utf-16",errors="replace"))
        return normalize_text(data.decode("utf-8-sig",errors="replace"))
    def wait_started(self,process,started,done,cancel):
        deadline=time.monotonic()+15
        while not started.exists() and not done.exists():
            cancel.check()
            if process.poll() is not None:raise RuntimeError("PowerShell se cerró antes de iniciar")
            if time.monotonic()>=deadline:raise RuntimeError("PowerShell no inició el comando. Deja la terminal en un prompt vacío")
            cancel.wait(.05)
    def run(self,cwd,executable,arguments,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            cancel.check();cwd=Path(cwd).resolve(strict=True)
            if not cwd.is_dir():raise ValueError(f"Directorio inválido: {cwd}")
            if self.closed:raise RuntimeError("Controlador de terminal cerrado")
            existing=self.running()
            if not existing:self.folder=Path(tempfile.mkdtemp(prefix="CodeReceiver_terminal_"))
            folder=self.folder;identifier=uuid.uuid4().hex;log=folder/f"{identifier}.log";started=folder/f"{identifier}.started";done=folder/f"{identifier}.done";job=folder/"job.json";ready=folder/"ready";terminal_error=folder/"terminal.error"
            if job.exists():raise RuntimeError("PowerShell tiene una operación pendiente")
            write_json(job,{"id":identifier,"cwd":str(cwd),"exe":str(executable),"args":[str(arg) for arg in arguments]})
            try:
                if existing:
                    process=self.process
                    if terminal_error.exists():raise RuntimeError(self.read_log(terminal_error))
                    if not ready.exists():raise RuntimeError("PowerShell todavía no está preparado")
                    self.notify(process)
                else:process=self.launch()
                report(f"Ejecutando: {executable} {' '.join(map(str,arguments))}");self.wait_started(process,started,done,cancel)
                while not done.exists():
                    cancel.check()
                    if process.poll() is not None:raise RuntimeError("PowerShell se cerró durante la ejecución")
                    cancel.wait(.08)
                return int(done.read_text(encoding="utf-8-sig").strip()),self.read_log(log)
            except InterruptedError:
                self.stop();raise
            finally:
                if job.exists():
                    try:
                        pending=json.loads(job.read_text(encoding="utf-8"))
                        if pending.get("id")==identifier:job.unlink()
                    except (OSError,ValueError):pass
    def stop(self):
        with self.state_lock:process=self.process;self.process=None
        if process and process.poll() is None:
            try:subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=5)
            except Exception:
                try:process.kill()
                except OSError:pass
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
        report(f"Iniciando {path.name}");process=subprocess.Popen([str(path)],cwd=str(path.parent),creationflags=subprocess.CREATE_NEW_PROCESS_GROUP);time.sleep(.35);code=process.poll()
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
        self.clipboard=infrastructure.clipboard;self.terminal=InteractiveTerminal();self.engines={"C++":CppBuild(infrastructure,self.terminal),"Python":PythonBuild(infrastructure,self.terminal)};self.lock=threading.Lock()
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
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--console-input":
        try:ConsoleInput.send(int(sys.argv[2]))
        except Exception as error:
            if sys.stderr:sys.stderr.write(str(error))
            sys.exit(1)
    else:sys.exit(2)