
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
    VERSION_PATTERN=re.compile(r"^v(\d{6,})\.json$")
    def __init__(self,directory):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.versions={};self.manifests={};self.invalid_manifests={};self.load()
    def path(self,identifier):
        if not isinstance(identifier,str) or not re.fullmatch(r"v\d{6,}",identifier):raise ValueError(f"Identificador inválido: {identifier}")
        return self.directory/f"{identifier}.json"
    def sequence_from_path(self,path):
        match=self.VERSION_PATTERN.fullmatch(path.name)
        return int(match.group(1)) if match else 0
    def validate(self,path,manifest):
        if not isinstance(manifest,dict):raise ValueError("El contenido JSON no es un objeto")
        identifier=manifest.get("id")
        if not isinstance(identifier,str) or not re.fullmatch(r"v\d{6,}",identifier):raise ValueError("Identificador ausente o inválido")
        if path.name!=identifier+".json":raise ValueError("El identificador no coincide con el nombre del archivo")
        if not isinstance(manifest.get("entries"),dict):raise ValueError("El campo entries no existe o no es un diccionario")
        sequence=manifest.get("sequence")
        if not isinstance(sequence,int) or isinstance(sequence,bool) or sequence<1:
            sequence=self.sequence_from_path(path)
            if sequence<1:raise ValueError("Número de secuencia inválido")
            manifest=dict(manifest);manifest["sequence"]=sequence
        return manifest
    def load(self):
        result={};invalid={}
        for path in sorted(self.directory.glob("v*.json")):
            if not self.VERSION_PATTERN.fullmatch(path.name):continue
            try:
                manifest=read_json(path,None)
                manifest=self.validate(path,manifest)
                identifier=manifest["id"]
                result[identifier]={key:value for key,value in manifest.items() if key!="entries"}
            except (ValueError,TypeError,UnicodeError,AttributeError) as error:
                invalid[path.name]=str(error)
                continue
        self.versions=result;self.invalid_manifests=invalid;self.manifests.clear()
        return {"loaded":len(result),"invalid":dict(invalid)}
    def ordered(self):return sorted(self.versions.values(),key=lambda version:(version["sequence"],version["id"]))
    def latest(self):
        versions=self.ordered()
        return self.get(versions[-1]["id"]) if versions else None
    def next_sequence(self):
        highest=max((version["sequence"] for version in self.versions.values()),default=0)
        for path in self.directory.glob("v*.json"):
            highest=max(highest,self.sequence_from_path(path))
        return highest+1
    def get(self,identifier):
        if identifier is None:
            versions=self.ordered()
            if not versions:return None
            identifier=versions[-1]["id"]
        if identifier not in self.versions:raise KeyError(f"Versión desconocida o manifiesto inválido: {identifier}")
        manifest=self.manifests.get(identifier)
        if manifest is None:
            path=self.path(identifier)
            try:
                manifest=read_json(path,None)
                manifest=self.validate(path,manifest)
            except (ValueError,TypeError,UnicodeError,AttributeError) as error:
                self.versions.pop(identifier,None);self.invalid_manifests[path.name]=str(error)
                raise IOError(f"Manifiesto histórico inválido: {path.name} · {error}") from error
            if len(self.manifests)>=3:self.manifests.pop(next(iter(self.manifests)))
            self.manifests[identifier]=manifest
        return manifest
    def save(self,manifest):
        if not isinstance(manifest,dict):raise TypeError("Manifiesto inválido")
        identifier=manifest.get("id")
        path=self.path(identifier)
        manifest=self.validate(path,manifest)
        if path.exists() and identifier not in self.versions:
            raise IOError(f"Se protege un manifiesto existente no reconocido: {path.name}. No se sobrescribirá.")
        write_json(path,manifest)
        self.versions[identifier]={key:value for key,value in manifest.items() if key!="entries"}
        self.invalid_manifests.pop(path.name,None)
        if identifier not in self.manifests and len(self.manifests)>=3:self.manifests.pop(next(iter(self.manifests)))
        self.manifests[identifier]=manifest
        return manifest
