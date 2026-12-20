
import re
from pathlib import Path
from infrastructure import read_json,write_json
class WorkspaceStore:
    FORMAT=1
    def __init__(self,directory):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.active_path=self.directory/"active.json"
    def key(self,identifier):
        if identifier is None:return "root"
        if not re.fullmatch(r"v\d{6,}",str(identifier)):raise ValueError(f"Identificador de workspace inválido: {identifier}")
        return identifier
    def path(self,identifier):return self.directory/f"{self.key(identifier)}.json"
    def active(self):
        data=read_json(self.active_path,None)
        if data is None:return False,None
        if data.get("format")!=self.FORMAT:raise IOError("Estado de workspace inválido")
        return True,data.get("head")
    def set_active(self,identifier):
        write_json(self.active_path,{"format":self.FORMAT,"head":identifier})
    def save(self,identifier,base_entries,entries):
        key=self.key(identifier)
        delta={name:entry for name,entry in entries.items() if name not in base_entries or entry!=base_entries[name]}
        deleted=[name for name in base_entries if name not in entries]
        write_json(self.path(identifier),{"format":self.FORMAT,"base":key,"entries_delta":delta,"deleted_entries":deleted})
        return {"changes":len(delta),"deleted":len(deleted)}
    def load(self,identifier,base_entries):
        path=self.path(identifier)
        if not path.is_file():return dict(base_entries)
        data=read_json(path,{})
        key=self.key(identifier)
        if data.get("format")!=self.FORMAT or data.get("base")!=key:raise IOError(f"Workspace inválido: {key}")
        delta=data.get("entries_delta")
        deleted=data.get("deleted_entries")
        if not isinstance(delta,dict) or not isinstance(deleted,list):raise IOError(f"Diferencias de workspace inválidas: {key}")
        entries=dict(base_entries)
        for name in deleted:
            if not isinstance(name,str):raise IOError(f"Ruta inválida en workspace: {key}")
            entries.pop(name,None)
        entries.update(delta)
        return entries
    def exists(self,identifier):return self.path(identifier).is_file()
