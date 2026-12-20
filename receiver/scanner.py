
from infrastructure import normalize_text
class ScannerMixin:
    def monitor_browser(self):
        if self.closing:return
        authorized=self.browser.authorized();self.interface.set_authorized(authorized)
        if not authorized and self.browser_was_authorized and self.receiving:self.status("Brave no disponible; portapapeles activo","warning","receiver")
        if not authorized and self.transferring_scan:self.stop_countdown()
        self.browser_was_authorized=authorized
        if self.busy() or self.scanner.active or self.auto_project_switching:return
        url=self.active_brave_conversation()
        if not url:return
        identifier=self.configuration.find_project_by_chat_url(url)
        if identifier and identifier!=self.configuration.get("active_project"):
            try:self.auto_select_project(identifier)
            except Exception as error:self.logger.exception("Error en cambio automático de proyecto");self.status(f"No se pudo cambiar automáticamente de proyecto: {error}","warning")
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
    def poll_selection(self):
        if self.closing or not self.scanner.active:return
        try:
            if self.receiving:
                if self.busy():return
                self.capture_receive_clipboard()
                if self.receive_queue:
                    self.drain_receive_queue();return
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
