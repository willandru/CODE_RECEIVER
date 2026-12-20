
from infrastructure import safe_path
from versioning import VersionComparison
class VersionsMixin:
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
            cancel.check()
            self.versioning.snapshot("Push manual","manual",cancel,report,True)
            cancel.check()
            return self.version_data()
        def completed(data):
            self.update_versions(data)
            self.status(f"PUSH creado: {data['selected']}","success","versions")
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
