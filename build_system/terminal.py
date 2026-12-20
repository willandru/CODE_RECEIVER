
import os,sys,re,time,json,base64,tempfile,subprocess,threading
from pathlib import Path
from infrastructure import Cancellation,normalize_text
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
[System.IO.File]::WriteAllText($job.done,[string]$code,[System.Text.Encoding]::ASCII)
"""
    def __init__(self):
        self.process=None
        self.lock=threading.RLock()
        self.state_lock=threading.RLock()
        self.closed=False
        self.processes=[]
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
            cancel.check()
            cwd=Path(cwd).resolve(strict=True)
            if not cwd.is_dir():raise ValueError(f"Directorio inválido: {cwd}")
            with tempfile.TemporaryDirectory(prefix="CodeReceiver_build_") as directory:
                log=Path(directory)/"output.log"
                done=Path(directory)/"finished.code"
                job={"cwd":str(cwd),"exe":str(executable),"args":[str(argument) for argument in arguments],"log":str(log),"done":str(done),"title":f"{cwd.name} - {Path(executable).stem}"}
                payload=base64.b64encode(json.dumps(job,ensure_ascii=False).encode("utf-8")).decode("ascii")
                script=self.SCRIPT.replace("__JOB__",payload)
                encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
                with self.state_lock:
                    if self.closed:raise RuntimeError("Controlador BUILD cerrado")
                    process=subprocess.Popen(["powershell.exe","-NoLogo","-NoProfile","-NoExit","-EncodedCommand",encoded],cwd=str(cwd),creationflags=subprocess.CREATE_NEW_CONSOLE,close_fds=True)
                    self.process=process
                report(f"Ejecutando: {executable} {subprocess.list2cmdline(job['args'])}")
                try:
                    while not done.is_file():
                        cancel.check()
                        if process.poll() is not None:
                            output=self.read_log(log)
                            raise RuntimeError(output or f"PowerShell terminó inesperadamente con código {process.returncode}")
                        if cancel.wait(.08):cancel.check()
                    code=int(done.read_text(encoding="ascii").strip())
                    output=self.read_log(log)
                    if code!=0 and not output:output=f"El proceso {executable} finalizó con código {code} sin generar diagnósticos."
                    with self.state_lock:
                        if process not in self.processes:self.processes.append(process)
                    report("Consola BUILD disponible · PowerShell permanece abierto")
                    return code,output
                except InterruptedError:
                    self.stop()
                    raise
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
