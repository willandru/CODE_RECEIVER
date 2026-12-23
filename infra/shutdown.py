
import os,subprocess,base64,threading,time,logging
from pathlib import Path
class ShutdownController:
    TIMEOUT=15
    def __init__(self,directory):
        self.directory=Path(directory)/"logs";self.directory.mkdir(parents=True,exist_ok=True);self.path=self.directory/"shutdown.log";self.logger=logging.getLogger("CodeReceiver");self.started=False;self.process=None;self.lock=threading.Lock()
    def record(self,message):
        try:
            with self.path.open("a",encoding="utf-8") as file:
                file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [PID {os.getpid()}] {message}\n");file.flush()
        except Exception:pass
    def arm(self):
        with self.lock:
            if self.started:return
            self.started=True;self.record("Inicio del cierre supervisado")
            path=str(self.path).replace("'","''")
            script=f"""
$target=Get-Process -Id {os.getpid()} -ErrorAction SilentlyContinue
if($null -eq $target){{exit}}
try{{
    $null=$target.Handle
    if(!$target.WaitForExit({self.TIMEOUT*1000})){{
        Add-Content -LiteralPath '{path}' -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') [WATCHDOG] Tiempo de cierre agotado; terminando CodeReceiver PID {os.getpid()}" -Encoding UTF8
        $target.Kill()
        $target.WaitForExit()
    }}
}}catch{{
    Add-Content -LiteralPath '{path}' -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') [WATCHDOG] $_" -Encoding UTF8
}}
"""
            try:
                encoded=base64.b64encode(script.encode("utf-16le")).decode("ascii");self.process=subprocess.Popen(["powershell.exe","-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",encoded],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW,close_fds=True)
                self.record("Supervisor externo iniciado")
            except Exception as error:
                self.record(f"No se pudo iniciar supervisor externo: {error}");threading.Thread(target=self.fallback,name="CodeReceiver-ShutdownWatchdog",daemon=True).start()
    def fallback(self):
        time.sleep(self.TIMEOUT);self.record("Tiempo de cierre agotado; terminación de emergencia");os._exit(1)
    def step(self,name,function):
        started=time.monotonic();self.record(f"INICIO: {name}")
        try:
            result=function();elapsed=time.monotonic()-started
            if result is False:
                self.record(f"PENDIENTE: {name} ({elapsed:.3f} s)");self.logger.warning("[SHUTDOWN] %s no finalizó completamente",name)
            else:
                self.record(f"OK: {name} ({elapsed:.3f} s)");self.logger.info("[SHUTDOWN] %s completado",name)
            return result
        except Exception as error:
            self.record(f"ERROR: {name}: {error}");self.logger.exception("[SHUTDOWN] %s",name);return False
