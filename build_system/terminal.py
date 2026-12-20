import os,time,json,base64,tempfile,subprocess,threading,shutil,ctypes,uuid
from ctypes import wintypes
from pathlib import Path
from infrastructure import Cancellation,normalize_text
class BuildTerminal:
    SCRIPT=r"""
$global:CRState=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('__STATE__')) | ConvertFrom-Json
$Host.UI.RawUI.WindowTitle=$global:CRState.title
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$OutputEncoding=[Console]::OutputEncoding
Add-Type -Namespace CodeReceiver -Name NativeMethods -MemberDefinition '[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern System.IntPtr GetConsoleWindow();'
function global:Invoke-CodeReceiverBuild {
    $state=$global:CRState
    if(!(Test-Path -LiteralPath $state.request)){return}
    $code=1
    try{
        Move-Item -LiteralPath $state.request -Destination $state.processing -Force -ErrorAction Stop
        $job=Get-Content -LiteralPath $state.processing -Raw -Encoding UTF8 | ConvertFrom-Json
        Set-Location -LiteralPath $job.cwd -ErrorAction Stop
        $exe=Get-Command -Name $job.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
        $arguments=@($job.args)
        Write-Host ($exe.Source+' '+($arguments -join ' '))
        $global:LASTEXITCODE=0
        & $exe.Source @arguments 2>&1 | ForEach-Object {
            $line=$_.ToString()
            if($_ -is [System.Management.Automation.ErrorRecord]){Write-Host $line -ForegroundColor Red}
            elseif($line -match '\berror\b|fatal error|Traceback|Exception'){Write-Host $line -ForegroundColor Red}
            elseif($line -match '\bwarning\b'){Write-Host $line -ForegroundColor Yellow}
            else{Write-Host $line}
            [System.IO.File]::AppendAllText($job.log,$line+[Environment]::NewLine,[System.Text.UTF8Encoding]::new($false))
        }
        $code=[int]$global:LASTEXITCODE
    }
    catch{
        $line=$_.ToString()
        Write-Host $line -ForegroundColor Red
        [System.IO.File]::AppendAllText($state.log,$line+[Environment]::NewLine,[System.Text.UTF8Encoding]::new($false))
        $code=1
    }
    finally{
        Remove-Item -LiteralPath $state.processing -Force -ErrorAction SilentlyContinue
        [System.IO.File]::WriteAllText($state.done,[string]$code,[System.Text.Encoding]::ASCII)
    }
}
Import-Module PSReadLine -ErrorAction Stop
Set-PSReadLineKeyHandler -Key F12 -ScriptBlock {
    $line=$null
    $cursor=0
    [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line,[ref]$cursor)
    if(!(Test-Path -LiteralPath $global:CRState.request)){return}
    if(![string]::IsNullOrWhiteSpace($line)){
        [System.IO.File]::WriteAllText($global:CRState.rejected,'busy')
        return
    }
    [Microsoft.PowerShell.PSConsoleReadLine]::Insert('Invoke-CodeReceiverBuild')
    [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
}
$hwnd=[CodeReceiver.NativeMethods]::GetConsoleWindow()
[System.IO.File]::WriteAllText($global:CRState.window,[string]$hwnd.ToInt64(),[System.Text.Encoding]::ASCII)
[System.IO.File]::WriteAllText($global:CRState.ready,'ready',[System.Text.Encoding]::ASCII)
"""
    INPUT_SCRIPT=r"""
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class CRConsoleInput {
    [StructLayout(LayoutKind.Explicit,Size=20)]
    public struct InputRecord {
        [FieldOffset(0)] public ushort Type;
        [FieldOffset(4)] public int KeyDown;
        [FieldOffset(8)] public ushort Repeat;
        [FieldOffset(10)] public ushort VirtualKey;
        [FieldOffset(12)] public ushort ScanCode;
        [FieldOffset(14)] public ushort Character;
        [FieldOffset(16)] public uint ControlState;
    }
    [DllImport("kernel32.dll",SetLastError=true)] public static extern bool FreeConsole();
    [DllImport("kernel32.dll",SetLastError=true)] public static extern bool AttachConsole(uint pid);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] public static extern IntPtr CreateFileW(string name,uint access,uint share,IntPtr security,uint disposition,uint flags,IntPtr template);
    [DllImport("kernel32.dll",SetLastError=true)] public static extern bool WriteConsoleInputW(IntPtr handle,InputRecord[] records,uint length,out uint written);
    [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr handle);
    public static int Send(uint pid){
        FreeConsole();
        if(!AttachConsole(pid))return 10;
        IntPtr handle=CreateFileW("CONIN$",0xC0000000,3,IntPtr.Zero,3,0,IntPtr.Zero);
        if(handle==new IntPtr(-1)){FreeConsole();return 11;}
        try{
            InputRecord[] records=new InputRecord[2];
            records[0].Type=1;
            records[0].KeyDown=1;
            records[0].Repeat=1;
            records[0].VirtualKey=0x7B;
            records[0].ScanCode=0x58;
            records[1]=records[0];
            records[1].KeyDown=0;
            uint written;
            return WriteConsoleInputW(handle,records,2,out written)&&written==2?0:12;
        }finally{CloseHandle(handle);FreeConsole();}
    }
}
'@
exit ([CRConsoleInput]::Send(__PID__))
"""
    def __init__(self):
        self.process=None;self.lock=threading.RLock();self.state_lock=threading.RLock();self.closed=False
        self.directory=Path(tempfile.mkdtemp(prefix="CodeReceiver_BUILD_"));self.title="CodeReceiver - BUILD "+uuid.uuid4().hex[:8]
        self.request=self.directory/"request.json";self.processing=self.directory/"processing.json";self.ready=self.directory/"ready.txt";self.window_file=self.directory/"window.txt";self.done=self.directory/"finished.code";self.log=self.directory/"output.log";self.rejected=self.directory/"rejected.txt"
        self.state={"request":str(self.request),"processing":str(self.processing),"ready":str(self.ready),"window":str(self.window_file),"done":str(self.done),"log":str(self.log),"rejected":str(self.rejected),"title":self.title}
        self.user32=ctypes.WinDLL("user32",use_last_error=True);self.kernel32=ctypes.WinDLL("kernel32",use_last_error=True);self._configure_win32()
    def _configure_win32(self):
        u=self.user32;k=self.kernel32
        u.IsWindow.argtypes=[wintypes.HWND];u.IsWindow.restype=wintypes.BOOL
        u.IsWindowVisible.argtypes=[wintypes.HWND];u.IsWindowVisible.restype=wintypes.BOOL
        u.IsIconic.argtypes=[wintypes.HWND];u.IsIconic.restype=wintypes.BOOL
        u.GetForegroundWindow.argtypes=[];u.GetForegroundWindow.restype=wintypes.HWND
        u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)];u.GetWindowThreadProcessId.restype=wintypes.DWORD
        u.ShowWindow.argtypes=[wintypes.HWND,ctypes.c_int];u.ShowWindow.restype=wintypes.BOOL
        u.BringWindowToTop.argtypes=[wintypes.HWND];u.BringWindowToTop.restype=wintypes.BOOL
        u.SetForegroundWindow.argtypes=[wintypes.HWND];u.SetForegroundWindow.restype=wintypes.BOOL
        u.AttachThreadInput.argtypes=[wintypes.DWORD,wintypes.DWORD,wintypes.BOOL];u.AttachThreadInput.restype=wintypes.BOOL
        u.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int];u.GetWindowTextW.restype=ctypes.c_int
        u.EnumWindows.argtypes=[ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM),wintypes.LPARAM];u.EnumWindows.restype=wintypes.BOOL
        k.GetCurrentThreadId.argtypes=[];k.GetCurrentThreadId.restype=wintypes.DWORD
    def running(self):
        with self.state_lock:return self.process is not None and self.process.poll() is None
    def find_window(self):
        if not self.running():return 0
        if self.window_file.is_file():
            try:
                hwnd=int(self.window_file.read_text(encoding="ascii").strip())
                if hwnd and self.user32.IsWindow(hwnd) and self.user32.IsWindowVisible(hwnd):return hwnd
            except (OSError,ValueError):pass
        matches=[];callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def collect(handle,_):
            if self.user32.IsWindowVisible(handle):
                title=ctypes.create_unicode_buffer(512);self.user32.GetWindowTextW(handle,title,512)
                if self.title in title.value:matches.append(handle)
            return True
        callback=callback_type(collect);self.user32.EnumWindows(callback,0)
        return matches[0] if len(matches)==1 else 0
    def activate_window(self):
        try:
            hwnd=self.find_window()
            if not hwnd:return False
            if self.user32.GetForegroundWindow()==hwnd:return True
            if self.user32.IsIconic(hwnd):self.user32.ShowWindow(hwnd,9)
            self.user32.BringWindowToTop(hwnd);self.user32.SetForegroundWindow(hwnd)
            if self.user32.GetForegroundWindow()==hwnd:return True
            current=self.kernel32.GetCurrentThreadId();foreground=self.user32.GetForegroundWindow();attached=[]
            threads={self.user32.GetWindowThreadProcessId(hwnd,None)}
            if foreground:threads.add(self.user32.GetWindowThreadProcessId(foreground,None))
            try:
                for thread in threads:
                    if thread and thread!=current and self.user32.AttachThreadInput(current,thread,True):attached.append(thread)
                self.user32.BringWindowToTop(hwnd);self.user32.SetForegroundWindow(hwnd)
            finally:
                for thread in reversed(attached):self.user32.AttachThreadInput(current,thread,False)
            return self.user32.GetForegroundWindow()==hwnd
        except Exception:return False
    def ensure_process(self,cwd):
        with self.state_lock:
            if self.closed:raise RuntimeError("Terminal BUILD cerrada")
            if self.process is not None and self.process.poll() is None:return self.process
            for path in (self.ready,self.window_file,self.request,self.processing,self.done,self.log,self.rejected):path.unlink(missing_ok=True)
            payload=base64.b64encode(json.dumps(self.state).encode("utf-8")).decode("ascii")
            script=self.SCRIPT.replace("__STATE__",payload);encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
            process=subprocess.Popen(["powershell.exe","-NoLogo","-NoProfile","-NoExit","-ExecutionPolicy","Bypass","-EncodedCommand",encoded],cwd=str(cwd),creationflags=subprocess.CREATE_NEW_CONSOLE,close_fds=True)
            self.process=process
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if self.ready.is_file():return process
            if process.poll() is not None:raise RuntimeError(f"PowerShell terminó durante el inicio: código {process.returncode}")
            time.sleep(.05)
        self.stop();raise RuntimeError("PowerShell no inicializó la terminal interactiva")
    def open(self,cwd):
        cwd=Path(cwd).resolve(strict=True)
        return subprocess.Popen(["powershell.exe","-NoLogo"],cwd=str(cwd),creationflags=subprocess.CREATE_NEW_CONSOLE)
    def send_request(self,process):
        script=self.INPUT_SCRIPT.replace("__PID__",str(process.pid));encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii")
        result=subprocess.run(["powershell.exe","-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",encoded],creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,check=False)
        if result.returncode!=0:
            self.request.unlink(missing_ok=True)
            raise RuntimeError(f"No se pudo enviar BUILD a la consola: código {result.returncode}")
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
            process=self.ensure_process(cwd);cancel.check()
            if self.processing.exists():raise RuntimeError("La terminal todavía está ejecutando una operación")
            for path in (self.done,self.log,self.rejected):path.unlink(missing_ok=True)
            job={"cwd":str(cwd),"exe":str(executable),"args":[str(argument) for argument in arguments],"log":str(self.log),"done":str(self.done)}
            temporary=self.directory/"request.tmp";temporary.write_text(json.dumps(job,ensure_ascii=False),encoding="utf-8");temporary.replace(self.request)
            report(f"Ejecutando BUILD: {executable} {subprocess.list2cmdline(job['args'])}")
            try:
                self.send_request(process);self.activate_window()
                deadline=time.monotonic()+15
                while self.request.exists() and not self.done.is_file():
                    cancel.check()
                    if self.rejected.exists():
                        self.request.unlink(missing_ok=True)
                        raise RuntimeError("La terminal contiene un comando sin terminar. Complétalo antes de ejecutar BUILD")
                    if process.poll() is not None:raise RuntimeError("La terminal PowerShell se cerró")
                    if time.monotonic()>deadline:
                        self.request.unlink(missing_ok=True)
                        if not self.processing.exists() and not self.done.exists():raise RuntimeError("PowerShell no está disponible para recibir BUILD")
                        break
                    time.sleep(.05)
                while not self.done.is_file():
                    cancel.check()
                    if process.poll() is not None:
                        output=self.read_log(self.log);raise RuntimeError(output or f"PowerShell terminó inesperadamente con código {process.returncode}")
                    if cancel.wait(.08):cancel.check()
                deadline=time.monotonic()+2;code=None
                while time.monotonic()<deadline:
                    try:code=int(self.done.read_text(encoding="ascii").strip());break
                    except (OSError,ValueError):time.sleep(.025)
                if code is None:raise RuntimeError("No se pudo leer el resultado de BUILD")
                output=self.read_log(self.log)
                if code!=0 and not output:output=f"El proceso {executable} finalizó con código {code} sin generar diagnósticos."
                report("BUILD finalizado · PowerShell disponible");return code,output
            except InterruptedError:
                self.stop();raise
            except Exception:
                self.request.unlink(missing_ok=True);raise
    def stop(self):
        with self.state_lock:process=self.process;self.process=None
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
        try:shutil.rmtree(self.directory,ignore_errors=True)
        except Exception:pass
