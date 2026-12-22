import os,json,threading
from pathlib import Path
from .common import DATA_DIRECTORY,hash_bytes,read_json,write_json,normalize_chat_url
class Configuration:
    COLORS=("#70cfa0","#86b1ee","#e1ad72","#be93eb","#e1757e","#6fcbd1","#d5cc78","#ef91b7","#97b5d1","#b6d886")
    DEFAULTS={"root":"","base":".","language":"C++","chat_url":"","project_name":"","project_color":"#70cfa0","active_project":"","projects":[],"build_dir":"build","build_command":"","build_mode":"build","run_command":"","cpp_build_configuration":"Release","cpp_cmake_generator":"","python_entry":"main.py","python_exe":"","python_arguments":[],"exclude":[".git",".venv","venv","__pycache__","build",".vs","node_modules"],"auto_receive":False}
    PROJECT_KEYS=("root","base","language","chat_url","project_name","project_color","build_dir","build_command","build_mode","run_command","cpp_build_configuration","cpp_cmake_generator","python_entry","python_exe","python_arguments","exclude","auto_receive")
    def __init__(self,path=None):
        self.path=Path(path or DATA_DIRECTORY/"settings.json");self.data=json.loads(json.dumps(self.DEFAULTS));self.data.update(read_json(self.path,{}) or {});self.lock=threading.RLock();self.migrate()
    def project_id(self,root):return hash_bytes(os.path.normcase(str(Path(root).resolve())).encode("utf-8"))[:20]
    def migrate(self):
        with self.lock:
            if not isinstance(self.data.get("projects"),list):self.data["projects"]=[]
            root=self.data.get("root","")
            if self.data["projects"]:
                changed=False
                for record in self.data["projects"]:
                    for key in ("build_mode","run_command"):
                        if key not in record:record[key]=self.DEFAULTS[key];changed=True
                    if record["id"]==self.data.get("active_project"):
                        for key in ("build_mode","run_command"):
                            if self.data.get(key)!=record[key]:self.data[key]=record[key];changed=True
                if changed:self.save()
                return
            if not root:return
            identifier=self.project_id(root);record={key:self.data.get(key,self.DEFAULTS[key]) for key in self.PROJECT_KEYS};record.update(id=identifier,project_name=record.get("project_name") or Path(root).name,project_color=record.get("project_color") or self.COLORS[0]);self.data["projects"]=[record];self.data["active_project"]=identifier;self.save()
    def save(self):write_json(self.path,self.data)
    def get(self,key,default=None):
        with self.lock:return self.data.get(key,default)
    def set(self,key,value):self.update(**{key:value})
    def update(self,**values):
        if "chat_url" in values:values["chat_url"]=normalize_chat_url(values["chat_url"])
        if "build_mode" in values and values["build_mode"] not in ("build","build_run"):raise ValueError("Modo BUILD inválido")
        with self.lock:
            self.data.update(values);identifier=self.data.get("active_project")
            for record in self.data["projects"]:
                if record["id"]==identifier:
                    for key,value in values.items():
                        if key in self.PROJECT_KEYS:record[key]=value
                    break
            self.save()
    def snapshot(self):
        with self.lock:return json.loads(json.dumps(self.data))
    def list_projects(self):
        with self.lock:return json.loads(json.dumps(self.data["projects"]))
    def get_project(self,identifier):
        with self.lock:
            for record in self.data["projects"]:
                if record["id"]==identifier:return json.loads(json.dumps(record))
        raise KeyError(f"Proyecto desconocido: {identifier}")
    def find_project(self,root):
        identifier=self.project_id(root)
        with self.lock:
            record=next((record for record in self.data["projects"] if record["id"]==identifier),None)
            return json.loads(json.dumps(record)) if record else None
    def find_project_by_chat_url(self,url):
        if not url:return None
        try:target=normalize_chat_url(url)
        except (ValueError,TypeError):return None
        target_id=target.rsplit("/c/",1)[-1]
        with self.lock:
            matches=[]
            for record in self.data["projects"]:
                try:
                    candidate=normalize_chat_url(record.get("chat_url",""))
                    if candidate and candidate.rsplit("/c/",1)[-1]==target_id:matches.append(record["id"])
                except (ValueError,TypeError):continue
            return matches[0] if len(matches)==1 else None
    def available_color(self):
        used={record.get("project_color") for record in self.data["projects"]};return next((color for color in self.COLORS if color not in used),self.COLORS[len(used)%len(self.COLORS)])
    def activate_project(self,identifier):
        with self.lock:
            record=next((record for record in self.data["projects"] if record["id"]==identifier),None)
            if record is None:raise KeyError(f"Proyecto desconocido: {identifier}")
            changed=self.data.get("active_project")!=identifier
            for key in self.PROJECT_KEYS:
                value=json.loads(json.dumps(record.get(key,self.DEFAULTS[key])))
                if self.data.get(key)!=value:changed=True
                self.data[key]=value
            self.data["active_project"]=identifier
            if changed:self.save()
            return self.snapshot()
    def register_project(self,root,base=".",language="C++",name=None,color=None):
        root=str(Path(root).resolve());identifier=self.project_id(root)
        with self.lock:
            record=next((record for record in self.data["projects"] if record["id"]==identifier),None)
            if record is None:
                record={key:json.loads(json.dumps(self.DEFAULTS[key])) for key in self.PROJECT_KEYS};record.update(id=identifier,root=root,base=base,language=language,project_name=name or Path(root).name,project_color=color or self.available_color())
                if language=="Python":record["build_dir"]="."
                self.data["projects"].append(record);self.save()
            else:
                values={"root":root,"base":base,"language":language}
                if name:values["project_name"]=name
                if color:values["project_color"]=color
                if any(record.get(key)!=value for key,value in values.items()):record.update(values);self.save()
            return self.activate_project(identifier)
    def remove_project(self,identifier):
        with self.lock:
            self.get_project(identifier);previous=self.snapshot()
            try:
                self.data["projects"]=[record for record in self.data["projects"] if record["id"]!=identifier]
                if identifier==self.data.get("active_project"):
                    for key in self.PROJECT_KEYS:self.data[key]=json.loads(json.dumps(self.DEFAULTS[key]))
                    self.data["active_project"]=""
                self.save();return self.snapshot()
            except Exception:
                self.data=previous;raise
