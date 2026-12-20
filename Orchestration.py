import time,subprocess
from pathlib import Path
from infrastructure import normalize_chat_url,safe_path
from versioning import VersionComparison
class Orchestration:
    def open_terminal(self):
        try:
            root,_=self.project.require()
            subprocess.Popen(["powershell.exe","-NoLogo"],cwd=str(root),creationflags=subprocess.CREATE_NEW_CONSOLE)
            self.status(f"PowerShell abierto: {root}","success")
        except Exception as error:self.status(f"No se pudo abrir PowerShell: {error}","error")
    def dispatch(self,action,payload):
        if self.closing:return
        function=self.actions.get(action)
        if function is None:self.status(f"Acción desconocida: {action}","error");return
        try:self.logger.info("Acción: %s",action);function(payload)
        except Exception as error:self.logger.exception("Error en acción %s",action);self.status(str(error),"error",self.interface.active_panel)
    def status(self,message,level="success",panel=None):
        message=str(message);self.interface.set_status(message,level,panel);log_level=logging.ERROR if level=="error" else logging.WARNING if level=="warning" else logging.INFO;self.logger.log(log_level,"[%s] %s",panel or "application",message)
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
    def create_version(self,payload=None):
        if self.closing or "version_create" in self.jobs:return
        self.ensure_idle();self.ensure_project()
        self.status("Creando PUSH","busy","versions")
        def work(cancel,report):
            cancel.check();self.versioning.snapshot("PUSH","manual",cancel,report,True);cancel.check();return self.version_data()
        def completed(data):
            self.update_versions(data);self.status(f"PUSH creado: {data['selected']}","success","versions")
        def failed(message):
            self.status(f"Error creando PUSH: {message}","error","versions")
        self.run("version_create","versions",work,completed,failed)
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
