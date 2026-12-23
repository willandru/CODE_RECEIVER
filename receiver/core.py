
import sys,os,time,logging,subprocess,threading
from collections import deque
from queue import SimpleQueue,Empty
from logging.handlers import RotatingFileHandler
from PySide6.QtCore import QObject,Signal,QTimer,Qt
from infrastructure import Infrastructure,DATA_DIRECTORY
from infra.common import normalize_chat_url
from cpp import CppLanguage
from python import PythonLanguage
from build import BuildManager
from versioning import VersionManager
from interface import Interface
def configure_logger():
    logger=logging.getLogger("CodeReceiver");logger.setLevel(logging.INFO);logger.propagate=False
    if not logger.handlers:
        directory=DATA_DIRECTORY/"logs";directory.mkdir(parents=True,exist_ok=True);handler=RotatingFileHandler(directory/"codereceiver.log",maxBytes=2097152,backupCount=3,encoding="utf-8");handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d [%(levelname)s] %(message)s",datefmt="%Y-%m-%d %H:%M:%S"));logger.addHandler(handler)
    return logger
class ApplicationEvents(QObject):
    result=Signal(str,object)
    error=Signal(str,str)
    status=Signal(str,str)
    finished=Signal(str)
class CoreMixin:
    AUTO_TRANSFER_DELAY=1000
    BROWSER_PROBE_WARNING=1.5
    BROWSER_PROBE_MAX_AGE=5.0
    RECEIVER_EXTENSIONS={".cpp",".hpp",".py"}
    SEND_NAMES={"send prompt","send message","send","enviar mensaje","enviar solicitud","enviar prompt","enviar"}
    SEND_IDS={"composer-submit-button","send-button"}
    STOP_NAMES={"stop generating","stop streaming","stop response","detener generación","detener respuesta","detener generación de respuesta","dejar de generar"}
    STOP_IDS={"stop-button"}
    def __init__(self,application):
        super().__init__();self.application=application;self.logger=configure_logger();self.started_at=time.perf_counter();self.logger.info("Inicializando CodeReceiver 1.3.8");self.infrastructure=Infrastructure();self.configuration=self.infrastructure.configuration;self.project=self.infrastructure.project;self.browser=self.infrastructure.browser;self.clipboard=self.infrastructure.clipboard;self.scanner=self.infrastructure.scanner;self.tasks=self.infrastructure.tasks;self.languages={"C++":CppLanguage(self.infrastructure),"Python":PythonLanguage(self.infrastructure)};self.build_manager=BuildManager(self.infrastructure);self.versioning=VersionManager(self.infrastructure);self.interface=Interface(self.configuration.snapshot());self.events=ApplicationEvents();self.jobs={};self.transfer_paths={};self.transfer_last_text=None;self.receive_records={};self.receive_target=None;self.receive_stage="off";self.receive_sequence=self.clipboard.sequence();self.receive_queue=deque();self.receive_error=None;self.scan_generation=0;self.last_build=None;self.last_transfer=None;self.deferred=None;self.deferred_version=None;self.closing=False;self.browser_was_authorized=False;self.auto_project_switching=False
        self.browser_probe_results=SimpleQueue();self.browser_probe_pending=None;self.browser_probe_epoch=0;self.browser_probe_warned=False
        self.events.result.connect(self.task_result,Qt.ConnectionType.QueuedConnection);self.events.error.connect(self.task_error,Qt.ConnectionType.QueuedConnection);self.events.status.connect(self.task_status,Qt.ConnectionType.QueuedConnection);self.events.finished.connect(self.task_finished,Qt.ConnectionType.QueuedConnection);self.interface.request.connect(self.dispatch)
        self.actions={"panel_open":self.panel_open,"panel_close":self.panel_close,"project_load":self.load_project,"project_select":self.select_project,"project_new":self.new_project,"project_edit":self.edit_project,"project_remove":self.remove_project,"browser_authorize":self.authorize_browser,"browser_diagnostics":self.browser_diagnostics,"transfer_toggle":self.toggle_transfer,"transfer_clipboard":self.transfer_clipboard,"transfer_remove":self.remove_transfer,"transfer_clear":lambda payload:self.clear_transfer(),"transfer_start":self.start_transfer,"transfer_copy":self.copy_transfer,"transfer_cancel":lambda payload:self.cancel("transfer"),"receive_toggle":self.toggle_receive,"receive_clear":lambda payload:self.clear_received(),"quick_message":self.send_quick_message,"terminal_open":lambda payload:self.open_terminal(),"build_start":lambda payload:self.start_build(),"build_cancel":lambda payload:self.cancel("build"),"build_copy_errors":lambda payload:self.copy_build_errors(),"version_select":self.select_version,"versions_refresh":lambda payload:self.refresh_versions(),"version_create":self.create_version,"version_view":self.view_version_file,"version_compare":self.compare_version_file,"version_file_history":self.show_file_history,"version_restore":self.request_restore,"versions_storage":lambda payload:self.show_storage(),"copy_path":self.copy_path,"settings_save":self.save_settings,"quit":lambda payload:self.quit()}
        self.interface.toolbar.quick_menu.addSeparator()
        for label,value in [("Enviar estructura del proyecto","__SEND_SOURCE_TREE__"),("VS Code · raíz del proyecto","__OPEN_PROJECT_ROOT__"),("VS Code · src","__OPEN_PROJECT_SRC__")]:
            action=self.interface.toolbar.quick_menu.addAction(label);action.triggered.connect(lambda checked=False,command=value:self.send_quick_message(command))
        self.scan_timer=QTimer(self);self.scan_timer.setInterval(65);self.scan_timer.timeout.connect(self.poll_selection);self.monitor_timer=QTimer(self);self.monitor_timer.setInterval(500);self.monitor_timer.timeout.connect(self.monitor_browser);self.transfer_timer=QTimer(self);self.transfer_timer.setSingleShot(True);self.transfer_timer.setInterval(self.AUTO_TRANSFER_DELAY);self.transfer_timer.timeout.connect(self.auto_transfer);self.application.aboutToQuit.connect(self.shutdown)
    def monitor_brave_handle(self):
        try:
            foreground=self.browser.gui.GetForegroundWindow()
            if foreground and self.browser.is_brave(foreground):return foreground
            if self.browser.authorized():return self.browser.handle
            windows=self.browser.windows()
            if len(windows)==1:return windows[0][0]
        except Exception as error:self.logger.debug("No se pudo identificar la ventana de Brave para monitorización: %s",error)
        return None
    def active_brave_conversation(self,handle=None):
        try:
            handle=handle or self.monitor_brave_handle()
            if not handle or not self.browser.gui.IsWindow(handle) or not self.browser.is_brave(handle):return None
            title=self.browser.gui.GetWindowText(handle)
            if not title:return None
            from pywinauto import Desktop
            window=Desktop(backend="uia").window(handle=handle).wrapper_object();matches=[]
            for wrapper in window.descendants(control_type="Edit"):
                if not self.browser.gui.IsWindow(handle) or self.browser.gui.GetWindowText(handle)!=title:return None
                try:
                    element=wrapper.element_info.element;identity=self.browser.identity(element)
                    if not any(name in identity for name in self.browser.ADDRESS_NAMES):continue
                    value=str(wrapper.iface_value.CurrentValue or "").strip()
                    if not value:continue
                    url=normalize_chat_url(value)
                    if url and url not in matches:matches.append(url)
                except Exception:continue
            if not self.browser.gui.IsWindow(handle) or self.browser.gui.GetWindowText(handle)!=title:return None
            return matches[0] if len(matches)==1 else None
        except Exception as error:
            self.logger.debug("No se pudo consultar la conversación de Brave: %s",error);return None
    def browser_probe_worker(self,handle,title):
        initialized=False;url=None
        try:
            import pythoncom
            pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED);initialized=True
            if self.browser.gui.IsWindow(handle) and self.browser.gui.GetWindowText(handle)==title:url=self.active_brave_conversation(handle)
            if not self.browser.gui.IsWindow(handle) or self.browser.gui.GetWindowText(handle)!=title:url=None
        except Exception as error:self.logger.debug("Error en monitor asíncrono de Brave: %s",error)
        finally:
            try:
                if initialized:pythoncom.CoUninitialize()
            finally:self.browser_probe_results.put((url,time.perf_counter()))
    def poll_brave_conversation(self):
        if self.closing:return None
        if self.browser_probe_pending is not None:
            handle,title,epoch,generation,project,started=self.browser_probe_pending
            try:url,finished=self.browser_probe_results.get_nowait()
            except Empty:
                elapsed=time.perf_counter()-started
                if elapsed>=self.BROWSER_PROBE_WARNING and not self.browser_probe_warned:
                    self.browser_probe_warned=True;self.logger.warning("Consulta UIA de Brave pendiente durante %.2f segundos; interfaz independiente",elapsed)
                return None
            self.browser_probe_pending=None;self.browser_probe_warned=False;elapsed=finished-started
            if elapsed>=self.BROWSER_PROBE_WARNING:self.logger.warning("Consulta UIA de Brave finalizada en %.2f segundos",elapsed)
            if self.busy() or self.auto_project_switching or not url:return None
            if time.perf_counter()-started>self.BROWSER_PROBE_MAX_AGE:return None
            if epoch!=self.browser_probe_epoch or generation!=self.scan_generation:return None
            if project!=self.configuration.get("active_project"):return None
            if not self.browser.gui.IsWindow(handle) or not self.browser.is_brave(handle):return None
            if self.browser.gui.GetWindowText(handle)!=title:return None
            self.logger.debug("Conversación Brave detectada: %s",url)
            return url
        if self.busy() or self.auto_project_switching:return None
        try:
            handle=self.monitor_brave_handle()
            if not handle:return None
            title=self.browser.gui.GetWindowText(handle)
            if not title:return None
            self.browser_probe_pending=(handle,title,self.browser_probe_epoch,self.scan_generation,self.configuration.get("active_project"),time.perf_counter());self.browser_probe_warned=False
            threading.Thread(target=self.browser_probe_worker,args=(handle,title),name="CodeReceiver-BraveMonitor",daemon=True).start()
        except Exception as error:
            self.browser_probe_pending=None;self.logger.warning("No se pudo iniciar el monitor de Brave: %s",error)
        return None
    def open_terminal(self):
        try:
            root,_=self.project.require();subprocess.Popen(["powershell.exe","-NoLogo"],cwd=str(root),creationflags=subprocess.CREATE_NEW_CONSOLE);self.status(f"PowerShell abierto: {root}","success")
        except Exception as error:self.status(f"No se pudo abrir PowerShell: {error}","error")
    @property
    def language_name(self):return self.project.language or self.configuration.get("language","C++")
    @property
    def language(self):return self.languages.get(self.language_name,self.languages["C++"])
    @property
    def receiving(self):return self.scanner.active and self.scanner.mode=="receiver"
    @property
    def transferring_scan(self):return self.scanner.active and self.scanner.mode=="transfer"
    def start(self):
        self.interface.show();self.monitor_timer.start();self.scan_timer.start();self.status("CodeReceiver preparado");self.logger.info("Interfaz visible en %.1f ms",(time.perf_counter()-self.started_at)*1000)
        if self.configuration.get("root"):QTimer.singleShot(0,self.restore_project)
        else:QTimer.singleShot(0,lambda:self.new_project(None))
    def dispatch(self,action,payload):
        if self.closing:return
        self.browser_probe_epoch+=1;function=self.actions.get(action)
        if function is None:self.status(f"Acción desconocida: {action}","error");return
        started=time.perf_counter()
        try:self.logger.info("Acción: %s",action);function(payload)
        except Exception as error:self.logger.exception("Error en acción %s",action);self.status(str(error),"error",self.interface.active_panel)
        finally:
            elapsed=time.perf_counter()-started
            if elapsed>=.5:self.logger.warning("Acción de interfaz %s tardó %.2f segundos",action,elapsed)
    def status(self,message,level="success",panel=None):
        message=str(message);self.interface.set_status(message,level,panel);log_level=logging.ERROR if level=="error" else logging.WARNING if level=="warning" else logging.INFO;self.logger.log(log_level,"[%s] %s",panel or "application",message)
    def busy(self):return bool(self.jobs)
    def locked(self):return any(job.get("lock",True) for job in self.jobs.values())
    def ensure_idle(self):
        if self.busy():raise RuntimeError("Espera a que finalice la operación activa")
    def ensure_project(self):return self.project.require()
    def run(self,name,panel,function,result=None,error=None,lock=True):
        self.ensure_idle();self.browser_probe_epoch+=1;self.jobs[name]={"panel":panel,"result":result,"error":error,"lock":lock,"started":time.perf_counter()};self.interface.set_locked(self.locked());self.logger.info("Inicio de tarea: %s",name)
        if panel:self.interface.set_busy(panel,True)
        try:self.tasks.start(name,function,lambda value:self.events.result.emit(name,value),lambda message:self.events.error.emit(name,message),lambda message:self.events.status.emit(name,message),lambda:self.events.finished.emit(name))
        except Exception:
            self.jobs.pop(name,None);self.interface.set_locked(self.locked())
            if panel:self.interface.set_busy(panel,False)
            raise
    def task_result(self,name,value):
        if self.closing:return
        job=self.jobs.get(name)
        if not job:return
        try:
            callback=job.get("result")
            if callback:callback(value)
        except Exception as error:self.logger.exception("Error procesando resultado: %s",name);self.status(str(error),"error",job.get("panel"))
    def task_error(self,name,message):
        if self.closing:return
        job=self.jobs.get(name,{});self.status(message,"error",job.get("panel"));callback=job.get("error")
        if callback:
            try:callback(message)
            except Exception as error:self.status(str(error),"error",job.get("panel"))
    def task_status(self,name,message):
        if self.closing:return
        job=self.jobs.get(name)
        if job:self.status(message,"busy",job.get("panel"))
    def task_finished(self,name):
        job=self.jobs.pop(name,None)
        if not job or self.closing:return
        self.logger.info("Fin de tarea: %s · %.1f ms",name,(time.perf_counter()-job["started"])*1000)
        if self.receiving:
            try:self.capture_receive_clipboard()
            except Exception as error:self.receive_failure(str(error))
        panel=job.get("panel")
        if panel:self.interface.set_busy(panel,False)
        self.interface.set_locked(self.locked());self.scanner.synchronize()
        if self.deferred:
            callback=self.deferred;self.deferred=None;QTimer.singleShot(0,lambda:self.execute_deferred(callback));return
        if self.receiving and self.receive_queue:
            QTimer.singleShot(0,self.drain_receive_queue);return
        if self.deferred_version and not self.receiving:
            identifier=self.deferred_version;self.deferred_version=None
            if self.interface.active_panel=="versions":QTimer.singleShot(0,lambda:self.execute_deferred(lambda:self.select_version(identifier)))
    def execute_deferred(self,callback):
        if self.closing:return
        try:callback()
        except Exception as error:self.status(str(error),"error",self.interface.active_panel)
    def defer_scan(self,callback):
        if "scan" not in self.jobs:return False
        self.stop_scanner();self.deferred=callback;self.tasks.cancel("scan");return True
    def cancel(self,name):
        if self.tasks.active(name):
            self.tasks.cancel(name);self.status("Cancelando operación","warning",self.jobs.get(name,{}).get("panel"))
    def quit(self):
        if self.busy() and not self.interface.confirm("Salir","Existe una operación activa. ¿Cancelar y salir?"):return
        self.application.quit()
    def shutdown(self):
        if self.closing:return
        self.closing=True;self.browser_probe_epoch+=1;self.logger.info("Cerrando CodeReceiver");self.scan_timer.stop();self.monitor_timer.stop();self.stop_scanner();self.tasks.cancel_all()
        try:self.build_manager.close()
        finally:
            try:self.infrastructure.close()
            finally:self.interface.close();self.logger.info("CodeReceiver cerrado")
