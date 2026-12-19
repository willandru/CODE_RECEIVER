
import sys,os,re,time,logging,subprocess
from pathlib import Path
from collections import deque
from logging.handlers import RotatingFileHandler
from PySide6.QtCore import QObject,Signal,QTimer,Qt,QLockFile
from PySide6.QtWidgets import QApplication,QMessageBox
from infrastructure import Infrastructure,DATA_DIRECTORY,FileBlock,normalize_chat_url,normalize_text,atomic_write,safe_path
from cpp import CppLanguage
from python import PythonLanguage
from build import BuildManager
from versioning import VersionManager,VersionComparison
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
class CodeReceiver(QObject):
    AUTO_TRANSFER_DELAY=1000
    RECEIVER_EXTENSIONS={".cpp",".hpp",".py"}
    SEND_NAMES={"send prompt","send message","send","enviar mensaje","enviar solicitud","enviar prompt","enviar"}
    SEND_IDS={"composer-submit-button","send-button"}
    STOP_NAMES={"stop generating","stop streaming","stop response","detener generación","detener respuesta","detener generación de respuesta","dejar de generar"}
    STOP_IDS={"stop-button"}
    def __init__(self,application):
        super().__init__();self.application=application;self.logger=configure_logger();self.started_at=time.perf_counter();self.logger.info("Inicializando CodeReceiver 1.3.8");self.infrastructure=Infrastructure();self.configuration=self.infrastructure.configuration;self.project=self.infrastructure.project;self.browser=self.infrastructure.browser;self.clipboard=self.infrastructure.clipboard;self.scanner=self.infrastructure.scanner;self.tasks=self.infrastructure.tasks;self.languages={"C++":CppLanguage(self.infrastructure),"Python":PythonLanguage(self.infrastructure)};self.build_manager=BuildManager(self.infrastructure);self.versioning=VersionManager(self.infrastructure);self.interface=Interface(self.configuration.snapshot());self.events=ApplicationEvents();self.jobs={};self.transfer_paths={};self.transfer_last_text=None;self.receive_records={};self.receive_target=None;self.receive_stage="off";self.receive_sequence=self.clipboard.sequence();self.receive_queue=deque();self.receive_error=None;self.scan_generation=0;self.last_build=None;self.last_transfer=None;self.deferred=None;self.deferred_version=None;self.closing=False;self.browser_was_authorized=False
        self.events.result.connect(self.task_result,Qt.ConnectionType.QueuedConnection);self.events.error.connect(self.task_error,Qt.ConnectionType.QueuedConnection);self.events.status.connect(self.task_status,Qt.ConnectionType.QueuedConnection);self.events.finished.connect(self.task_finished,Qt.ConnectionType.QueuedConnection);self.interface.request.connect(self.dispatch)
        self.actions={"panel_open":self.panel_open,"panel_close":self.panel_close,"project_load":self.load_project,"project_select":self.select_project,"project_new":self.new_project,"project_edit":self.edit_project,"browser_authorize":self.authorize_browser,"browser_diagnostics":self.browser_diagnostics,"transfer_toggle":self.toggle_transfer,"transfer_clipboard":self.transfer_clipboard,"transfer_remove":self.remove_transfer,"transfer_clear":lambda payload:self.clear_transfer(),"transfer_start":self.start_transfer,"transfer_copy":self.copy_transfer,"transfer_cancel":lambda payload:self.cancel("transfer"),"receive_toggle":self.toggle_receive,"receive_clear":lambda payload:self.clear_received(),"terminal_open":lambda payload:self.open_terminal(),"build_start":lambda payload:self.start_build(),"build_cancel":lambda payload:self.cancel("build"),"build_copy_errors":lambda payload:self.copy_build_errors(),"version_select":self.select_version,"versions_refresh":lambda payload:self.refresh_versions(),"version_create":self.create_version,"version_view":self.view_version_file,"version_compare":self.compare_version_file,"version_file_history":self.show_file_history,"version_restore":self.request_restore,"versions_storage":lambda payload:self.show_storage(),"copy_path":self.copy_path,"settings_save":self.save_settings,"quit":lambda payload:self.quit()}
        self.scan_timer=QTimer(self);self.scan_timer.setInterval(65);self.scan_timer.timeout.connect(self.poll_selection);self.monitor_timer=QTimer(self);self.monitor_timer.setInterval(500);self.monitor_timer.timeout.connect(self.monitor_browser);self.transfer_timer=QTimer(self);self.transfer_timer.setSingleShot(True);self.transfer_timer.setInterval(self.AUTO_TRANSFER_DELAY);self.transfer_timer.timeout.connect(self.auto_transfer);self.application.aboutToQuit.connect(self.shutdown)
        self.logger.info("Infraestructura e interfaz inicializadas en %.1f ms",(time.perf_counter()-self.started_at)*1000)
    def open_terminal(self):
        try:
            root,_=self.project.require()
            subprocess.Popen(["powershell.exe","-NoLogo"],cwd=str(root),creationflags=subprocess.CREATE_NEW_CONSOLE)
            self.status(f"PowerShell abierto: {root}","success")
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
        function=self.actions.get(action)
        if function is None:self.status(f"Acción desconocida: {action}","error");return
        try:self.logger.info("Acción: %s",action);function(payload)
        except Exception as error:self.logger.exception("Error en acción %s",action);self.status(str(error),"error",self.interface.active_panel)
    def status(self,message,level="success",panel=None):
        message=str(message);self.interface.set_status(message,level,panel);log_level=logging.ERROR if level=="error" else logging.WARNING if level=="warning" else logging.INFO;self.logger.log(log_level,"[%s] %s",panel or "application",message)
    def busy(self):return bool(self.jobs)
    def locked(self):return any(job.get("lock",True) for job in self.jobs.values())
    def ensure_idle(self):
        if self.busy():raise RuntimeError("Espera a que finalice la operación activa")
    def ensure_project(self):return self.project.require()
    def run(self,name,panel,function,result=None,error=None,lock=True):
        self.ensure_idle();self.jobs[name]={"panel":panel,"result":result,"error":error,"lock":lock,"started":time.perf_counter()};self.interface.set_locked(self.locked());self.logger.info("Inicio de tarea: %s",name)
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
    def stop_countdown(self):self.transfer_timer.stop();self.interface.set_transfer_countdown(False)
    def stop_scanner(self):
        self.stop_countdown();self.scan_generation+=1
        if self.receiving:
            self.receive_target=None;self.receive_queue.clear();self.receive_stage="off";self.receive_sequence=self.clipboard.sequence()
        self.scanner.stop();self.interface.set_transfer_scanning(False);self.interface.set_receiving(False);self.interface.set_receive_stage("off")
    def stop_receiving(self):
        if self.receiving:self.stop_scanner()
        else:self.interface.set_receiving(False)
    def stop_transfer_scan(self):
        self.stop_countdown()
        if self.transferring_scan:self.stop_scanner()
        else:self.interface.set_transfer_scanning(False)
    def start_scanner(self,mode):
        self.ensure_project();self.scan_generation+=1;self.scanner.start(mode);self.interface.set_transfer_scanning(mode=="transfer");self.interface.set_receiving(mode=="receiver")
    def clear_received(self):
        self.receive_records.clear();self.receive_target=None;self.receive_queue.clear();self.receive_error=None;self.receive_sequence=self.clipboard.sequence();self.receive_stage="filename" if self.receiving else "off";self.interface.set_received([]);self.interface.set_receive_stage(self.receive_stage)
        if self.receiving:self.scan_generation+=1;self.scanner.reset()
    def new_project(self,payload=None):
        if self.defer_scan(lambda:self.new_project(payload)):return
        self.ensure_idle();self.stop_scanner();self.interface.show_panel("project",False);self.interface.project.configure({"root":"","base":"."})
    def edit_project(self,payload=None):
        if self.defer_scan(lambda:self.edit_project(payload)):return
        self.ensure_idle();self.stop_scanner();self.interface.show_panel("project",False);self.interface.project.configure(self.configuration.snapshot())
    def restore_project(self):
        root=self.configuration.get("root")
        if root:self.load_project({"root":root,"base":self.configuration.get("base",".")})
    def select_project(self,identifier):
        if identifier==self.configuration.get("active_project") and self.project.root:return
        if self.defer_scan(lambda:self.select_project(identifier)):return
        self.ensure_idle();record=self.configuration.get_project(identifier);self.load_project({"root":record["root"],"base":record.get("base",".")})
    def load_project(self,payload):
        if self.defer_scan(lambda:self.load_project(payload)):return
        self.ensure_idle();root=str(payload.get("root","")).strip();base=str(payload.get("base",".")).strip() or "."
        if not root:raise ValueError("Selecciona el directorio del proyecto")
        self.stop_scanner();self.clear_received();self.clear_transfer(True);self.last_transfer=None;self.last_build=None;self.deferred_version=None;self.status("Cargando proyecto","busy","project")
        def work(cancel,report):
            cancel.check();self.project.load(root,base,cancel,report,True);return self.project_result()
        self.run("project","project",work,self.project_loaded,self.project_error)
    def project_result(self):
        root,base=self.project.require();return {"root":str(root),"base":str(base),"name":root.name,"configuration":self.configuration.snapshot()}
    def project_loaded(self,result):
        self.interface.apply_configuration(result["configuration"]);self.interface.set_versions([],{},None);self.interface.set_transfer_files([]);self.interface.build.set_output("");self.interface.build.copy_button.setEnabled(False);self.update_build_command();self.status(f"Proyecto cargado: {result['name']}","success","project");self.interface.close_panel();self.logger.info("Proyecto activo sin carga de historial: %s",result["root"])
    def project_error(self,message):
        self.interface.apply_configuration(self.configuration.snapshot());self.interface.show_panel("project",False);self.status(message,"error","project")
    def panel_open(self,name):
        if name=="project":self.interface.project.configure(self.configuration.snapshot())
        elif name=="settings":self.interface.settings.configure(self.configuration.snapshot())
        elif name=="transfer":self.refresh_transfer()
        elif name=="receiver":self.refresh_received()
        elif name=="build":
            self.update_build_command()
            if not self.project.root:self.status("Selecciona un proyecto","warning","build")
            elif "build" in self.jobs:self.status("BUILD en ejecución","busy","build")
            elif not self.busy():self.start_build()
            elif "scan" in self.jobs:self.defer_scan(self.resume_build_if_visible)
            else:self.status("Hay una operación activa","warning","build")
        elif name=="versions":
            if not self.project.root:self.status("Selecciona un proyecto","warning","versions")
            elif not self.busy():
                self.deferred_version=None;self.refresh_versions()
            elif "scan" in self.jobs:self.defer_scan(self.resume_versions_if_visible)
            else:self.status("Hay una operación activa","warning","versions")
    def resume_versions_if_visible(self):
        if self.interface.active_panel=="versions" and self.project.root and not self.busy():self.refresh_versions()
    def resume_build_if_visible(self):
        if self.interface.active_panel=="build" and self.project.root and not self.busy():self.start_build()
    def panel_close(self,name):
        if name=="versions":self.deferred_version=None
    def authorize_browser(self,payload=None):
        self.ensure_idle();handle=self.interface.choose_browser(self.browser.windows())
        if handle is None:return False
        self.browser.authorize(handle);self.browser_was_authorized=True;self.interface.set_authorized(True);self.scanner.synchronize();self.status("Brave autorizado durante esta sesión","success",self.interface.active_panel)
        if self.scanner.active:self.browser.activate()
        if self.transferring_scan:self.schedule_transfer()
        return True
    def require_browser(self):
        if not self.browser.authorized():self.authorize_browser()
        if not self.browser.authorized():raise RuntimeError("Debes autorizar una ventana de Brave")
    def monitor_browser(self):
        if self.closing:return
        authorized=self.browser.authorized();self.interface.set_authorized(authorized)
        if not authorized and self.browser_was_authorized and self.receiving:self.status("Brave no disponible; portapapeles activo","warning","receiver")
        if not authorized and self.transferring_scan:self.stop_countdown()
        self.browser_was_authorized=authorized
    def browser_diagnostics(self,payload=None):
        self.ensure_idle();self.require_browser();self.stop_scanner();self.browser.activate()
        def work(cancel,report):cancel.check();return self.browser.diagnostics()
        self.run("browser_diagnostics",None,work,lambda text:self.interface.show_text("Diagnóstico de Brave",text))
    def toggle_transfer(self,active):
        if not active:
            self.stop_transfer_scan();self.status("TRANSFER OFF","success","transfer");return
        self.ensure_idle();self.ensure_project()
        if self.transferring_scan:return
        self.stop_scanner()
        if not self.browser.authorized():
            windows=self.browser.windows()
            if windows:
                handle=self.interface.choose_browser(windows)
                if handle is not None:self.browser.authorize(handle);self.interface.set_authorized(True);self.browser_was_authorized=True
        self.start_scanner("transfer");self.status("TRANSFER ON · Esperando rutas seleccionadas o copiadas","success","transfer")
        try:
            text=self.clipboard.read()
            if text:self.transfer_last_text=text
        except Exception:pass
        if self.browser.authorized():self.browser.activate()
    def refresh_transfer(self):
        items=self.language.inspect_paths(list(self.transfer_paths.values())) if self.transfer_paths and self.project.root else [];self.interface.set_transfer_files(items);return items
    def schedule_transfer(self):
        self.stop_countdown()
        if not self.transferring_scan or not self.transfer_paths:return
        items=self.refresh_transfer()
        if not items or any(item.get("status")!="existing" for item in items):return
        if not self.configuration.get("chat_url"):
            self.status("Configura la URL de ChatGPT en Configuración","warning","transfer");return
        if not self.browser.authorized():
            self.status("Autoriza Brave para iniciar la transferencia","warning","transfer");return
        self.transfer_timer.start(self.AUTO_TRANSFER_DELAY);self.interface.set_transfer_countdown(True);self.status("Transferencia automática en 1 segundo","success","transfer")
    def auto_transfer(self):
        if self.closing or not self.transferring_scan:self.stop_countdown();return
        if self.busy():self.transfer_timer.start(200);return
        if self.browser.mouse_state()[0]:self.transfer_timer.start(200);return
        self.stop_countdown()
        try:self.start_transfer(list(self.transfer_paths.values()))
        except Exception as error:self.stop_transfer_scan();self.status(str(error),"error","transfer")
    def process_transfer_text(self,text,automatic=False):
        if not text or not self.project.root:return []
        if automatic and text==self.transfer_last_text:return []
        if self.language.detect(text):return []
        paths=self.language.extract_paths(text)
        if not paths:
            if not automatic:self.status("No se detectaron rutas de archivos válidas","warning","transfer")
            return []
        self.transfer_last_text=text;added=[]
        for name in paths:
            identity=name.casefold()
            if identity in self.transfer_paths:continue
            self.transfer_paths[identity]=name;added.append(name)
        items=self.refresh_transfer();found=sum(item["status"]=="existing" for item in items);missing=len(items)-found;self.status(f"{found} archivos localizados"+(f" · {missing} no disponibles" if missing else ""),"warning" if missing else "success","transfer")
        if self.transferring_scan:self.schedule_transfer()
        return added
    def transfer_clipboard(self,payload=None):
        self.ensure_idle();self.ensure_project();text=self.clipboard.read()
        if not text:self.status("El portapapeles está vacío","warning","transfer");return
        self.scanner.synchronize();self.process_transfer_text(text,False)
    def remove_transfer(self,name):
        if "transfer" in self.jobs:return
        self.stop_countdown();self.transfer_paths.pop(str(name).casefold(),None);self.refresh_transfer();self.scanner.synchronize();self.status(f"{len(self.transfer_paths)} archivos seleccionados","success","transfer");self.schedule_transfer()
    def clear_transfer(self,reset_detection=False):
        if "transfer" in self.jobs:return
        self.stop_countdown();self.transfer_paths.clear()
        if reset_detection:self.transfer_last_text=None
        else:
            try:self.transfer_last_text=self.clipboard.read()
            except Exception:pass
        self.scanner.synchronize();self.interface.set_transfer_files([])
    def selected_transfer_paths(self,paths=None):
        self.ensure_project()
        if paths is None:paths=list(self.transfer_paths.values())
        if isinstance(paths,str):paths=paths.splitlines()
        items=self.language.inspect_paths(list(paths))
        if not items:raise ValueError("No hay archivos seleccionados")
        invalid=[item["name"] for item in items if item["status"]!="existing"]
        if invalid:raise FileNotFoundError("Archivos no disponibles:\n"+"\n".join(invalid))
        return [item["name"] for item in items]
    def transfer_buttons(self,cancel):
        self.browser.guard(cancel);window=self.browser.window();bounds=window.rectangle();send=[];stop=[]
        for wrapper in window.descendants(control_type="Button"):
            cancel.check()
            try:
                element=wrapper.element_info.element
                if self.browser.element_value(element,"CurrentIsOffscreen",False):continue
                if self.browser.browser_chrome_element(element):continue
                rect=wrapper.rectangle()
                if rect.width()<4 or rect.height()<4 or rect.right<=bounds.left or rect.left>=bounds.right or rect.bottom<=bounds.top or rect.top>=bounds.bottom:continue
                name=str(self.browser.element_value(element,"CurrentName","")).strip().casefold();identifier=str(self.browser.element_value(element,"CurrentAutomationId","")).strip().casefold();enabled=bool(self.browser.element_value(element,"CurrentIsEnabled",False))
                if name in self.STOP_NAMES or identifier in self.STOP_IDS:
                    stop.append(wrapper);continue
                if name not in self.SEND_NAMES and identifier not in self.SEND_IDS:continue
                if not enabled:continue
                score=200 if identifier in self.SEND_IDS else 100
                if name in {"send prompt","send message","enviar mensaje","enviar solicitud","enviar prompt"}:score+=50
                send.append((score,wrapper))
            except Exception:continue
        send.sort(key=lambda item:item[0],reverse=True);return send,stop
    def confirm_transfer_conversation(self,cancel):
        self.browser.wait_foreground(cancel,2);target=normalize_chat_url(self.configuration.get("chat_url"));current=self.browser.address_value(cancel)
        if not self.browser.conversation_matches(current,target):current=self.browser.confirmed_url(cancel)
        if not self.browser.conversation_matches(current,target):raise RuntimeError("La conversación activa no corresponde a la URL configurada")
    def submit_transfer(self,cancel,report):
        cancel.check();self.confirm_transfer_conversation(cancel);report("Código completo · Localizando botón Enviar");deadline=time.monotonic()+8;button=None
        while time.monotonic()<deadline:
            cancel.check();self.browser.wait_foreground(cancel,2);candidates,stop=self.transfer_buttons(cancel)
            if not stop and candidates and (len(candidates)==1 or candidates[0][0]>candidates[1][0]):
                button=candidates[0][1];break
            if cancel.wait(.15):cancel.check()
        if button is None:raise RuntimeError("No se encontró un botón Enviar habilitado e inequívoco")
        self.browser.guard(cancel);current=self.browser.address_value(cancel);target=normalize_chat_url(self.configuration.get("chat_url"))
        if not self.browser.conversation_matches(current,target):raise RuntimeError("No se pudo verificar la conversación antes de enviar")
        element=button.element_info.element
        if not self.browser.element_value(element,"CurrentIsEnabled",False) or self.browser.element_value(element,"CurrentIsOffscreen",True):raise RuntimeError("El botón Enviar dejó de estar disponible")
        try:invoke=button.iface_invoke
        except Exception:invoke=None
        report("Accionando botón Enviar")
        try:
            if invoke is not None:invoke.Invoke()
            else:button.click_input()
        except Exception as error:return {"confirmed":False,"message":f"Resultado del envío incierto: {error}. No se realizará otro intento."}
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if cancel.is_set() or not self.browser.foreground():break
            try:
                _,stop=self.transfer_buttons(cancel)
                if stop:
                    report("Envío confirmado · ChatGPT inició la respuesta");return {"confirmed":True,"message":"Mensaje enviado"}
            except Exception:break
            if cancel.wait(.15):break
        return {"confirmed":False,"message":"Botón Enviar accionado · Confirmación no disponible"}
    def start_transfer(self,paths=None):
        self.ensure_idle();paths=self.selected_transfer_paths(paths)
        if not normalize_chat_url(self.configuration.get("chat_url")):raise RuntimeError("Configura la URL de ChatGPT")
        self.require_browser();self.stop_scanner();language=self.language;self.status("Preparando transferencia","busy","transfer");self.interface.close_panel(False);self.browser.activate()
        def work(cancel,report):
            prepared=language.prepare(paths,cancel,report);cancel.check();result=language.deliver(prepared,cancel,report);cancel.check()
            if not isinstance(result,dict) or result.get("files")!=len(paths):raise RuntimeError("No se confirmó la transferencia de todos los archivos")
            if result.get("success") is False:raise RuntimeError("La transferencia no terminó correctamente")
            try:submission=self.submit_transfer(cancel,report)
            except Exception as error:submission={"confirmed":False,"message":f"Código completo en el chat · {error}"}
            return {"prepared":prepared,"result":result,"submission":submission}
        def completed(value):
            self.last_transfer=value["prepared"];result=value["result"];submission=value["submission"];self.clear_transfer_after_success()
            if submission["confirmed"]:self.status(f"{result['files']} archivos enviados","success","transfer")
            else:
                self.interface.show_panel("transfer",False);self.status(submission["message"],"warning","transfer")
        def failed(message):
            self.interface.show_panel("transfer",False);self.status(message,"error","transfer")
        self.run("transfer","transfer",work,completed,failed)
    def clear_transfer_after_success(self):self.transfer_paths.clear();self.interface.set_transfer_files([]);self.stop_countdown()
    def copy_transfer(self,paths=None):
        self.ensure_idle();paths=self.selected_transfer_paths(paths);self.stop_scanner();language=self.language
        def work(cancel,report):
            prepared=language.prepare(paths,cancel,report);cancel.check();language.copy_transfer(prepared);return prepared
        def completed(prepared):
            self.last_transfer=prepared;self.status(f"{prepared['files']} archivos copiados","success","transfer")
        self.run("transfer","transfer",work,completed)
    def toggle_receive(self,active):
        if not active:
            self.stop_receiving();self.status("RECEIVE OFF","success","receiver");return
        self.ensure_idle();self.ensure_project()
        if self.receiving:return
        self.stop_scanner();self.deferred_version=None
        if not self.browser.authorized():
            windows=self.browser.windows()
            if windows:
                handle=self.interface.choose_browser(windows)
                if handle is not None:self.browser.authorize(handle);self.interface.set_authorized(True);self.browser_was_authorized=True
        self.receive_target=None;self.receive_queue.clear();self.receive_error=None;self.receive_sequence=self.clipboard.sequence();self.start_scanner("receiver");self.set_receive_stage("filename");self.refresh_received()
        if self.browser.authorized():
            self.status("RECEIVE ON · Esperando nombre de archivo","success","receiver");self.browser.activate()
        else:self.status("RECEIVE ON · Portapapeles activo. Autoriza Brave para detectar selecciones.","warning","receiver")
    def set_receive_stage(self,stage):
        self.receive_stage=stage;self.interface.set_receive_stage(stage,self.receive_target["name"] if self.receive_target else None)
    def refresh_received(self):
        items=list(self.receive_records.values())
        if self.receive_error:items.append({"name":"Selección inválida","status":"invalid","message":"Error","path":self.receive_error})
        self.interface.set_received(items)
    def update_receive_record(self,name,path,status,message):
        self.receive_records[name.casefold()]={"name":name,"path":str(path),"status":status,"message":message};self.refresh_received()
    def receive_failure(self,message,name=None):
        self.receive_error=str(message)
        if name and name.casefold() in self.receive_records:
            entry=self.receive_records[name.casefold()];entry["status"]="invalid";entry["message"]="Error";entry["path"]=str(message)
        self.refresh_received();self.status(str(message),"error","receiver")
    def filename_candidate(self,text,strict=False):
        text=normalize_text(str(text)).strip();lines=[line.strip() for line in text.split("\n") if line.strip() and not line.strip().startswith(("```","~~~"))]
        if len(lines)!=1:
            if strict:raise ValueError("Selecciona únicamente el nombre de un archivo")
            return None
        value=lines[0];marker=self.infrastructure.protocol.BEGIN.fullmatch(value)
        if marker:value=marker.group(2)
        cleaned=self.infrastructure.path_selection.clean(value)
        if not cleaned:
            if strict:raise ValueError("No se identificó un nombre de archivo")
            return None
        value,quoted=cleaned
        if not value or any(character in value for character in '<>|?*{};()=,"'):
            if strict:raise ValueError("La selección no corresponde a una ruta válida")
            return None
        extension=Path(value.replace("\\","/")).suffix.casefold()
        if not extension or not re.fullmatch(r"\.[a-zA-Z0-9_+-]+",extension):
            if strict:raise ValueError("No se identificó una extensión de archivo")
            return None
        if not strict and not quoted and any(character.isspace() for character in value):return None
        return value
    def receiver_language(self,name):
        extension=Path(name).suffix.casefold()
        if extension not in self.RECEIVER_EXTENSIONS:raise ValueError(f"Extensión no admitida: {extension or 'sin extensión'}. Solo .cpp, .hpp y .py")
        return self.languages["Python" if extension==".py" else "C++"]
    def identify_receive_file(self,text):
        value=self.filename_candidate(text,True);self.receiver_language(value);name=self.infrastructure.path_selection.resolve(self.project,value);language=self.receiver_language(name);path=self.project.resolve(name)
        if path.exists() and not path.is_file():raise ValueError(f"La ruta corresponde a un directorio: {name}")
        relative=self.project.project_relative(name);excluded={str(item).casefold() for item in self.configuration.get("exclude",[])}
        if any(part.casefold() in excluded for part in Path(relative).parts):raise ValueError(f"Ruta excluida del proyecto: {name}")
        return {"name":name,"path":str(path),"relative":relative,"language":language.name,"exists":path.is_file(),"generation":self.scan_generation}
    def process_receive_filename(self,text):
        if not self.receiving:return
        try:target=self.identify_receive_file(text)
        except Exception as error:self.receive_failure(str(error));return
        if self.receive_target and self.receive_target["name"].casefold()==target["name"].casefold():
            self.status(f"Esperando código: {target['name']}","success","receiver");return
        self.receive_target=target;self.receive_error=None
        if target["exists"]:
            self.update_receive_record(target["name"],target["path"],"existing","Existente");self.set_receive_stage("waiting");self.status(f"Esperando código: {target['name']}","success","receiver")
        else:
            self.update_receive_record(target["name"],target["path"],"new","Nuevo");self.set_receive_stage("creating");self.create_receive_file(target)
    def create_receive_file(self,target):
        if not self.receiving or self.receive_target is not target:return
        name=target["name"]
        try:
            path=self.project.resolve(name);path.parent.mkdir(parents=True,exist_ok=True);path=self.project.resolve(name);created=False
            try:
                with path.open("xb"):pass
                created=True
            except FileExistsError:
                if not path.is_file():raise ValueError(f"La ruta no es un archivo: {name}")
            self.update_receive_index(path);self.update_receive_record(name,path,"new" if created else "existing","Nuevo" if created else "Existente");self.set_receive_stage("waiting");self.status(f"Esperando código: {name}","success","receiver")
        except Exception as error:
            self.receive_failure(str(error),name);self.receive_target=None;self.receive_queue.clear();self.receive_sequence=self.clipboard.sequence();self.set_receive_stage("filename")
    def update_receive_index(self,path):
        root,_=self.project.require();path=Path(path);stat=path.stat();relative=path.relative_to(root).as_posix()
        with self.project.lock:
            self.project.entries[relative]={"kind":"file","size":stat.st_size,"mtime":stat.st_mtime_ns}
            parent=path.parent
            while parent!=root:
                self.project.entries[parent.relative_to(root).as_posix()]={"kind":"dir"};parent=parent.parent
    def capture_receive_clipboard(self):
        if not self.receiving:return
        sequence=self.clipboard.sequence()
        if sequence==self.receive_sequence:return
        text=self.clipboard.read();after=self.clipboard.sequence()
        if sequence!=after:return
        self.receive_sequence=sequence;self.scanner.sequence=sequence
        if text:self.receive_queue.append((sequence,normalize_text(text)))
    def drain_receive_queue(self):
        if self.closing or not self.receiving or self.busy():return
        if self.receive_stage in ("creating","saving"):return
        while self.receive_queue and self.receiving and not self.busy():
            sequence,text=self.receive_queue.popleft()
            if self.receive_target is None:self.process_receive_filename(text)
            else:self.process_receive_code(text)
            if self.receive_stage in ("creating","saving"):break
    def process_receive_code(self,text):
        if not self.receiving or self.receive_target is None or self.receive_stage!="waiting":return
        target=self.receive_target;name=target["name"];language=self.languages[target["language"]];candidate=self.filename_candidate(text,False)
        if candidate:
            self.process_receive_filename(candidate);return
        try:
            content=normalize_text(text)
            if self.infrastructure.protocol.detect(content):
                blocks=self.infrastructure.protocol.decode(content)
                if len(blocks)!=1:raise ValueError("Se esperaba el código de un único archivo")
                incoming=self.infrastructure.path_selection.resolve(self.project,blocks[0].name)
                if incoming.casefold()!=name.casefold():raise ValueError(f"El código recibido corresponde a {incoming}, no a {name}")
                content=blocks[0].text
            content=language.policy.unwrap(name,content)
            if not content.strip():raise ValueError("El código recibido está vacío")
            language.policy.validate_content(name,content);block=FileBlock(name,content);data=block.normalized().encode("utf-8")
        except Exception as error:
            self.receive_failure(f"Código no guardado: {error}");return
        self.receive_error=None;self.set_receive_stage("saving")
        try:
            path=self.project.resolve(name)
            if path.exists() and not path.is_file():raise ValueError(f"La ruta no es un archivo: {name}")
            previous=path.read_bytes() if path.is_file() else None;changed=previous!=data
            if changed:atomic_write(path,data)
            self.update_receive_index(path);self.update_receive_record(name,path,"saved","Guardado" if changed else "Sin cambios");self.receive_target=None;self.receive_error=None;self.set_receive_stage("filename");self.status(f"Guardado: {name} · {len(content)} caracteres","success","receiver");self.scanner.reset_mouse();self.scanner.last_text=None
        except Exception as error:
            self.receive_failure(f"No se pudo guardar {name}: {error}");self.set_receive_stage("waiting")
    def poll_selection(self):
        if self.closing or not self.scanner.active:return
        try:
            if self.receiving:
                if self.busy():return
                self.capture_receive_clipboard()
                if self.receive_queue:
                    self.drain_receive_queue();return
                if self.receive_target is not None:return
            if self.busy():self.scanner.synchronize();return
            mode=self.scanner.mode;event=self.scanner.poll(True)
            if not event or event["mode"]!=self.scanner.mode:return
            if event["type"]=="clipboard":self.route_selection(mode,event.get("text"),True,self.scanner.sequence)
            elif event["type"]=="selection":self.scan_browser_selection(mode)
        except Exception as error:
            if self.receiving:self.receive_failure(str(error))
            else:self.status(str(error),"error",self.scanner.mode)
            self.scanner.reset_mouse()
    def route_selection(self,mode,text,automatic=True,sequence=None):
        if not text:return
        if automatic and (not self.scanner.active or self.scanner.mode!=mode):return
        if mode=="transfer":
            text=self.scanner.accept(text)
            if text:self.process_transfer_text(text,automatic)
        elif mode=="receiver":
            self.receive_sequence=sequence if sequence is not None else self.clipboard.sequence();self.scanner.sequence=self.receive_sequence
            if self.receive_target is None:self.process_receive_filename(text)
            else:
                self.receive_queue.append((self.receive_sequence,normalize_text(text)))
                if not self.busy():self.drain_receive_queue()
    def scan_browser_selection(self,mode):
        if self.busy() or not self.scanner.active or self.scanner.mode!=mode or not self.browser.foreground():return
        if mode=="receiver" and self.receive_target is not None:return
        generation=self.scan_generation
        if mode=="transfer":self.stop_countdown()
        def work(cancel,report):
            if cancel.wait(.06):cancel.check()
            text=self.browser.copy_selection(cancel,timeout=1.0 if mode=="receiver" else .65);return {"text":text,"sequence":self.clipboard.sequence()}
        def completed(result):
            if generation!=self.scan_generation or not self.scanner.active or self.scanner.mode!=mode:return
            text=result["text"]
            if not text:
                if mode=="receiver":self.receive_failure("No se pudo leer el texto seleccionado")
                return
            self.route_selection(mode,text,True,result["sequence"])
            if mode=="transfer" and self.transfer_paths and not self.transfer_timer.isActive():self.schedule_transfer()
        def failed(message):
            if generation==self.scan_generation and self.scanner.mode==mode and mode=="receiver":self.receive_failure(str(message))
        self.run("scan",None,work,completed,failed,lock=mode!="receiver")
    def update_build_command(self):
        try:self.interface.set_build_command(self.build_manager.command(self.language_name))
        except Exception as error:self.interface.set_build_command(str(error))
    def start_build(self):
        if self.closing or "build" in self.jobs:return
        self.ensure_idle();self.ensure_project();self.stop_scanner();self.deferred_version=None;language=self.language_name;self.last_build=None;self.interface.build.set_output("");self.interface.build.copy_button.setEnabled(False);self.update_build_command();self.status(f"Iniciando BUILD de {language}","busy","build")
        def work(cancel,report):
            cancel.check();return self.build_manager.build(language,cancel,report)
        def completed(result):
            self.last_build=result;self.interface.set_build_result(result);self.project.invalidate()
            if result.get("success"):
                if result.get("launched"):
                    executable=Path(result["executable"]).name;message=f"BUILD correcto · {executable} iniciado" if result.get("process_running") else f"BUILD correcto · {executable} finalizó"
                else:message="BUILD completado"
                self.status(message,"success","build")
            elif result.get("compiled"):self.status("Compilación correcta · Error al ejecutar","error","build")
            else:self.status("BUILD fallido","error","build")
        def failed(message):
            self.last_build={"success":False,"code":1,"output":str(message),"diagnostics":str(message),"errors":1,"warnings":0};self.interface.set_build_result(self.last_build);self.status(str(message),"error","build")
        self.run("build","build",work,completed,failed)
    def copy_build_errors(self):
        if not self.last_build or not self.last_build.get("diagnostics"):raise RuntimeError("No hay errores disponibles")
        self.clipboard.write(self.last_build["diagnostics"]);self.status("Errores copiados","success","build")
    def version_data(self,selected=None,cancel=None,report=lambda message:None):
        history=self.versioning.history()
        if selected not in {version["id"] for version in history}:selected=history[-1]["id"] if history else None
        if cancel:cancel.check()
        tree=self.versioning.tree(selected) if selected else self.versioning.live_tree(cancel,report)
        return {"history":history,"selected":selected,"tree":tree}
    def update_versions(self,data):self.interface.set_versions(data["history"],data["tree"],data["selected"])
    def refresh_versions(self):
        if self.receiving:return
        self.ensure_idle();self.ensure_project();selected=self.interface.versions.selected;versions=self.interface.versions.versions
        if not versions or selected==versions[-1]["id"]:selected=None
        def work(cancel,report):
            cancel.check();report("Consultando historial");return self.version_data(selected,cancel,report)
        def completed(data):
            self.update_versions(data);self.status("Historial actualizado" if data["history"] else "Archivos actuales · Sin versiones registradas","success","versions")
        self.run("versions_refresh","versions",work,completed)
    def select_version(self,identifier):
        if not identifier or self.receiving or self.interface.active_panel!="versions":return
        if self.busy():self.deferred_version=identifier;return
        self.ensure_project()
        def work(cancel,report):
            cancel.check();return {"id":identifier,"tree":self.versioning.tree(identifier)}
        self.run("version_select",None,work,lambda result:self.interface.set_version_tree(result["id"],result["tree"]))
    def create_version(self,payload):
        self.ensure_idle();self.ensure_project();description=self.interface.input("Nueva versión","Descripción","")
        if description is None:return
        def work(cancel,report):
            self.versioning.snapshot(description or "Versión manual","manual",cancel,report,True);return self.version_data()
        def completed(data):
            self.update_versions(data);self.status(f"Versión creada: {data['selected']}","success","versions")
        self.run("version_create","versions",work,completed)
    def view_version_file(self,payload):
        self.ensure_idle();identifier=payload["id"];name=payload["path"]
        def work(cancel,report):
            cancel.check()
            if identifier:return self.versioning.view_file(name,identifier)
            root,_=self.project.require();data=safe_path(root,name).read_bytes()
            try:return VersionComparison.text(data)
            except ValueError:return f"Contenido binario o codificación no compatible\nTamaño: {len(data)} bytes"
        self.run("version_view",None,work,lambda text:self.interface.show_text(f"{identifier or 'Actual'} · {name}",text))
    def compare_version_file(self,payload):
        self.ensure_idle();identifier=payload["id"];name=payload["path"]
        if not identifier:raise ValueError("No hay una versión histórica para comparar")
        def work(cancel,report):
            cancel.check();history=self.versioning.history()
            if not history:return ""
            current=history[-1]["id"]
            if current==identifier:
                current=history[-2]["id"] if len(history)>1 else identifier
                return self.versioning.compare_file(name,current,identifier)
            return self.versioning.compare_file(name,identifier,current)
        self.run("version_compare",None,work,lambda text:self.interface.show_text(f"Comparación · {name}",text or "Sin diferencias"))
    def show_file_history(self,payload):
        self.ensure_idle();name=payload["path"]
        def work(cancel,report):
            cancel.check();return self.versioning.file_history(name)
        def completed(history):
            labels={"A":"Agregado","M":"Modificado","D":"Eliminado"};text="\n".join(f"{version['id']}  {version['created'][:19].replace('T',' ')}  {labels.get(version['status'],version['status'])}\n    {version.get('description','')}" for version in reversed(history));self.interface.show_text(f"Historial · {name}",text or "Sin historial disponible")
        self.run("file_history",None,work,completed)
    def request_restore(self,payload):
        self.ensure_idle();self.ensure_project();identifier=payload.get("id");name=payload.get("path")
        if not identifier:raise ValueError("Selecciona una versión")
        def work(cancel,report):return self.versioning.plan_restore(identifier,name,cancel,report)
        def completed(plan):
            if plan["conflicts"]:
                self.interface.warning("Restauración bloqueada","\n".join(plan["conflicts"]));return
            if not plan["actions"]:
                self.status("No hay cambios que restaurar","success","versions");return
            text=f"Versión: {identifier}\nElemento: {name or 'Proyecto completo'}\nRestaurar: {plan['restore']}\nCrear: {plan['create']}\nEliminar: {plan['delete']}\nCrear carpetas: {plan['create_dirs']}\nRetirar carpetas vacías: {plan['remove_dirs']}\nExcluidos protegidos: {len(plan['protected'])}\n\nSe conservará un respaldo del estado actual."
            if self.interface.confirm("Confirmar restauración",text):self.deferred=lambda:self.restore_version(identifier,name,plan)
        self.run("restore_plan","versions",work,completed)
    def restore_version(self,identifier,name,preview):
        self.ensure_idle();self.stop_scanner()
        def work(cancel,report):
            current=self.versioning.plan_restore(identifier,name,cancel,report)
            if current["conflicts"] or current["actions"]!=preview["actions"]:raise RuntimeError("El proyecto cambió desde la confirmación. Revisa nuevamente la restauración.")
            result=self.versioning.restore(identifier,name,cancel,report);return {"result":result,"versions":self.version_data()}
        def completed(value):
            self.update_versions(value["versions"]);self.status("Restauración completada","success","versions")
        self.run("version_restore","versions",work,completed)
    def show_storage(self):
        self.ensure_idle();self.ensure_project()
        def work(cancel,report):
            cancel.check();return self.versioning.storage()
        def completed(result):
            self.interface.information("Almacenamiento",f"Versiones: {result['versions']}\nContenidos únicos: {result['blobs']}\nEspacio ocupado: {result['bytes']/1048576:.2f} MiB\n\n{result['directory']}")
        self.run("version_storage",None,work,completed)
    def copy_path(self,payload):
        path=payload.get("path")
        if path:self.clipboard.write(path);self.status("Ruta copiada","success","versions")
    def save_settings(self,payload):
        self.ensure_idle();self.ensure_project();self.configuration.update(**payload);self.interface.apply_configuration(self.configuration.snapshot());self.update_build_command();self.status("Configuración guardada","success","settings")
    def quit(self):
        if self.busy() and not self.interface.confirm("Salir","Existe una operación activa. ¿Cancelar y salir?"):return
        self.application.quit()
    def shutdown(self):
        if self.closing:return
        self.closing=True;self.logger.info("Cerrando CodeReceiver");self.scan_timer.stop();self.monitor_timer.stop();self.stop_scanner();self.tasks.cancel_all()
        try:self.build_manager.close()
        finally:
            try:self.infrastructure.close()
            finally:self.interface.close();self.logger.info("CodeReceiver cerrado")
def main():
    application=QApplication(sys.argv);application.setApplicationName("CodeReceiver");application.setApplicationVersion("1.3.8");application.setOrganizationName("CodeReceiver");application.setQuitOnLastWindowClosed(False)
    if os.name!="nt":
        QMessageBox.critical(None,"CodeReceiver","Esta versión requiere Windows.");return 1
    DATA_DIRECTORY.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(DATA_DIRECTORY/"application.lock"))
    if not lock.tryLock(0):
        QMessageBox.warning(None,"CodeReceiver","Ya existe una instancia activa.");return 1
    try:
        receiver=CodeReceiver(application);receiver.start();return application.exec()
    except Exception as error:
        logging.getLogger("CodeReceiver").exception("Error fatal");QMessageBox.critical(None,"CodeReceiver",str(error));return 1
    finally:lock.unlock()
if __name__=="__main__":sys.exit(main())
