
import re
from pathlib import Path
from infrastructure import hash_bytes,atomic_write,read_json,write_json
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
    FORMAT=2
    def __init__(self,directory):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.versions={};self.manifests={};self.load()
    def path(self,identifier):
        if not re.fullmatch(r"v\d{6,}",str(identifier)):raise ValueError(f"Identificador inválido: {identifier}")
        return self.directory/f"{identifier}.json"
    def load(self):
        result={}
        for path in sorted(self.directory.glob("v*.json")):
            manifest=read_json(path,{})
            identifier=manifest.get("id")
            if not identifier or self.path(identifier)!=path:raise IOError(f"Manifiesto histórico inválido: {path.name}")
            if not isinstance(manifest.get("entries"),dict) and (manifest.get("format")!=self.FORMAT or not isinstance(manifest.get("entries_delta"),dict) or not isinstance(manifest.get("deleted_entries"),list)):raise IOError(f"Manifiesto histórico inválido: {path.name}")
            result[identifier]={key:value for key,value in manifest.items() if key not in {"entries","entries_delta","deleted_entries"}}
        self.versions=result;self.manifests.clear()
    def ordered(self):return sorted(self.versions.values(),key=lambda version:version["sequence"])
    def latest(self):
        versions=self.ordered()
        return self.get(versions[-1]["id"]) if versions else None
    def next_sequence(self):
        versions=self.ordered()
        return versions[-1]["sequence"]+1 if versions else 1
    def _remember(self,identifier,manifest):
        if identifier not in self.manifests and len(self.manifests)>=3:self.manifests.pop(next(iter(self.manifests)))
        self.manifests[identifier]=manifest
    def _reconstruct(self,identifier,visiting):
        if identifier in visiting:raise IOError(f"Ciclo detectado en el historial: {identifier}")
        cached=self.manifests.get(identifier)
        if cached is not None:return cached
        if identifier not in self.versions:raise KeyError(f"Versión desconocida: {identifier}")
        stored=read_json(self.path(identifier),{})
        if stored.get("id")!=identifier:raise IOError(f"Manifiesto histórico inválido: {identifier}")
        visiting.add(identifier)
        try:
            if isinstance(stored.get("entries"),dict):
                entries=dict(stored["entries"])
            elif stored.get("format")==self.FORMAT:
                parent_id=stored.get("parent")
                if parent_id:
                    parent=self._reconstruct(parent_id,visiting);entries=dict(parent["entries"])
                else:entries={}
                delta=stored.get("entries_delta");deleted=stored.get("deleted_entries")
                if not isinstance(delta,dict) or not isinstance(deleted,list):raise IOError(f"Diferencias históricas inválidas: {identifier}")
                for name in deleted:
                    if not isinstance(name,str):raise IOError(f"Ruta eliminada inválida: {identifier}")
                    entries.pop(name,None)
                entries.update(delta)
            else:raise IOError(f"Formato histórico desconocido: {identifier}")
            manifest={key:value for key,value in stored.items() if key not in {"entries_delta","deleted_entries"}}
            manifest["entries"]=entries;self._remember(identifier,manifest);return manifest
        finally:visiting.remove(identifier)
    def get(self,identifier):
        if identifier is None:
            versions=self.ordered()
            if not versions:return None
            identifier=versions[-1]["id"]
        return self._reconstruct(identifier,set())
    def save(self,manifest):
        identifier=manifest["id"];self.path(identifier);entries=manifest.get("entries")
        if not isinstance(entries,dict):raise ValueError("La versión necesita un inventario completo")
        parent_id=manifest.get("parent")
        if parent_id:
            if parent_id==identifier:raise ValueError("Una versión no puede ser su propia versión padre")
            parent=self.get(parent_id)
            if parent is None:raise ValueError(f"Versión padre no disponible: {parent_id}")
            previous=parent["entries"]
        else:previous={}
        delta={name:entry for name,entry in entries.items() if name not in previous or previous[name]!=entry}
        deleted=[name for name in previous if name not in entries]
        stored={key:value for key,value in manifest.items() if key!="entries"};stored["format"]=self.FORMAT;stored["entries_delta"]=delta;stored["deleted_entries"]=deleted;stored.pop("entries",None)
        write_json(self.path(identifier),stored);self.versions[identifier]={key:value for key,value in stored.items() if key not in {"entries_delta","deleted_entries"}};self._remember(identifier,dict(manifest));return manifest
