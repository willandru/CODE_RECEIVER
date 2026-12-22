import os,sys,time,json,base64,tempfile,subprocess,threading,shutil,ctypes,uuid
from pathlib import Path
from infrastructure import Cancellation,normalize_text
class BuildTerminal:
    SCRIPT=r"""
$global:CRState=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('__STATE__')) | ConvertFrom-Json
$Host.UI.RawUI.WindowTitle=$global:CRState.title
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[Console]::OutputEncoding
$global:CRRunning=$false
Import-Module PSReadLine -ErrorAction Stop
Add-Type -Namespace CodeReceiver -Name NativeMethods -MemberDefinition '[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern System.IntPtr GetConsoleWindow();'
function global:prompt {
    $success=$?
    $nativeCode=$global:LASTEXITCODE
    if($global:CRRunning){
        $global:CRRunning=$false
        $code=0
        if(!$success){
            if($null -ne $nativeCode -and $nativeCode -ne 0){$code=$nativeCode}
            else{$code=1}
        }
        try{
            Stop-Transcript -ErrorAction Stop | Out-Null
            Remove-Item -LiteralPath $global:CRState.processing -Force -ErrorAction SilentlyContinue
            [System.IO.File]::WriteAllText($global:CRState.done,[string]$code,[System.Text.Encoding]::ASCII)
        }
        catch{
            [System.IO.File]::WriteAllText($global:CRState.rejected,$_.ToString())
        }
    }
    "PS $($executionContext.SessionState.Path.CurrentLocation)> "
}
Set-PSReadLineKeyHandler -Key F12 -ScriptBlock {
    $line=$null
    $cursor=0
    [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line,[ref]$cursor)
    if(!(Test-Path -LiteralPath $global:CRState.request)){return}
    if(![string]::IsNullOrWhiteSpace($line)){
        [System.IO.File]::WriteAllText($global:CRState.rejected,'La terminal contiene un comando pendiente')
        return
    }
    try{
        Move-Item -LiteralPath $global:CRState.request -Destination $global:CRState.processing -Force -ErrorAction Stop
        $job=Get-Content -LiteralPath $global:CRState.processing -Raw -Encoding UTF8 | ConvertFrom-Json
        Set-Location -LiteralPath $job.cwd -ErrorAction Stop
        Start-Transcript -LiteralPath $global:CRState.log -Force -ErrorAction Stop | Out-Null
        $global:LASTEXITCODE=0
        $global:CRRunning=$true
        [Microsoft.PowerShell.PSConsoleReadLine]::Insert([string]$job.command)
        [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
    }
    catch{
        $global:CRRunning=$false
        Stop-Transcript -ErrorAction SilentlyContinue | Out-Null
        Remove-Item -LiteralPath $global:CRState.processing -Force -ErrorAction SilentlyContinue
        [System.IO.File]::WriteAllText($global:CRState.rejected,$_.ToString())
    }
}
$hwnd=[CodeReceiver.NativeMethods]::GetConsoleWindow()
[System.IO.File]::WriteAllText($global:CRState.window,[string]$hwnd.ToInt64(),[System.Text.Encoding]::ASCII)
[System.IO.File]::WriteAllText($global:CRState.ready,'ready',[System.Text.Encoding]::ASCII)
"""
    INPUT_SCRIPT=r"""
import sys,ctypes
from ctypes import wintypes
k=ctypes.WinDLL("kernel32",use_last_error=True)
class Record(ctypes.Structure):
    _fields_=[("type",ctypes.c_ushort),("padding",ctypes.c_ushort),("down",wintypes.BOOL),("repeat",ctypes.c_ushort),("vk",ctypes.c_ushort),("scan",ctypes.c_ushort),("char",ctypes.c_ushort),("state",wintypes.DWORD)]
k.AttachConsole.argtypes=[wintypes.DWORD];k.AttachConsole.restype=wintypes.BOOL
k.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];k.CreateFileW.restype=wintypes.HANDLE
k.WriteConsoleInputW.argtypes=[wintypes.HANDLE,ctypes.POINTER(Record),wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)];k.WriteConsoleInputW.restype=wintypes.BOOL
k.CloseHandle.argtypes=[wintypes.HANDLE]
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])):sys.exit(10)
handle=k.CreateFileW("CONIN$",0xC0000000,3,None,3,0,None)
if handle==ctypes.c_void_p(-1).value:k.FreeConsole();sys.exit(11)
try:
    records=(Record*2)()
    for index in range(2):
        records[index].type=1;records[index].down=int(index==0);records[index].repeat=1;records[index].vk=0x7B;records[index].scan=0x58
    written=wintypes.DWORD()
    success=k.WriteConsoleInputW(handle,records,2,ctypes.byref(written))
    sys.exit(0 if success and written.value==2 else 12)
finally:
    k.CloseHandle(handle);k.FreeConsole()
"""
    def __init__(self):
        self.process=None;self.lock=threading.RLock();self.state_lock=threading.RLock();self.closed=False;self.cwd=None
        self.directory=Path(tempfile.mkdtemp(prefix="CodeReceiver_BUILD_"));self.title="CodeReceiver - BUILD "+uuid.uuid4().hex[:8]
        self.request=self.directory/"request.json";self.processing=self.directory/"processing.json";self.ready=self.directory/"ready.txt";self.window_file=self.directory/"window.txt";self.done=self.directory/"finished.code";self.log=self.directory/"output.log";self.rejected=self.directory/"rejected.txt"
        self.state={"request":str(self.request),"processing":str(self.processing),"ready":str(self.ready),"window":str(self.window_file),"done":str(self.done),"log":str(self.log),"rejected":str(self.rejected),"title":self.title}
    def running(self):
        with self.state_lock:return self.process is not None and self.process.poll() is None
    def activate_window(self):
        try:
            from ctypes import wintypes
            hwnd=int(self.window_file.read_text(encoding="ascii"));u=ctypes.WinDLL("user32",use_last_error=True)
            u.IsWindow.argtypes=[wintypes.HWND];u.IsWindow.restype=wintypes.BOOL;u.ShowWindow.argtypes=[wintypes.HWND,ctypes.c_int];u.SetForegroundWindow.argtypes=[wintypes.HWND];u.SetForegroundWindow.restype=wintypes.BOOL
            if not hwnd or not u.IsWindow(hwnd):return False
            u.ShowWindow(hwnd,9);return bool(u.SetForegroundWindow(hwnd))
        except Exception:return False
    def ensure_process(self,cwd):
        if self.running() and self.cwd!=cwd:self.stop()
        with self.state_lock:
            if self.closed:raise RuntimeError("Terminal BUILD cerrada")
            if self.process is not None and self.process.poll() is None:return self.process
            for path in (self.ready,self.window_file,self.request,self.processing,self.done,self.log,self.rejected):path.unlink(missing_ok=True)
            payload=base64.b64encode(json.dumps(self.state).encode("utf-8")).decode("ascii");script=self.SCRIPT.replace("__STATE__",payload);encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
            process=subprocess.Popen(["powershell.exe","-NoLogo","-NoProfile","-NoExit","-ExecutionPolicy","Bypass","-EncodedCommand",encoded],cwd=str(cwd),creationflags=subprocess.CREATE_NEW_CONSOLE,close_fds=True)
            self.process=process;self.cwd=cwd
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if self.ready.is_file():return process
            if process.poll() is not None:raise RuntimeError("PowerShell terminó durante el inicio")
            time.sleep(.05)
        self.stop();raise RuntimeError("PowerShell no inicializó la terminal")
    def open(self,cwd):
        return subprocess.Popen(["powershell.exe","-NoLogo"],cwd=str(Path(cwd).resolve(strict=True)),creationflags=subprocess.CREATE_NEW_CONSOLE)
    def send_request(self,process):
        result=subprocess.run([sys.executable,"-c",self.INPUT_SCRIPT,str(process.pid)],creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False)
        if result.returncode!=0:raise RuntimeError(f"No se pudo enviar BUILD a PowerShell: código {result.returncode}")
    def read_log(self,path):
        if not path.is_file():return ""
        data=path.read_bytes()
        if data.startswith((b"\xff\xfe",b"\xfe\xff")):return normalize_text(data.decode("utf-16",errors="replace"))
        return normalize_text(data.decode("utf-8-sig",errors="replace"))
    def run(self,cwd,executable,arguments,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            cancel.check();cwd=Path(cwd).resolve(strict=True)
            if not cwd.is_dir():raise ValueError(f"Directorio BUILD inválido: {cwd}")
            command=str(executable)
            if arguments:raise ValueError("BUILD requiere un comando completo")
            if not command.strip() or "\n" in command or "\r" in command:raise ValueError("Configura un comando BUILD de una sola línea")
            process=self.ensure_process(cwd);cancel.check()
            if self.processing.exists():raise RuntimeError("PowerShell todavía está ejecutando BUILD")
            for path in (self.done,self.log,self.rejected):path.unlink(missing_ok=True)
            temporary=self.directory/"request.tmp";temporary.write_text(json.dumps({"cwd":str(cwd),"command":command},ensure_ascii=False),encoding="utf-8");temporary.replace(self.request)
            report(f"Ejecutando: {command}")
            try:
                self.send_request(process);self.activate_window();deadline=time.monotonic()+15
                while not self.done.is_file():
                    cancel.check()
                    if self.rejected.exists():raise RuntimeError(self.read_log(self.rejected))
                    if process.poll() is not None:raise RuntimeError("PowerShell se cerró durante BUILD")
                    if self.request.exists() and time.monotonic()>deadline:raise RuntimeError("PowerShell no recibió el comando BUILD")
                    cancel.wait(.08)
                deadline=time.monotonic()+2;code=None
                while time.monotonic()<deadline:
                    try:code=int(self.done.read_text(encoding="ascii").strip());break
                    except (OSError,ValueError):time.sleep(.025)
                if code is None:raise RuntimeError("No se pudo recuperar el código de salida")
                output=self.read_log(self.log);report("BUILD finalizado · PowerShell disponible");return code,output
            except InterruptedError:
                self.stop();raise
            except Exception:
                self.request.unlink(missing_ok=True);raise
    def stop(self):
        with self.state_lock:process=self.process;self.process=None;self.cwd=None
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
        self.stop();shutil.rmtree(self.directory,ignore_errors=True)
