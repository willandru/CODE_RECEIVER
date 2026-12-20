import stat,json
from infrastructure import Cancellation,hash_bytes,safe_path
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
