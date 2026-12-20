
import os,threading
from pathlib import Path
from datetime import datetime,timezone
from infrastructure import DATA_DIRECTORY,Cancellation,hash_bytes,read_json,write_json,normalize_path,safe_path
from versioning_modules.policy import VersionPolicy
from versioning_modules.storage import ContentStore,VersionStore
from versioning_modules.comparison import VersionComparison
from versioning_modules.snapshot import SnapshotBuilder
from versioning_modules.restoration import RestorationPlan
from versioning_modules.workspace import WorkspaceStore
class VersionManager:
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.project=infrastructure.project;self.filesystem=infrastructure.filesystem;self.configuration=infrastructure.configuration;self.policy=VersionPolicy(self.configuration);self.lock=threading.RLock();self.root=None;self.directory=None;self.store=None;self.content=None;self.builder=None;self.workspace=None;self.active_head=None
    def bind(self):
        root,_=self.project.require();root=root.resolve()
        if self.root==root and self.store is not None:return
        if DATA_DIRECTORY.resolve().is_relative_to(root):raise ValueError("El proyecto no puede contener el almacenamiento interno de CodeReceiver")
        identifier=hash_bytes(os.path.normcase(str(root)).encode("utf-8"));directory=DATA_DIRECTORY/"versions"/identifier;directory.mkdir(parents=True,exist_ok=True);metadata=directory/"project.json";project_metadata={"root":str(root),"identifier":identifier}
        if read_json(metadata,None)!=project_metadata:write_json(metadata,project_metadata)
        store=VersionStore(directory/"history");content=ContentStore(directory/"content");builder=SnapshotBuilder(self.filesystem,self.policy,content);workspace=WorkspaceStore(directory/"workspaces")
        self.root=root;self.directory=directory;self.store=store;self.content=content;self.builder=builder;self.workspace=workspace
        exists,active=workspace.active()
        if not exists or active is not None and active not in store.versions:active=store.ordered()[-1]["id"] if store.ordered() else None;workspace.set_active(active)
        self.active_head=active
    @property
    def head(self):
        with self.lock:self.bind();return self.active_head
    def metadata(self,version):
        if version is None:return None
        return {key:value for key,value in version.items() if key!="entries"}
    def current(self):
        with self.lock:
            self.bind()
            return self.store.get(self.active_head) if self.active_head else None
    def history(self):
        with self.lock:
            self.bind();return [dict(version) for version in self.store.ordered()]
    def manifest(self,identifier=None):
        with self.lock:
            self.bind();version=self.store.get(identifier)
            return __import__("json").loads(__import__("json").dumps(version)) if version is not None else None
    def scan(self,cancel=None,report=lambda message:None):
        with self.lock:
            self.bind();return self.builder.scan(self.root,cancel,report)
    def tracked_entries(self,entries):
        return {name:entry for name,entry in entries.items() if entry.get("tracked")}
    def base_entries(self,identifier):
        if identifier is None:return {}
        version=self.store.get(identifier)
        if version is None:raise RuntimeError(f"Versión no disponible: {identifier}")
        return self.tracked_entries(version["entries"])
    def scan_workspace(self,cancel=None,report=lambda message:None):
        entries=self.builder.scan(self.root,cancel,report)
        return self.tracked_entries(entries)
    def save_workspace(self,identifier=None,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check();identifier=self.active_head if identifier is None else identifier
            entries=self.scan_workspace(cancel,report);base=self.base_entries(identifier);result=self.workspace.save(identifier,base,entries)
            report(f"WORKING guardado · {result['changes']} diferencias · {result['deleted']} eliminaciones")
            return result
    def workspace_entries(self,identifier):
        base=self.base_entries(identifier)
        return self.workspace.load(identifier,base)
    def apply_workspace(self,target,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();cancel.check();current=self.scan_workspace(cancel,report);pseudo={"id":"WORKING","entries":current};plan=RestorationPlan({"id":"WORKING","entries":target},current,self.policy,self.content)
        if plan.conflicts:raise RuntimeError("No se puede cambiar de nodo:\n"+"\n".join(plan.conflicts))
        if not plan.actions:return {"changes":0,"created_dirs":0,"removed_dirs":0}
        created=[];removed=[];previous={}
        try:
            for folder in plan.create_dirs:
                cancel.check();path=safe_path(self.root,folder)
                if path.exists():
                    if not path.is_dir():raise RuntimeError(f"Ruta bloqueada: {folder}")
                    continue
                path.mkdir(parents=True,exist_ok=True);created.append(folder)
            cancel.check();previous=self.filesystem.transaction(self.root,plan.changes)
            for folder in plan.remove_dirs:
                cancel.check();path=safe_path(self.root,folder)
                if not path.exists():continue
                if not path.is_dir():raise RuntimeError(f"Ruta modificada durante el cambio: {folder}")
                try:path.rmdir();removed.append(folder)
                except OSError:report(f"Directorio conservado porque contiene archivos: {folder}")
            cancel.check()
        except Exception as error:
            failures=[]
            try:
                for folder in reversed(removed):safe_path(self.root,folder).mkdir(parents=True,exist_ok=True)
                if previous:self.filesystem.transaction(self.root,previous)
                for folder in reversed(created):
                    try:safe_path(self.root,folder).rmdir()
                    except OSError:pass
            except Exception as recovery:failures.append(str(recovery))
            if failures:raise RuntimeError(f"Error cambiando de nodo: {error}; recuperación incompleta: {'; '.join(failures)}") from error
            raise
        return {"changes":len(plan.changes),"created_dirs":len(created),"removed_dirs":len(removed)}
    def checkout(self,identifier,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check()
            if not identifier or identifier not in self.store.versions:raise ValueError("Selecciona un nodo histórico válido")
            if identifier==self.active_head:
                self.save_workspace(self.active_head,cancel,report);return {"head":identifier,"changes":0}
            self.save_workspace(self.active_head,cancel,report)
            cancel.check();target=self.workspace_entries(identifier);result=self.apply_workspace(target,cancel,report)
            cancel.check();self.active_head=identifier;self.workspace.set_active(identifier);self.project.invalidate()
            report(f"WORKING actualizado desde {identifier}")
            return {"head":identifier,**result}
    def checkout_working(self,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check();entries=self.scan_workspace(cancel,report)
            return {"head":self.active_head,"tree":entries}
    def snapshot(self,description="Captura del proyecto",trigger="manual",cancel=None,report=lambda message:None,force=False):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check();entries=self.builder.scan(self.root,cancel,report);signature=self.builder.signature(entries);previous=self.store.get(self.active_head) if self.active_head else None
            if previous and previous["signature"]==signature and not force:
                report(f"Sin cambios desde {previous['id']}");return self.metadata(previous)
            changes=VersionComparison.compare(previous["entries"] if previous else {},entries);sequence=self.store.next_sequence();identifier=f"v{sequence:06d}";statistics={"added":0,"modified":0,"deleted":0,"renamed":0}
            for change in changes.values():
                entry=change["after"] or change["before"]
                if entry.get("kind")!="file" or not entry.get("tracked"):continue
                status=change["status"]
                if status=="A":statistics["added"]+=1
                elif status=="M":statistics["modified"]+=1
                elif status=="D" and not change.get("renamed_to"):statistics["deleted"]+=1
                elif status=="R":statistics["renamed"]+=1
            version={"id":identifier,"sequence":sequence,"parent":previous["id"] if previous else None,"created":datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),"description":str(description).strip() or "Sin descripción","trigger":trigger,"signature":signature,"entries":entries,"files":sum(entry["kind"]=="file" for entry in entries.values()),"directories":sum(entry["kind"]=="dir" for entry in entries.values()),"tracked_files":sum(entry["kind"]=="file" and entry["tracked"] for entry in entries.values()),"changes":statistics,"build":None}
            cancel.check();self.store.save(version);self.active_head=identifier;self.workspace.set_active(identifier);self.workspace.save(identifier,self.tracked_entries(entries),self.tracked_entries(entries));report(f"Versión registrada: {identifier}");return self.metadata(version)
    def initialize(self,cancel=None,report=lambda message:None):
        if cancel:cancel.check()
        with self.lock:self.bind();return self.current()
    def refresh(self,cancel=None,report=lambda message:None):
        if cancel:cancel.check()
        with self.lock:self.bind();self.store.load();report("Historial consultado sin crear versiones");return self.current()
    def tree(self,identifier=None,include_deleted=True):
        with self.lock:
            self.bind()
            if identifier=="WORKING":return self.live_tree()
            version=self.store.get(identifier)
            if version is None:return {}
            entries=version["entries"];parent=self.store.get(version["parent"]) if version.get("parent") else None;changes=VersionComparison.compare(parent["entries"] if parent else {},entries);result={}
            for name,entry in entries.items():
                change=changes.get(name,{});result[name]={**entry,"status":change.get("status","") if entry.get("tracked") else "","path":name}
                if change.get("renamed_from"):result[name]["renamed_from"]=change["renamed_from"]
            if include_deleted:
                for name,change in changes.items():
                    if change["status"]=="D" and change["before"].get("tracked"):
                        result[name]={**change["before"],"status":"D","deleted":True,"path":name}
                        if change.get("renamed_to"):result[name]["renamed_to"]=change["renamed_to"]
            return result
    def live_tree(self,cancel=None,report=lambda message:None):
        with self.lock:
            root,_=self.project.require();report("Consultando archivos actuales");entries=self.filesystem.inventory(root,cancel);patterns=self.policy.patterns()
            with self.project.lock:
                if self.project.root==root:self.project.entries=dict(entries);self.project.indexed=True
            return {name:{**entry,"tracked":self.policy.track(name,entry,patterns),"path":name,"status":""} for name,entry in entries.items()}
    def compare(self,first_identifier,second_identifier=None):
        with self.lock:
            self.bind();first=self.store.get(first_identifier);second=self.store.get(second_identifier)
            if not first or not second:raise ValueError("Versiones no disponibles")
            return VersionComparison.compare(first["entries"],second["entries"])
    def file_history(self,name):
        name=normalize_path(name)
        with self.lock:
            self.bind();result=[]
            for metadata in self.store.ordered():
                version=self.store.get(metadata["id"]);entry=version["entries"].get(name);parent=self.store.get(version["parent"]) if version.get("parent") else None;previous=parent["entries"].get(name) if parent else None
                if not VersionComparison.equivalent(previous,entry):
                    status="A" if previous is None else "D" if entry is None else "M";result.append({**metadata,"status":status,"file":entry})
            return result
    def read_file(self,name,identifier=None):
        name=normalize_path(name)
        with self.lock:
            self.bind();version=self.store.get(identifier)
            if version is None:raise RuntimeError("No hay versiones disponibles")
            entry=version["entries"].get(name)
            if not entry or entry["kind"]!="file":raise FileNotFoundError(f"{name} no existe en {version['id']}")
            if not entry.get("tracked") or not entry.get("hash"):raise ValueError(f"{name} está excluido del almacenamiento histórico")
            return self.content.get(entry["hash"])
    def view_file(self,name,identifier=None):
        data=self.read_file(name,identifier)
        try:return VersionComparison.text(data)
        except ValueError:return f"Archivo binario o codificación no compatible\nTamaño: {len(data)} bytes\nSHA-256: {hash_bytes(data)}"
    def compare_file(self,name,first_identifier,second_identifier=None):
        name=normalize_path(name)
        with self.lock:
            self.bind();first=self.store.get(first_identifier);second=self.store.get(second_identifier)
            if not first or not second:raise RuntimeError("Versiones no disponibles")
            def read(version):
                entry=version["entries"].get(name)
                if entry is None:return b""
                if entry["kind"]!="file" or not entry.get("hash"):raise ValueError(f"Contenido no disponible en {version['id']}: {name}")
                return self.content.get(entry["hash"])
            return VersionComparison.diff(read(first),read(second),f"{first['id']}/{name}",f"{second['id']}/{name}")
    def mark_build(self,identifier,result):
        with self.lock:
            self.bind();version=self.store.get(identifier)
            if not version:raise RuntimeError("No hay una versión asociada a BUILD")
            updated=dict(version);updated["build"]={"success":bool(result.get("success")),"code":result.get("code"),"errors":result.get("errors",0),"warnings":result.get("warnings",0),"date":datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")}
            self.store.save(updated);return self.metadata(updated)
    def plan_restore(self,identifier,name=None,cancel=None,report=lambda message:None):
        with self.lock:
            self.bind();version=self.store.get(identifier)
            if not version:raise RuntimeError("No hay versiones disponibles")
            if name is not None:
                name=normalize_path(name)
                if self.policy.excluded(name):raise ValueError(f"El elemento está excluido del versionado: {name}")
            entries=self.builder.scan(self.root,cancel,report);return RestorationPlan(version,entries,self.policy,self.content,name).summary()
    def cleanup_new_dirs(self,previous,paths):
        candidates=set()
        for name in paths:
            parts=name.split("/")
            for index in range(1,len(parts)):
                folder="/".join(parts[:index])
                if folder not in previous:candidates.add(folder)
        for folder in sorted(candidates,key=lambda value:-value.count("/")):
            try:safe_path(self.root,folder).rmdir()
            except OSError:pass
    def verify_baseline(self,baseline,changes):
        for name in changes:
            path=safe_path(self.root,name);entry=baseline.get(name)
            if entry is None:
                if path.exists():raise RuntimeError(f"El archivo apareció durante la operación: {name}")
            elif entry.get("kind")!="file" or not entry.get("hash"):raise RuntimeError(f"El elemento no dispone de respaldo: {name}")
            elif not path.is_file() or hash_bytes(path.read_bytes())!=entry["hash"]:raise RuntimeError(f"El archivo cambió durante la operación: {name}")
    def apply_changes(self,changes,description="Recepción de código",cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check();validated={}
            for name,data in changes.items():
                name=normalize_path(name)
                if self.policy.excluded(name):raise ValueError(f"No se puede modificar sin respaldo histórico: {name}")
                safe_path(self.root,name)
                if data is not None and not isinstance(data,bytes):raise TypeError(f"Contenido inválido: {name}")
                validated[name]=data
            if not validated:return self.current()
            backup=self.snapshot("Respaldo anterior a recepción","backup",cancel,report);baseline=self.store.get(backup["id"])["entries"];cancel.check();self.verify_baseline(baseline,validated);previous=self.filesystem.transaction(self.root,validated)
            try:version=self.snapshot(description,"receive",None,report,True)
            except Exception as error:
                try:self.filesystem.transaction(self.root,previous);self.cleanup_new_dirs(baseline,validated)
                except Exception as recovery:raise RuntimeError(f"Error de versionado: {error}; recuperación incompleta: {recovery}") from error
                raise
            self.project.invalidate();return version
    def restore(self,identifier,name=None,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check();target=self.store.get(identifier)
            if not target:raise RuntimeError("No hay versiones disponibles")
            if name is not None and self.policy.excluded(normalize_path(name)):raise ValueError(f"Elemento excluido: {name}")
            backup=self.snapshot("Respaldo anterior a restauración","backup",cancel,report);baseline=self.store.get(backup["id"])["entries"];plan=RestorationPlan(target,baseline,self.policy,self.content,name)
            if not plan.valid():raise RuntimeError("\n".join(plan.conflicts))
            if not plan.actions:return {"version":self.current(),"summary":plan.summary(),"skipped_dirs":[]}
            cancel.check();self.verify_baseline(baseline,plan.changes);previous=self.filesystem.transaction(self.root,plan.changes);created=[];removed=[];skipped=[]
            try:
                for folder in plan.create_dirs:
                    path=safe_path(self.root,folder)
                    if path.exists():
                        if not path.is_dir():raise RuntimeError(f"Ruta bloqueada: {folder}")
                        continue
                    path.mkdir(parents=True,exist_ok=False);created.append(folder)
                for folder in plan.remove_dirs:
                    path=safe_path(self.root,folder)
                    if not path.exists():continue
                    if not path.is_dir():raise RuntimeError(f"Ruta modificada durante restauración: {folder}")
                    try:path.rmdir();removed.append(folder)
                    except OSError:skipped.append(folder)
                label=f"Restauración de {name} desde {identifier}" if name else f"Restauración de {identifier}";version=self.snapshot(label,"restore",None,report,True)
            except Exception as error:
                try:
                    for folder in reversed(removed):safe_path(self.root,folder).mkdir(parents=True,exist_ok=True)
                    self.filesystem.transaction(self.root,previous)
                    for folder in reversed(created):
                        try:safe_path(self.root,folder).rmdir()
                        except OSError:pass
                    self.cleanup_new_dirs(baseline,plan.changes)
                except Exception as recovery:raise RuntimeError(f"Error restaurando: {error}; recuperación incompleta: {recovery}") from error
                raise
            self.project.invalidate()
            for folder in skipped:report(f"Directorio conservado porque no está vacío: {folder}")
            report(f"Restauración registrada: {version['id']}");return {"version":version,"summary":plan.summary(),"skipped_dirs":skipped}
    def restore_file(self,identifier,name,cancel=None,report=lambda message:None):return self.restore(identifier,name,cancel,report)
    def restore_folder(self,identifier,name,cancel=None,report=lambda message:None):return self.restore(identifier,name,cancel,report)
    def restore_version(self,identifier,cancel=None,report=lambda message:None):return self.restore(identifier,None,cancel,report)
    def storage(self):
        with self.lock:
            self.bind();statistics=self.content.statistics()
            workspaces=sum(1 for path in self.workspace.directory.glob("v*.json") if path.is_file())
            return {"directory":str(self.directory),"versions":len(self.store.versions),"workspaces":workspaces,**statistics}
