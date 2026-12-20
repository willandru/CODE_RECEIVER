from infrastructure import normalize_path
from versioning_modules.comparison import VersionComparison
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
