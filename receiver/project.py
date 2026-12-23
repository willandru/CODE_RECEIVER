class ProjectMixin:
    def new_project(self,payload=None):
        if self.defer_scan(lambda:self.new_project(payload)):return
        self.ensure_idle();self.stop_scanner();self.interface.show_panel("project",False);self.interface.project.configure({"root":"","base":"."})
    def edit_project(self,payload=None):
        if self.defer_scan(lambda:self.edit_project(payload)):return
        self.ensure_idle();self.stop_scanner();configuration=self.configuration.get_project(payload) if payload else self.configuration.snapshot();self.interface.show_panel("project",False);self.interface.project.configure(configuration)
    def remove_project(self,identifier):
        if self.defer_scan(lambda:self.remove_project(identifier)):return
        self.ensure_idle();record=self.configuration.get_project(identifier);name=record.get("project_name") or record["root"]
        if not self.interface.confirm("Eliminar proyecto",f"¿Retirar {name} de CodeReceiver?\n\nNo se eliminarán sus archivos ni su historial de versiones."):return
        active=identifier==self.configuration.get("active_project") or identifier==self.project.identifier
        if active:
            self.stop_scanner();self.transfer_timer.stop();self.clear_received();self.clear_transfer(True);self.last_transfer=None;self.last_build=None;self.deferred_version=None;self.auto_project_switching=False;self.scan_generation+=1;self.browser_probe_epoch+=1
        configuration=self.project.remove(identifier);self.interface.apply_configuration(configuration);self.logger.info("Proyecto retirado del registro: %s",name)
        if not active:
            self.status(f"Proyecto eliminado: {name}","success","project");return
        self.interface.set_versions([],{},None);self.interface.set_transfer_files([]);self.interface.build.set_output("");self.interface.build.copy_button.setEnabled(False);self.interface.set_build_command("");self.interface.close_panel()
        self.status(f"Proyecto eliminado: {name}","success","project")
        remaining=configuration.get("projects",[])
        if remaining:self.select_project(remaining[0]["id"])
        else:self.status("Sin proyecto seleccionado","success","project")
    def restore_project(self):
        root=self.configuration.get("root")
        if root:self.load_project({"root":root,"base":self.configuration.get("base",".")})
    def select_project(self,identifier):
        if identifier==self.configuration.get("active_project") and self.project.root:return
        if self.defer_scan(lambda:self.select_project(identifier)):return
        self.ensure_idle();record=self.configuration.get_project(identifier);self.load_project({"root":record["root"],"base":record.get("base",".")})
    def auto_select_project(self,identifier):
        if not identifier or self.closing or self.auto_project_switching:return
        if identifier==self.configuration.get("active_project") and self.project.root:return
        if self.busy():return
        try:
            record=self.configuration.get_project(identifier)
            self.auto_project_switching=True
            self.logger.info("Cambio automático de proyecto solicitado: %s",record.get("project_name",identifier))
            if self.scanner.active:
                self.logger.info("Deteniendo scanner del proyecto anterior: %s",self.scanner.mode)
                self.stop_scanner()
            self.load_project({"root":record["root"],"base":record.get("base",".")})
        except Exception:
            self.auto_project_switching=False
            raise
    def load_project(self,payload):
        if self.defer_scan(lambda:self.load_project(payload)):return
        self.ensure_idle();root=str(payload.get("root","")).strip();base=str(payload.get("base",".")).strip() or "."
        if not root:raise ValueError("Selecciona un proyecto")
        self.stop_scanner();self.clear_received();self.clear_transfer(True);self.last_transfer=None;self.last_build=None;self.deferred_version=None;self.status("Cargando proyecto","busy","project")
        def work(cancel,report):
            cancel.check();self.project.load(root,base,cancel,report,True);return self.project_result()
        self.run("project","project",work,self.project_loaded,self.project_error)
    def project_result(self):
        root,base=self.project.require();return {"root":str(root),"base":str(base),"name":root.name,"configuration":self.configuration.snapshot()}
    def project_loaded(self,result):
        self.auto_project_switching=False;self.interface.apply_configuration(result["configuration"]);self.interface.set_versions([],{},None);self.interface.set_transfer_files([]);self.interface.build.set_output("");self.interface.build.copy_button.setEnabled(False);self.update_build_command();self.status(f"Proyecto cargado: {result['name']}","success","project");self.interface.close_panel();self.logger.info("Proyecto activo sin carga de historial: %s",result["root"])
    def project_error(self,message):
        self.auto_project_switching=False;self.interface.apply_configuration(self.configuration.snapshot());self.interface.show_panel("project",False);self.status(message,"error","project")
    def panel_open(self,name):
        if name=="project":self.interface.project.configure(self.configuration.snapshot())
        elif name=="settings":self.interface.settings.configure(self.configuration.snapshot())
        elif name=="transfer":self.refresh_transfer()
        elif name=="receiver":self.refresh_received()
        elif name=="build":
            self.interface.build.configure(self.configuration.snapshot())
            self.interface.build.set_busy(self.busy())
            if not self.project.root:self.status("Selecciona un proyecto","warning","build")
        elif name=="versions":
            if not self.project.root:self.status("Selecciona un proyecto","warning","versions")
            elif not self.busy():
                self.deferred_version=None;self.refresh_versions()
            elif "scan" in self.jobs:self.defer_scan(self.resume_versions_if_visible)
            else:self.status("Hay una operación activa","warning","versions")
    def resume_versions_if_visible(self):
        if self.interface.active_panel=="versions" and self.project.root and not self.busy():self.refresh_versions()
    def panel_close(self,name):
        if name=="versions":self.deferred_version=None
    def save_settings(self,payload):
        self.ensure_idle();self.ensure_project();payload=dict(payload);panel="build" if "build_command" in payload else "settings"
        if panel=="build":
            identifier=payload.pop("project_id",None)
            if identifier!=self.configuration.get("active_project") or identifier!=self.project.identifier:raise RuntimeError("El proyecto activo ha cambiado. Abre nuevamente la configuración BUILD")
        self.configuration.update(**payload);configuration=self.configuration.snapshot();self.interface.apply_configuration(configuration);self.update_build_command()
        if panel=="build":self.interface.build.configure(configuration)
        self.status("Configuración BUILD guardada" if panel=="build" else "Configuración guardada","success",panel)
