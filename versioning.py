import os,re,json,stat,fnmatch,difflib,threading
from pathlib import Path
from datetime import datetime,timezone
from infrastructure import DATA_DIRECTORY,Cancellation,hash_bytes,atomic_write,read_json,write_json,normalize_path,safe_path
class VersionPolicy:
    def __init__(self,configuration):self.configuration=configuration
    def patterns(self):return tuple(str(pattern).replace("\\","/").strip("/").casefold() for pattern in self.configuration.get("exclude",[]) if str(pattern).strip())
    def excluded(self,name,patterns=None):
        name=normalize_path(name).casefold();parts=name.split("/");ancestors=["/".join(parts[:index]) for index in range(1,len(parts)+1)]
        for pattern in self.patterns() if patterns is None else patterns:
            if "/" in pattern:
                if any(fnmatch.fnmatchcase(path,pattern) for path in ancestors):return True
            elif any(fnmatch.fnmatchcase(part,pattern) for part in parts):return True
        return False
    def track(self,name,entry,patterns=None):return entry.get("kind") in {"file","dir"} and not self.excluded(name,patterns)
class ContentStore:
    def __init__(self,directory):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True)
    def path(self,checksum):
        if not isinstance(checksum,str) or not re.fullmatch(r"[a-f0-9]{64}",checksum):raise ValueError("Hash de contenido inválido")
        return self.directory/checksum[:2]/checksum[2:]
    def put(self,data):
        checksum=hash_bytes(data);path=self.path(checksum)
        if path.exists():
            if hash_bytes(path.read_bytes())!=checksum:raise IOError(f"Contenido histórico corrupto: {checksum}")
        else:
            atomic_write(path,data)
            if hash_bytes(path.read_bytes())!=checksum:raise IOError(f"Error almacenando contenido: {checksum}")
        return checksum
    def get(self,checksum):
        path=self.path(checksum)
        if not path.is_file():raise FileNotFoundError(f"Contenido histórico no encontrado: {checksum}")
        data=path.read_bytes()
        if hash_bytes(data)!=checksum:raise IOError(f"Contenido histórico corrupto: {checksum}")
        return data
    def exists(self,checksum):return self.path(checksum).is_file()
    def statistics(self):
        files=0;size=0
        for path in self.directory.rglob("*"):
            if path.is_file():files+=1;size+=path.stat().st_size
        return {"blobs":files,"bytes":size}
class VersionStore:
    def __init__(self,directory):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.versions={};self.manifests={};self.load()
    def path(self,identifier):
        if not re.fullmatch(r"v\d{6,}",str(identifier)):raise ValueError(f"Identificador inválido: {identifier}")
        return self.directory/f"{identifier}.json"
    def load(self):
        result={}
        for path in sorted(self.directory.glob("v*.json")):
            manifest=read_json(path,{});identifier=manifest.get("id")
            if not identifier or self.path(identifier)!=path or not isinstance(manifest.get("entries"),dict):raise IOError(f"Manifiesto histórico inválido: {path.name}")
            result[identifier]={key:value for key,value in manifest.items() if key!="entries"}
        self.versions=result;self.manifests.clear()
    def ordered(self):return sorted(self.versions.values(),key=lambda version:version["sequence"])
    def latest(self):
        versions=self.ordered()
        return self.get(versions[-1]["id"]) if versions else None
    def next_sequence(self):
        versions=self.ordered();return versions[-1]["sequence"]+1 if versions else 1
    def get(self,identifier):
        if identifier is None:
            versions=self.ordered()
            if not versions:return None
            identifier=versions[-1]["id"]
        if identifier not in self.versions:raise KeyError(f"Versión desconocida: {identifier}")
        manifest=self.manifests.get(identifier)
        if manifest is None:
            manifest=read_json(self.path(identifier),{})
            if manifest.get("id")!=identifier or not isinstance(manifest.get("entries"),dict):raise IOError(f"Manifiesto histórico inválido: {identifier}")
            if len(self.manifests)>=3:self.manifests.pop(next(iter(self.manifests)))
            self.manifests[identifier]=manifest
        return manifest
    def save(self,manifest):
        identifier=manifest["id"];write_json(self.path(identifier),manifest);self.versions[identifier]={key:value for key,value in manifest.items() if key!="entries"}
        if identifier not in self.manifests and len(self.manifests)>=3:self.manifests.pop(next(iter(self.manifests)))
        self.manifests[identifier]=manifest;return manifest
class SnapshotBuilder:
    def __init__(self,filesystem,policy,content):
        self.filesystem=filesystem;self.policy=policy;self.content=content
    def scan(self,root,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();cancel.check();report("Indexando estructura del proyecto");inventory=self.filesystem.inventory(root,cancel);entries={};total=len(inventory);patterns=self.policy.patterns();report(f"Elementos localizados: {total}");verified={}
        for index,(name,metadata) in enumerate(inventory.items(),1):
            cancel.check();entry=dict(metadata);entry["tracked"]=self.policy.track(name,entry,patterns)
            if entry["kind"]=="file" and entry["tracked"]:
                path=safe_path(root,name);before=path.stat();data=path.read_bytes();after=path.stat()
                if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns or len(data)!=after.st_size:raise RuntimeError(f"El archivo cambió durante el versionado: {name}")
                checksum=hash_bytes(data)
                if checksum not in verified:verified[checksum]=self.content.put(data)
                entry["hash"]=verified[checksum];entry["size"]=len(data);entry["mtime"]=after.st_mtime_ns;entry["mode"]=stat.S_IMODE(after.st_mode)
            entries[name]=entry
            if index%100==0:report(f"Versionado: {index}/{total} elementos")
        return entries
    @staticmethod
    def signature(entries):
        identity=[]
        for path,entry in sorted(entries.items()):
            identity.append((path,entry.get("kind"),entry.get("tracked",False),entry.get("hash") if entry.get("tracked") else None))
        return hash_bytes(json.dumps(identity,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
class VersionComparison:
    @staticmethod
    def equivalent(first,second):
        if first is None or second is None:return first is second
        if first.get("kind")!=second.get("kind"):return False
        if first.get("tracked")!=second.get("tracked"):return False
        if first.get("kind")!="file":return True
        if first.get("tracked"):return first.get("hash")==second.get("hash")
        return True
    @classmethod
    def compare(cls,before,after,renames=True):
        changes={}
        for name in sorted(set(before)|set(after),key=str.casefold):
            previous=before.get(name);current=after.get(name)
            if previous is None:status="A"
            elif current is None:status="D"
            elif not cls.equivalent(previous,current):status="M"
            else:continue
            changes[name]={"status":status,"before":previous,"after":current}
        if renames:
            deleted={};added={}
            for name,change in changes.items():
                entry=change["before"] if change["status"]=="D" else change["after"] if change["status"]=="A" else None
                if entry and entry.get("kind")=="file" and entry.get("hash"):
                    target=deleted if change["status"]=="D" else added;target.setdefault(entry["hash"],[]).append(name)
            for checksum in deleted.keys()&added.keys():
                if len(deleted[checksum])==1 and len(added[checksum])==1:
                    old=deleted[checksum][0];new=added[checksum][0];changes[old]["renamed_to"]=new;changes[new]["renamed_from"]=old;changes[new]["status"]="R"
        return changes
    @staticmethod
    def text(data):
        if b"\x00" in data:raise ValueError("El archivo contiene datos binarios")
        try:return data.decode("utf-8-sig")
        except UnicodeDecodeError:raise ValueError("El archivo no está codificado en UTF-8")
    @classmethod
    def diff(cls,first,second,first_label,second_label):
        if first==second:return ""
        try:
            before=cls.text(first).splitlines(keepends=True);after=cls.text(second).splitlines(keepends=True)
        except ValueError:return f"Contenido binario o codificación no compatible\nAnterior: {len(first)} bytes\nPosterior: {len(second)} bytes\nLos contenidos son diferentes."
        result=list(difflib.unified_diff(before,after,fromfile=first_label,tofile=second_label,n=3))
        return "".join(line if line.endswith("\n") else line+"\n" for line in result)
class RestorationPlan:
    def __init__(self,version,current,policy,content,scope=None):
        self.version=version;self.current=current;self.policy=policy;self.content=content;self.scope=normalize_path(scope) if scope else None;self.changes={};self.create_dirs=[];self.remove_dirs=[];self.conflicts=[];self.protected=[];self.actions=[];self.build()
    def contains(self,name):return self.scope is None or name==self.scope or name.startswith(self.scope+"/")
    def build(self):
        target=self.version["entries"];current=self.current;patterns=self.policy.patterns();candidates=sorted(set(target)|set(current),key=str.casefold)
        for name in candidates:
            if not self.contains(name):continue
            before=current.get(name);after=target.get(name)
            if self.policy.excluded(name,patterns) or (before and not before.get("tracked")) or (after and not after.get("tracked")):
                if not VersionComparison.equivalent(before,after):self.protected.append(name)
                continue
            if before and after and before["kind"]!=after["kind"]:
                self.conflicts.append(f"Conflicto archivo/directorio: {name}");continue
            if after and after["kind"]=="file":
                if not before or before.get("hash")!=after.get("hash"):
                    self.changes[name]=self.content.get(after["hash"]);self.actions.append({"name":name,"action":"restore" if before else "create"})
            elif before and before["kind"]=="file" and after is None:
                self.changes[name]=None;self.actions.append({"name":name,"action":"delete"})
            elif after and after["kind"]=="dir" and before is None:
                self.create_dirs.append(name);self.actions.append({"name":name,"action":"mkdir"})
            elif before and before["kind"]=="dir" and after is None:
                self.remove_dirs.append(name);self.actions.append({"name":name,"action":"rmdir"})
        self.create_dirs.sort(key=lambda name:(name.count("/"),name.casefold()));self.remove_dirs.sort(key=lambda name:(-name.count("/"),name.casefold()))
        for name in self.changes:
            if self.changes[name] is None:continue
            parts=name.split("/")
            for index in range(1,len(parts)):
                parent="/".join(parts[:index]);entry=current.get(parent)
                if entry and entry["kind"]!="dir":self.conflicts.append(f"Ruta bloqueada: {parent}")
        self.conflicts=list(dict.fromkeys(self.conflicts))
    def valid(self):return not self.conflicts
    def summary(self):
        return {"version":self.version["id"],"scope":self.scope,"actions":list(self.actions),"conflicts":list(self.conflicts),"protected":list(self.protected),"restore":sum(item["action"]=="restore" for item in self.actions),"create":sum(item["action"]=="create" for item in self.actions),"delete":sum(item["action"]=="delete" for item in self.actions),"create_dirs":len(self.create_dirs),"remove_dirs":len(self.remove_dirs)}
class VersionManager:
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.project=infrastructure.project;self.filesystem=infrastructure.filesystem;self.configuration=infrastructure.configuration;self.policy=VersionPolicy(self.configuration);self.lock=threading.RLock();self.root=None;self.directory=None;self.store=None;self.content=None;self.builder=None
    def bind(self):
        root,_=self.project.require();root=root.resolve()
        if self.root==root and self.store is not None:return
        if DATA_DIRECTORY.resolve().is_relative_to(root):raise ValueError("El proyecto no puede contener el almacenamiento interno de CodeReceiver")
        identifier=hash_bytes(os.path.normcase(str(root)).encode("utf-8"));directory=DATA_DIRECTORY/"versions"/identifier;directory.mkdir(parents=True,exist_ok=True);metadata=directory/"project.json";project_metadata={"root":str(root),"identifier":identifier}
        if read_json(metadata,None)!=project_metadata:write_json(metadata,project_metadata)
        store=VersionStore(directory/"history");content=ContentStore(directory/"content");builder=SnapshotBuilder(self.filesystem,self.policy,content)
        self.root=root;self.directory=directory;self.store=store;self.content=content;self.builder=builder
    def metadata(self,version):
        if version is None:return None
        return {key:value for key,value in version.items() if key!="entries"}
    def current(self):
        with self.lock:
            self.bind();versions=self.store.ordered();return dict(versions[-1]) if versions else None
    def history(self):
        with self.lock:
            self.bind();return [dict(version) for version in self.store.ordered()]
    def manifest(self,identifier=None):
        with self.lock:
            self.bind();version=self.store.get(identifier)
            return json.loads(json.dumps(version)) if version is not None else None
    def scan(self,cancel=None,report=lambda message:None):
        with self.lock:
            self.bind();return self.builder.scan(self.root,cancel,report)
    def snapshot(self,description="Captura del proyecto",trigger="manual",cancel=None,report=lambda message:None,force=False):
        cancel=cancel or Cancellation()
        with self.lock:
            self.bind();cancel.check();entries=self.builder.scan(self.root,cancel,report);signature=self.builder.signature(entries);previous=self.store.latest()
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
            cancel.check();self.store.save(version);report(f"Versión registrada: {identifier}");return self.metadata(version)
    def initialize(self,cancel=None,report=lambda message:None):
        if cancel:cancel.check()
        with self.lock:
            self.bind();return self.current()
    def refresh(self,cancel=None,report=lambda message:None):
        if cancel:cancel.check()
        with self.lock:
            self.bind();self.store.load();report("Historial consultado sin crear versiones");return self.current()
    def tree(self,identifier=None,include_deleted=True):
        with self.lock:
            self.bind();version=self.store.get(identifier)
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
            self.bind();result=[];previous=None
            for metadata in self.store.ordered():
                version=self.store.get(metadata["id"]);entry=version["entries"].get(name)
                if not VersionComparison.equivalent(previous,entry):
                    status="A" if previous is None else "D" if entry is None else "M";result.append({**metadata,"status":status,"file":entry})
                previous=entry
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
            return {"directory":str(self.directory),"versions":len(self.store.versions),**statistics}