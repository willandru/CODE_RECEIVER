
import os,time,json,base64,tempfile,subprocess,threading,shutil
from pathlib import Path
from infrastructure import Cancellation,normalize_text
class BuildTerminal:
    SCRIPT=r"""
$state=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('__STATE__')) | ConvertFrom-Json
$Host.UI.RawUI.WindowTitle='CodeReceiver - BUILD'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[Console]::OutputEncoding
$ErrorActionPreference='Continue'
[System.IO.File]::WriteAllText($state.ready,'ready',[System.Text.Encoding]::ASCII)
Write-Host 'CodeReceiver BUILD - Consola persistente' -ForegroundColor Cyan
Write-Host 'Esperando operaciones...' -ForegroundColor DarkGray
while($true){
    if(Test-Path -LiteralPath $state.request){
        try{
            Move-Item -LiteralPath $state.request -Destination $state.processing -Force -ErrorAction Stop
            $job=Get-Content -LiteralPath $state.processing -Raw | ConvertFrom-Json
            $code=1
            try{
                Set-Location -LiteralPath $job.cwd -ErrorAction Stop
                $Host.UI.RawUI.WindowTitle=$job.title
                $exe=Get-Command -Name $job.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
                $arguments=@($job.args)
                Write-Host ''
                Write-Host ('PS '+(Get-Location).Path+'> '+$exe.Source+' '+($arguments -join ' ')) -ForegroundColor Cyan
                $global:LASTEXITCODE=0
                & $exe.Source @arguments 2>&1 | ForEach-Object {
                    $line=$_.ToString()
                    if($_ -is [System.Management.Automation.ErrorRecord]){
                        Write-Host $line -ForegroundColor Red
                    }
                    elseif($line -match '\berror\b|fatal error|Traceback|Exception'){
                        Write-Host $line -ForegroundColor Red
                    }
                    elseif($line -match '\bwarning\b'){
                        Write-Host $line -ForegroundColor Yellow
                    }
                    else{
                        Write-Host $line
                    }
                    [System.IO.File]::AppendAllText($job.log,$line+[Environment]::NewLine,[System.Text.UTF8Encoding]::new($false))
                }
                $code=[int]$global:LASTEXITCODE
            }
            catch{
                $line=$_.ToString()
                Write-Host $line -ForegroundColor Red
                [System.IO.File]::AppendAllText($job.log,$line+[Environment]::NewLine,[System.Text.UTF8Encoding]::new($false))
                $code=1
            }
            if($code -eq 0){
                Write-Host 'BUILD completado correctamente.' -ForegroundColor Green
            }
            else{
                Write-Host ('BUILD finalizado con codigo '+$code) -ForegroundColor Red
            }
            [System.IO.File]::WriteAllText($job.done,[string]$code,[System.Text.Encoding]::ASCII)
            Remove-Item -LiteralPath $state.processing -Force -ErrorAction SilentlyContinue
            $Host.UI.RawUI.WindowTitle='CodeReceiver - BUILD'
            Write-Host 'Esperando siguiente BUILD...' -ForegroundColor DarkGray
        }
        catch{
            Write-Host ('Error en controlador BUILD: '+$_.ToString()) -ForegroundColor Red
            if(Test-Path -LiteralPath $state.processing){
                Remove-Item -LiteralPath $state.processing -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Start-Sleep -Milliseconds 100
}
"""
    def __init__(self):
        self.process=None
        self.lock=threading.RLock()
        self.state_lock=threading.RLock()
        self.closed=False
        self.directory=Path(tempfile.mkdtemp(prefix="CodeReceiver_BUILD_"))
        self.request=self.directory/"request.json"
        self.processing=self.directory/"processing.json"
        self.ready=self.directory/"ready.txt"
        self.done=self.directory/"finished.code"
        self.log=self.directory/"output.log"
        self.state={"request":str(self.request),"processing":str(self.processing),"ready":str(self.ready)}
    def running(self):
        with self.state_lock:
            return self.process is not None and self.process.poll() is None
    def ensure_process(self,cwd):
        with self.state_lock:
            if self.closed:raise RuntimeError("Controlador BUILD cerrado")
            if self.process is not None and self.process.poll() is None:return self.process
            self.ready.unlink(missing_ok=True)
            payload=base64.b64encode(json.dumps(self.state).encode("utf-8")).decode("ascii")
            script=self.SCRIPT.replace("__STATE__",payload)
            encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
            process=subprocess.Popen(
                ["powershell.exe","-NoLogo","-NoProfile","-ExecutionPolicy","Bypass","-EncodedCommand",encoded],
                cwd=str(cwd),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                close_fds=True
            )
            self.process=process
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if self.ready.is_file():return process
            if process.poll() is not None:
                raise RuntimeError(f"PowerShell terminó durante el inicio: código {process.returncode}")
            time.sleep(.05)
        self.stop()
        raise RuntimeError("PowerShell no inicializó el controlador BUILD")
    def read_log(self,path):
        if not path.is_file():return ""
        data=path.read_bytes()
        if data.startswith((b"\xff\xfe",b"\xfe\xff")):return normalize_text(data.decode("utf-16",errors="replace"))
        return normalize_text(data.decode("utf-8-sig",errors="replace"))
    def run(self,cwd,executable,arguments,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            cancel.check()
            cwd=Path(cwd).resolve(strict=True)
            if not cwd.is_dir():raise ValueError(f"Directorio inválido: {cwd}")
            process=self.ensure_process(cwd)
            cancel.check()
            self.done.unlink(missing_ok=True)
            self.log.unlink(missing_ok=True)
            self.processing.unlink(missing_ok=True)
            job={
                "cwd":str(cwd),
                "exe":str(executable),
                "args":[str(argument) for argument in arguments],
                "log":str(self.log),
                "done":str(self.done),
                "title":f"CodeReceiver BUILD - {cwd.name}"
            }
            temporary=self.directory/"request.tmp"
            temporary.write_text(json.dumps(job,ensure_ascii=False),encoding="utf-8")
            temporary.replace(self.request)
            report(f"Ejecutando en consola BUILD persistente: {executable} {subprocess.list2cmdline(job['args'])}")
            try:
                while not self.done.is_file():
                    cancel.check()
                    if process.poll() is not None:
                        output=self.read_log(self.log)
                        raise RuntimeError(output or f"PowerShell terminó inesperadamente con código {process.returncode}")
                    if cancel.wait(.08):cancel.check()
                deadline=time.monotonic()+2
                code=None
                while time.monotonic()<deadline:
                    try:
                        code=int(self.done.read_text(encoding="ascii").strip())
                        break
                    except (OSError,ValueError):
                        time.sleep(.025)
                if code is None:raise RuntimeError("No se pudo leer el resultado de BUILD")
                output=self.read_log(self.log)
                if code!=0 and not output:
                    output=f"El proceso {executable} finalizó con código {code} sin generar diagnósticos."
                report("BUILD finalizado · Consola persistente disponible")
                return code,output
            except InterruptedError:
                self.stop()
                raise
    def stop(self):
        with self.state_lock:
            process=self.process
            self.process=None
        if process is None or process.poll() is not None:return
        try:
            subprocess.run(
                ["taskkill","/PID",str(process.pid),"/T","/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=5,
                check=False
            )
        except Exception:
            pass
        if process.poll() is None:
            try:process.kill()
            except OSError:pass
        try:process.wait(timeout=3)
        except subprocess.TimeoutExpired:pass
    def close(self):
        with self.state_lock:self.closed=True
        self.stop()
        try:shutil.rmtree(self.directory,ignore_errors=True)
        except Exception:pass
