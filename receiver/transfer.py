
import time
from infrastructure import normalize_chat_url
from infra.brave_launcher import ensure_brave
class TransferMixin:
    QUICK_MESSAGES={"Hola","Buenos días","Buenas tardes","Buenas noches","¿Cómo estás?","Muchas gracias","Continuemos.","Tengo una pregunta."}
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
    def restore_transfer_scanner(self):
        if self.closing or not self.project.root or self.transferring_scan:return
        self.start_scanner("transfer");self.scanner.synchronize()
    def send_quick_message(self,message):
        self.ensure_idle()
        message=str(message or "").strip()
        if message not in self.QUICK_MESSAGES:raise ValueError("Mensaje rápido no válido")
        target=normalize_chat_url(self.configuration.get("chat_url"))
        if not target:raise RuntimeError("Configura la URL de ChatGPT en Configuración")
        self.stop_scanner()
        browser=self.browser
        def work(cancel,report):
            ensure_brave(browser,target,cancel,report)
            report("Localizando conversación configurada")
            browser.focus_composer(cancel,report,url=target)
            cancel.check()
            report("Comprobando que el editor esté vacío")
            inserted=browser.paste_text([message],cancel,report,interval=browser.EDITOR_KEY_DELAY)
            cancel.check()
            if inserted!=len(message):raise RuntimeError("No se confirmó la longitud del mensaje insertado")
            report("Verificando conversación y localizando Enviar")
            submission=self.submit_transfer(cancel,report)
            return {"message":message,"submission":submission}
        def completed(value):
            self.interface.set_authorized(self.browser.authorized())
            submission=value["submission"]
            if submission.get("confirmed"):self.status(f"Mensaje enviado: {value['message']}","success")
            else:self.status(submission.get("message","No se pudo confirmar el envío del mensaje"),"warning")
        self.run("quick_message",None,work,completed)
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
        except Exception as error:self.status(str(error),"error","transfer")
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
        cancel.check();self.confirm_transfer_conversation(cancel);report("Mensaje completo · Localizando botón Enviar");deadline=time.monotonic()+8;button=None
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
        report("Botón Enviar accionado correctamente")
        return {"confirmed":True,"message":"Acción de envío ejecutada correctamente"}
    def start_transfer(self,paths=None):
        self.ensure_idle();resume_scanner=self.transferring_scan;paths=self.selected_transfer_paths(paths)
        if not normalize_chat_url(self.configuration.get("chat_url")):raise RuntimeError("Configura la URL de ChatGPT")
        self.require_browser();self.browser.activate()
        language=self.language
        if resume_scanner:self.stop_scanner()
        self.status("Preparando transferencia","busy","transfer");self.interface.close_panel(False)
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
            self.interface.show_panel("transfer",False)
            if resume_scanner:
                try:self.restore_transfer_scanner()
                except Exception as error:self.logger.exception("No se pudo recuperar TRANSFER");self.status(f"{message} · Error recuperando TRANSFER: {error}","error","transfer");return
            self.status(message,"error","transfer")
        try:self.run("transfer","transfer",work,completed,failed)
        except Exception:
            if resume_scanner:
                try:self.restore_transfer_scanner()
                except Exception:self.logger.exception("Error recuperando TRANSFER tras fallo de inicialización")
            raise
    def clear_transfer_after_success(self):self.transfer_paths.clear();self.interface.set_transfer_files([]);self.stop_countdown()
    def copy_transfer(self,paths=None):
        self.ensure_idle();paths=self.selected_transfer_paths(paths);self.stop_scanner();language=self.language
        def work(cancel,report):
            prepared=language.prepare(paths,cancel,report);cancel.check();language.copy_transfer(prepared);return prepared
        def completed(prepared):
            self.last_transfer=prepared;self.status(f"{prepared['files']} archivos copiados","success","transfer")
        self.run("transfer","transfer",work,completed)
