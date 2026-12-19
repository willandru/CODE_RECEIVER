import os,re,time,json,hashlib,tempfile,threading,struct,stat
from pathlib import Path
from dataclasses import dataclass
from contextlib import contextmanager
from urllib.parse import urlsplit
DATA_DIRECTORY=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"CodeReceiver"
def hash_bytes(data):return hashlib.sha256(data).hexdigest()
def normalize_text(text):return text.replace("\r\n","\n").replace("\r","\n")
def atomic_write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);fd,temp=tempfile.mkstemp(prefix=".cr_",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as file:file.write(data);file.flush();os.fsync(file.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)
def read_json(path,default=None):
    try:return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:return default
def write_json(path,data):atomic_write(path,json.dumps(data,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
def normalize_path(path):
    path=str(path).strip().replace("\\","/")
    if not path or path.startswith("/"):raise ValueError(f"Ruta inválida: {path}")
    for part in path.split("/"):
        if part in ("",".","..") or re.search(r'[<>:"|?*\x00-\x1f]',part) or part.endswith((" ",".")) or re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?",part,re.I):raise ValueError(f"Ruta inválida: {path}")
    return path
def normalize_chat_url(value):
    value=str(value or "").strip()
    if not value:return ""
    if "://" not in value:value="https://"+value
    url=urlsplit(value);host=(url.hostname or "").casefold()
    if url.scheme.lower()!="https" or host not in ("chatgpt.com","chat.openai.com") or url.username or url.password or url.port not in (None,443):raise ValueError("La URL debe corresponder a una conversación de ChatGPT")
    path=url.path.rstrip("/")
    if not re.search(r"/c/[a-zA-Z0-9_-]+$",path):raise ValueError("La URL no identifica una conversación específica de ChatGPT")
    return "https://chatgpt.com"+path
def is_link(path):return path.is_symlink() or getattr(path,"is_junction",lambda:False)()
def safe_path(root,name):
    root=Path(root).resolve(strict=True);path=root
    for part in normalize_path(name).split("/"):
        path=path/part
        if is_link(path):raise ValueError(f"Enlace no permitido: {path}")
        if not path.resolve().is_relative_to(root):raise ValueError(f"Ruta fuera del proyecto: {name}")
    return path
class Configuration:
    COLORS=("#70cfa0","#86b1ee","#e1ad72","#be93eb","#e1757e","#6fcbd1","#d5cc78","#ef91b7","#97b5d1","#b6d886")
    DEFAULTS={"root":"","base":".","language":"C++","chat_url":"","project_name":"","project_color":"#70cfa0","active_project":"","projects":[],"build_dir":"build","cpp_build_configuration":"Release","cpp_cmake_generator":"","python_entry":"main.py","python_exe":"","python_arguments":[],"exclude":[".git",".venv","venv","__pycache__","build",".vs","node_modules"],"auto_receive":False}
    PROJECT_KEYS=("root","base","language","chat_url","project_name","project_color","build_dir","cpp_build_configuration","cpp_cmake_generator","python_entry","python_exe","python_arguments","exclude","auto_receive")
    def __init__(self,path=None):
        self.path=Path(path or DATA_DIRECTORY/"settings.json");self.data=json.loads(json.dumps(self.DEFAULTS));self.data.update(read_json(self.path,{}) or {});self.lock=threading.RLock();self.migrate()
    def project_id(self,root):return hash_bytes(os.path.normcase(str(Path(root).resolve())).encode("utf-8"))[:20]
    def migrate(self):
        with self.lock:
            if not isinstance(self.data.get("projects"),list):self.data["projects"]=[]
            root=self.data.get("root","")
            if not root or self.data["projects"]:return
            identifier=self.project_id(root);record={key:self.data.get(key,self.DEFAULTS[key]) for key in self.PROJECT_KEYS};record.update(id=identifier,project_name=record.get("project_name") or Path(root).name,project_color=record.get("project_color") or self.COLORS[0]);self.data["projects"]=[record];self.data["active_project"]=identifier;self.save()
    def save(self):write_json(self.path,self.data)
    def get(self,key,default=None):
        with self.lock:return self.data.get(key,default)
    def set(self,key,value):self.update(**{key:value})
    def update(self,**values):
        if "chat_url" in values:values["chat_url"]=normalize_chat_url(values["chat_url"])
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
                record={key:json.loads(json.dumps(self.DEFAULTS[key])) for key in self.PROJECT_KEYS};record.update(id=identifier,root=root,base=base,language=language,project_name=name or Path(root).name,project_color=color or self.available_color());self.data["projects"].append(record);self.save()
            else:
                values={"root":root,"base":base,"language":language}
                if name:values["project_name"]=name
                if color:values["project_color"]=color
                if any(record.get(key)!=value for key,value in values.items()):record.update(values);self.save()
            return self.activate_project(identifier)
    def remove_project(self,identifier):
        with self.lock:
            if identifier==self.data.get("active_project"):raise RuntimeError("Cambia de proyecto antes de retirar el proyecto activo")
            self.data["projects"]=[record for record in self.data["projects"] if record["id"]!=identifier];self.save()
class Cancellation:
    def __init__(self):self.event=threading.Event()
    def cancel(self):self.event.set()
    def reset(self):self.event.clear()
    def is_set(self):return self.event.is_set()
    def wait(self,seconds):return self.event.wait(seconds)
    def check(self):
        if self.is_set():raise InterruptedError("Operación cancelada")
class FileSystem:
    def inventory(self,root,cancel=None):
        root=Path(root).resolve(strict=True);items={}
        def visit(folder,prefix=""):
            if cancel:cancel.check()
            records=[]
            with os.scandir(folder) as iterator:
                for entry in iterator:
                    if cancel:cancel.check()
                    name=prefix+entry.name;metadata=entry.stat(follow_symlinks=False);attributes=getattr(metadata,"st_file_attributes",0);reparse=getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",1024)
                    if entry.is_symlink() or attributes&reparse and (getattr(metadata,"st_reparse_tag",0)==getattr(stat,"IO_REPARSE_TAG_MOUNT_POINT",0xA0000003) or is_link(Path(entry.path))):records.append((False,name,entry.path,{"kind":"link"}))
                    elif stat.S_ISDIR(metadata.st_mode):records.append((True,name,entry.path,{"kind":"dir"}))
                    elif stat.S_ISREG(metadata.st_mode):records.append((False,name,entry.path,{"kind":"file","size":metadata.st_size,"mtime":metadata.st_mtime_ns}))
            for directory,name,path,metadata in sorted(records,key=lambda record:(not record[0],record[1].casefold())):
                items[name]=metadata
                if directory:visit(path,name+"/")
        visit(root);return items
    def read_bytes(self,path):return Path(path).read_bytes()
    def read_text(self,path):return normalize_text(Path(path).read_bytes().decode("utf-8-sig"))
    def write_bytes(self,path,data):atomic_write(path,data)
    def write_text(self,path,text):atomic_write(path,text.encode("utf-8"))
    def hash(self,path):
        sha=hashlib.sha256()
        with open(path,"rb") as file:
            while True:
                block=file.read(1048576)
                if not block:break
                sha.update(block)
        return sha.hexdigest()
    def exists(self,root,name):return safe_path(root,name).exists()
    def resolve(self,root,name):return safe_path(root,name)
    def transaction(self,root,changes):
        previous={};applied=[];created_dirs=[];seen=set()
        for name,data in changes.items():
            path=safe_path(root,name);identity=str(path).casefold()
            if identity in seen:raise ValueError(f"Ruta duplicada: {name}")
            if path.exists() and not path.is_file():raise ValueError(f"No es un archivo: {name}")
            if data is not None and not isinstance(data,bytes):raise TypeError(f"Contenido inválido: {name}")
            seen.add(identity);previous[name]=path.read_bytes() if path.exists() else None
        try:
            for name,data in changes.items():
                path=safe_path(root,name)
                if (path.read_bytes() if path.exists() else None)!=previous[name]:raise RuntimeError(f"Modificación externa detectada: {name}")
                if data is None:
                    if path.exists():path.unlink()
                    applied.append(name)
                else:
                    missing=[];parent=path.parent
                    while not parent.exists():missing.append(parent);parent=parent.parent
                    created_dirs.extend(reversed(missing));applied.append(name);atomic_write(path,data)
                    if path.read_bytes()!=data:raise IOError(f"Error verificando escritura: {name}")
        except Exception as error:
            failures=[]
            for name in reversed(applied):
                try:
                    path=safe_path(root,name)
                    if previous[name] is not None:atomic_write(path,previous[name])
                    elif path.exists():path.unlink()
                except Exception as exc:failures.append(str(exc))
            for folder in reversed(created_dirs):
                try:folder.rmdir()
                except OSError:pass
            if failures:raise RuntimeError(f"{error}; recuperación incompleta: {failures}") from error
            raise
        return previous
class ProjectLanguageDetector:
    CPP_EXTENSIONS={".cpp",".cxx",".cc",".c",".hpp",".hxx",".hh",".h",".inl",".ipp",".tpp",".ixx",".cppm"}
    PYTHON_EXTENSIONS={".py",".pyw",".pyi"}
    EXCLUDED={".git",".vs",".venv","venv","build","dist","__pycache__","node_modules","third_party","external","deps"}
    @classmethod
    def quick_detect(cls,root,base):
        if (root/"CMakeLists.txt").is_file() or (base/"CMakeLists.txt").is_file():return "C++"
        if any((root/name).is_file() or (base/name).is_file() for name in ("pyproject.toml","main.py","setup.py","requirements.txt","Pipfile")):return "Python"
        if any((root/name).is_file() or (base/name).is_file() for name in ("main.cpp","main.cxx","main.c")):return "C++"
        return None
    @classmethod
    def detect(cls,root,base,entries):
        language=cls.quick_detect(root,base)
        if language:return language
        prefix=base.relative_to(root).as_posix();prefix="" if prefix=="." else prefix+"/";cpp=0;python=0
        for name,entry in entries.items():
            if entry.get("kind")!="file" or prefix and not name.startswith(prefix):continue
            if any(part.casefold() in cls.EXCLUDED for part in name.split("/")):continue
            suffix=Path(name).suffix.casefold()
            if suffix in cls.CPP_EXTENSIONS:cpp+=1
            elif suffix in cls.PYTHON_EXTENSIONS:python+=1
        return "Python" if python>cpp else "C++"
class Project:
    def __init__(self,configuration,filesystem):
        self.configuration=configuration;self.filesystem=filesystem;self.root=None;self.base=None;self.entries={};self.language=None;self.identifier=None;self.indexed=False;self.lock=threading.RLock()
    def load(self,root,base=".",cancel=None,report=lambda message:None,lazy=True):
        if cancel:cancel.check()
        root=Path(root).resolve(strict=True)
        if not root.is_dir():raise ValueError("El proyecto debe ser un directorio")
        directory=root if base in (".","") else safe_path(root,base)
        if not directory.is_dir():raise ValueError(f"Directorio de código inexistente: {directory}")
        relative=directory.relative_to(root).as_posix();record=self.configuration.find_project(root);entries={};indexed=False;language=ProjectLanguageDetector.quick_detect(root,directory)
        if not language and record and record.get("base",".")==relative and record.get("language") in ("C++","Python"):language=record["language"]
        if not language or not lazy:
            report("Detectando estructura del proyecto");entries=self.filesystem.inventory(root,cancel);indexed=True;language=ProjectLanguageDetector.detect(root,directory,entries)
        if cancel:cancel.check()
        with self.lock:
            configuration=self.configuration.register_project(root,relative,language);self.root=root;self.base=directory;self.entries=entries;self.language=language;self.identifier=configuration["active_project"];self.indexed=indexed
        report(f"Proyecto disponible: {root.name} · {language}");return entries
    def select(self,identifier):
        record=self.configuration.get_project(identifier);return self.load(record["root"],record.get("base","."))
    def restore(self):
        identifier=self.configuration.get("active_project")
        if identifier:return self.select(identifier)
        root=self.configuration.get("root");return self.load(root,self.configuration.get("base",".")) if root else {}
    def require(self):
        with self.lock:
            if self.root is None or self.base is None:raise RuntimeError("Selecciona un proyecto")
            return self.root,self.base
    def refresh(self,cancel=None):
        root,_=self.require();entries=self.filesystem.inventory(root,cancel)
        with self.lock:
            if self.root!=root:raise RuntimeError("El proyecto cambió durante la indexación")
            self.entries=entries;self.indexed=True
        return entries
    def invalidate(self):
        with self.lock:self.indexed=False
    def resolve(self,name):return safe_path(self.require()[1],name)
    def project_relative(self,name):return self.resolve(name).relative_to(self.require()[0]).as_posix()
    def tree(self):
        with self.lock:
            if self.indexed:return dict(self.entries)
        return dict(self.refresh())
    def exists(self,name):return self.resolve(name).is_file()
class PathSelection:
    BULLET=re.compile(r"^\s*(?:[-*•]\s+|\d+[.)]\s+|\[[ xX]\]\s+)")
    @classmethod
    def clean(cls,line):
        line=cls.BULLET.sub("",line.strip()).strip()
        if not line or line.startswith(("```","~~~","BEGIN_FILE:","END_FILE:","BEGIN ","END ","#")):return None
        quoted=len(line)>2 and line[0]==line[-1] and line[0] in ('"',"'","`")
        if quoted:line=line[1:-1].strip()
        return line,quoted
    @classmethod
    def resolve(cls,project,value):
        root,base=project.require();value=value.replace("\\","/");path=Path(value)
        if path.is_absolute():
            if not path.is_relative_to(base):raise ValueError("Ruta fuera de la base de código")
            name=normalize_path(path.relative_to(base).as_posix());project.resolve(name);return name
        while value.startswith("./"):value=value[2:]
        name=normalize_path(value)
        if project.resolve(name).is_file():return name
        if base!=root:
            code_base=base.relative_to(root).as_posix();prefix=code_base+"/"
            if name.casefold().startswith(prefix.casefold()):
                name=normalize_path(name[len(prefix):]);project.resolve(name)
        return name
    @classmethod
    def extract(cls,text,project,supports):
        if not text:return []
        result=[];seen=set()
        for line in normalize_text(str(text)).splitlines():
            cleaned=cls.clean(line)
            if not cleaned:continue
            value,quoted=cleaned
            try:
                name=cls.resolve(project,value)
                if not supports(name):continue
                if any(char.isspace() for char in name) and not quoted and not project.exists(name):continue
                identity=name.casefold()
                if identity in seen:continue
                seen.add(identity);result.append(name)
            except (ValueError,OSError):continue
        return result
@dataclass(frozen=True)
class FileBlock:
    name:str
    text:str
    def normalized(self):
        text=normalize_text(self.text);return text if not text or text.endswith("\n") else text+"\n"
    def checksum(self):return hash_bytes(self.normalized().encode("utf-8"))
class BlockProtocol:
    BEGIN=re.compile(r"^(BEGIN_FILE:[ \t]*|BEGIN[ \t]+)(.+?)[ \t]*$")
    END=re.compile(r"^(END_FILE:[ \t]*|END[ \t]+)(.+?)[ \t]*$")
    @classmethod
    def detect(cls,text):return any(cls.BEGIN.fullmatch(line) for line in normalize_text(str(text)).splitlines())
    @classmethod
    def encode(cls,blocks):
        result=[];seen=set()
        for block in blocks:
            name=normalize_path(block.name);identity=name.casefold()
            if identity in seen:raise ValueError(f"Archivo duplicado: {name}")
            seen.add(identity);result.append(f"BEGIN {name}\n{block.normalized()}END {name}")
        return "\n".join(result)
    @classmethod
    def decode(cls,text):
        result=[];name=None;body=[];seen=set();legacy=False
        for line in normalize_text(text).split("\n"):
            begin=cls.BEGIN.fullmatch(line);end=cls.END.fullmatch(line)
            if begin:
                if name is not None:raise ValueError(f"Bloque anterior incompleto: {name}")
                name=normalize_path(begin.group(2));legacy=begin.group(1).startswith("BEGIN_FILE");body=[]
                if name.casefold() in seen:raise ValueError(f"Archivo duplicado: {name}")
            elif end:
                closing=normalize_path(end.group(2));legacy_end=end.group(1).startswith("END_FILE")
                if name is None or closing!=name or legacy!=legacy_end:raise ValueError(f"Cierre incorrecto: {line}")
                content="\n".join(body)
                if body and not legacy:content+="\n"
                result.append(FileBlock(name,content));seen.add(name.casefold());name=None;body=[]
            elif name is not None:body.append(line)
        if name is not None:raise ValueError(f"Falta END {name}")
        if not result:raise ValueError("No se encontraron archivos completos BEGIN/END")
        return result
    @staticmethod
    def chunks(text,max_lines=100,max_chars=8000):
        if max_lines<2 or max_chars<=0:raise ValueError("Límites de bloque inválidos")
        if not text:return []
        lines=text.split("\n");result=[];current=""
        for index,line in enumerate(lines):
            unit=("\n" if index else "")+line
            if current and (current.count("\n")+unit.count("\n")+1>max_lines or len(current)+len(unit)>max_chars):result.append(current);current=""
            while len(unit)>max_chars:result.append(unit[:max_chars]);unit=unit[max_chars:]
            current+=unit
        if current:result.append(current)
        if "".join(result)!=text:raise RuntimeError("Error de integridad durante fragmentación")
        if any(part.count("\n")+1>max_lines or len(part)>max_chars for part in result):raise RuntimeError("Límite de bloque excedido")
        return result
    @classmethod
    def verify(cls,text,blocks):
        decoded=cls.decode(text);return [(b.name,b.checksum()) for b in decoded]==[(normalize_path(b.name),b.checksum()) for b in blocks]
class Clipboard:
    LOCK=threading.RLock()
    LOCAL=threading.local()
    RETRY_ERRORS={5,170,1418}
    def __init__(self):
        import win32clipboard,win32con,ctypes
        self.backend=win32clipboard;self.constants=win32con;self.user32=ctypes.windll.user32;self.lock=self.LOCK
    @staticmethod
    def error_code(error):
        code=getattr(error,"winerror",None)
        return code if code is not None else error.args[0] if error.args and isinstance(error.args[0],int) else None
    @contextmanager
    def opened(self):
        with self.lock:
            if getattr(self.LOCAL,"opened",False):raise RuntimeError("Sesión de portapapeles anidada")
            for attempt in range(30):
                try:self.backend.OpenClipboard();break
                except Exception as error:
                    if self.error_code(error) not in self.RETRY_ERRORS or attempt==29:raise
                    time.sleep(.02)
            self.LOCAL.opened=True
            try:yield self.backend
            finally:
                try:self.backend.CloseClipboard()
                finally:self.LOCAL.opened=False
    def sequence(self):return self.user32.GetClipboardSequenceNumber()
    def transact(self,operation):
        with self.lock:
            for attempt in range(6):
                try:
                    with self.opened() as clip:result=operation(clip)
                    return result
                except Exception as error:
                    if self.error_code(error) not in self.RETRY_ERRORS or attempt==5:raise
                    time.sleep(.025*(attempt+1))
    def read(self):
        def operation(clip):return clip.GetClipboardData(self.constants.CF_UNICODETEXT) if clip.IsClipboardFormatAvailable(self.constants.CF_UNICODETEXT) else ""
        return self.transact(operation)
    def write(self,text):
        text=str(text)
        def operation(clip):
            if clip.IsClipboardFormatAvailable(self.constants.CF_UNICODETEXT) and clip.GetClipboardData(self.constants.CF_UNICODETEXT)==text:return
            clip.EmptyClipboard();clip.SetClipboardText(text,self.constants.CF_UNICODETEXT)
        with self.lock:
            self.transact(operation)
            if self.read()!=text:raise RuntimeError("Error de integridad del portapapeles")
    def write_file(self,path):
        path=Path(path).resolve(strict=True);payload=struct.pack("<IiiII",20,0,0,0,1)+(str(path)+"\0\0").encode("utf-16le")
        def operation(clip):
            clip.EmptyClipboard();clip.SetClipboardData(self.constants.CF_HDROP,payload)
        self.transact(operation)
    def wait_change(self,sequence,timeout=1.5,cancel=None):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if cancel:cancel.check()
            if self.sequence()!=sequence:return True
            time.sleep(.015)
        return False
class SelectionScanner:
    def __init__(self,browser,clipboard):
        self.browser=browser;self.clipboard=clipboard;self.active=False;self.mode=None;self.sequence=clipboard.sequence();self.pressed=False;self.origin=None;self.dragged=False;self.last_text=None
    def start(self,mode):
        if mode not in ("transfer","receiver"):raise ValueError(f"Modo de selección inválido: {mode}")
        self.mode=mode;self.active=True;self.reset();return self.mode
    def stop(self):self.mode=None;self.active=False;self.reset()
    def reset(self):self.sequence=self.clipboard.sequence();self.reset_mouse();self.last_text=None
    def reset_mouse(self):self.pressed=False;self.origin=None;self.dragged=False
    def synchronize(self):self.sequence=self.clipboard.sequence();self.reset_mouse()
    def accept(self,text):
        if not text:return None
        text=normalize_text(text)
        if text==self.last_text:return None
        self.last_text=text;return text
    def poll(self,allow_clipboard=True):
        if not self.active:return None
        sequence=self.clipboard.sequence()
        if sequence!=self.sequence:
            if allow_clipboard:
                text=self.clipboard.read()
                if self.clipboard.sequence()!=sequence:return None
                self.sequence=sequence
                if text:self.reset_mouse();return {"type":"clipboard","mode":self.mode,"text":text}
            else:self.sequence=sequence
        if not self.browser.foreground():
            self.reset_mouse();return None
        pressed,position=self.browser.mouse_state()
        if pressed and not self.pressed:self.origin=position;self.dragged=False
        elif pressed and self.origin:
            distance=abs(position[0]-self.origin[0])+abs(position[1]-self.origin[1])
            if distance>=8:self.dragged=True
        elif not pressed and self.pressed:
            dragged=self.dragged;self.reset_mouse()
            if dragged:return {"type":"selection","mode":self.mode}
        self.pressed=pressed;return None
class Browser:
    COMPOSER_NAMES=("message chatgpt","ask anything","message input","chat input","mensaje a chatgpt","pregunta lo que quieras","pregúntame lo que quieras","escribe tu mensaje","escribe un mensaje","send a message","envía un mensaje","enviar un mensaje","¿en qué puedo ayudarte?","¿en qué estás pensando?")
    EXCLUDED_NAMES=("address and search","address bar","search tabs","search bookmarks","barra de direcciones","buscar pestañas","buscar marcadores","buscar chats","search chats","search conversations","buscar conversaciones","dirección y búsqueda")
    ADDRESS_NAMES=("address and search bar","address bar","barra de direcciones","dirección y búsqueda")
    EDITOR_KEY_DELAY=.035
    EDITOR_COPY_TIMEOUT=.85
    EDITOR_VERIFY_TIMEOUT=3.0
    EDITOR_STABILITY=.08
    EDITOR_VERIFY_INTERVAL=.12
    TAB_SETTLE=.20
    def __init__(self,clipboard):
        import win32gui,win32process,win32api,win32con,psutil
        self.gui=win32gui;self.process=win32process;self.api=win32api;self.constants=win32con;self.psutil=psutil;self.clipboard=clipboard;self.handle=None;self.lock=threading.RLock();self.local=threading.local()
    def is_brave(self,handle):
        try:return bool(handle) and self.psutil.Process(self.process.GetWindowThreadProcessId(handle)[1]).name().casefold()=="brave.exe"
        except Exception:return False
    def windows(self):
        result=[]
        def collect(handle,_):
            if self.gui.IsWindowVisible(handle) and self.is_brave(handle):
                title=self.gui.GetWindowText(handle)
                if title:result.append((handle,title))
        self.gui.EnumWindows(collect,None);return result
    def authorize(self,handle=None):
        handle=handle or self.gui.GetForegroundWindow()
        if not self.is_brave(handle):raise RuntimeError("No se ha seleccionado una ventana de Brave")
        with self.lock:self.handle=handle
        self.clear_composer();return handle
    def revoke(self):
        with self.lock:self.handle=None
        self.clear_composer()
    def authorized(self):return bool(self.handle and self.gui.IsWindow(self.handle) and self.is_brave(self.handle))
    def foreground(self):return self.authorized() and self.gui.GetForegroundWindow()==self.handle
    def activate(self):
        if not self.authorized():raise RuntimeError("Autoriza Brave primero")
        if self.foreground():return True
        try:
            if self.gui.IsIconic(self.handle):self.gui.ShowWindow(self.handle,self.constants.SW_RESTORE)
            elif self.gui.IsZoomed(self.handle):self.gui.ShowWindow(self.handle,self.constants.SW_SHOWMAXIMIZED)
            else:self.gui.ShowWindow(self.handle,self.constants.SW_SHOWNORMAL)
            self.gui.SetForegroundWindow(self.handle)
        except Exception:pass
        return self.foreground()
    def wait_foreground(self,cancel,timeout=5):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            cancel.check()
            if not self.authorized():raise RuntimeError("Autorización de Brave inexistente o expirada")
            if self.foreground():return True
            if cancel.wait(.035):cancel.check()
        raise RuntimeError("Windows no permitió recuperar el foco de Brave")
    def navigation_wait(self,cancel,seconds=.15,timeout=2):
        if cancel.wait(seconds):cancel.check()
        self.wait_foreground(cancel,timeout)
    def guard(self,cancel):
        cancel.check()
        if not self.authorized():raise RuntimeError("Autorización de Brave inexistente o expirada")
        if not self.foreground():raise RuntimeError("Brave perdió el foco")
    def clear_composer(self):
        self.local.composer=None;self.local.composer_handle=None;self.local.conversation=None
    def automation(self):
        from pywinauto.uia_defines import IUIA
        return IUIA().iuia
    def window(self):
        from pywinauto import Desktop
        return Desktop(backend="uia").window(handle=self.handle).wrapper_object()
    def element_value(self,element,attribute,default=""):
        try:
            value=getattr(element,attribute);return value if value is not None else default
        except Exception:return default
    def identity(self,element):return " ".join(str(self.element_value(element,name)) for name in ("CurrentName","CurrentAutomationId","CurrentClassName","CurrentHelpText","CurrentAriaRole")).casefold()
    def explicit_composer(self,element):
        identity=self.identity(element);return "prompt-textarea" in identity or "prosemirror" in identity or any(name in identity for name in self.COMPOSER_NAMES)
    def focused_element(self):return self.automation().GetFocusedElement()
    def same_element(self,first,second):
        try:return bool(self.automation().CompareElements(first,second))
        except Exception:
            try:return tuple(first.GetRuntimeId())==tuple(second.GetRuntimeId())
            except Exception:return False
    def descendant_or_same(self,element,target):
        if element is None or target is None:return False
        automation=self.automation();current=element
        for _ in range(16):
            if current is None:return False
            if self.same_element(current,target):return True
            try:current=automation.RawViewWalker.GetParentElement(current)
            except Exception:return False
        return False
    def keys(self,cancel,*keys):
        self.guard(cancel);pressed=[]
        try:
            for key in keys:self.api.keybd_event(key,0,0,0);pressed.append(key)
        finally:
            for key in reversed(pressed):self.api.keybd_event(key,0,self.constants.KEYEVENTF_KEYUP,0)
    def copy_selection(self,cancel,timeout=.65):
        self.guard(cancel);sequence=self.clipboard.sequence();self.keys(cancel,17,67);deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.guard(cancel)
            if self.clipboard.sequence()!=sequence:return normalize_text(self.clipboard.read())
            time.sleep(.015)
        return None
    def browser_chrome_element(self,element):
        walker=self.automation().RawViewWalker;current=element
        for _ in range(32):
            if current is None:return False
            if self.element_value(current,"CurrentControlType",0)==50030:return False
            if self.element_value(current,"CurrentNativeWindowHandle",0)==self.handle:return True
            try:current=walker.GetParentElement(current)
            except Exception:return False
        return False
    def address_value(self,cancel):
        self.guard(cancel);window=self.window()
        for wrapper in window.descendants(control_type="Edit"):
            cancel.check();element=wrapper.element_info.element
            if not any(name in self.identity(element) for name in self.ADDRESS_NAMES):continue
            if not self.browser_chrome_element(element):continue
            try:return str(wrapper.iface_value.CurrentValue or "").strip()
            except Exception:continue
        return None
    def current_url(self,cancel):
        self.wait_foreground(cancel,2);self.keys(cancel,17,76);self.navigation_wait(cancel,.075)
        try:
            focused=self.focused_element()
            if not self.browser_chrome_element(focused) or not any(name in self.identity(focused) for name in self.ADDRESS_NAMES):
                raise RuntimeError("No se confirmó el foco de la barra de direcciones")
            text=self.copy_selection(cancel,1.0)
            if text is not None:return str(text).strip()
            value=self.address_value(cancel)
            return value
        finally:
            if self.foreground():self.keys(cancel,27)
    def conversation_matches(self,current,target):
        try:
            first=normalize_chat_url(current);second=normalize_chat_url(target)
            if not first or not second:return False
            return first.rsplit("/c/",1)[-1]==second.rsplit("/c/",1)[-1]
        except Exception:return False
    def tab_selected(self,wrapper):
        try:return bool(wrapper.iface_selection_item.CurrentIsSelected)
        except Exception:return False
    def browser_tabs(self,cancel):
        self.guard(cancel);window=self.window();groups={}
        for wrapper in window.descendants(control_type="TabItem"):
            cancel.check();element=wrapper.element_info.element
            try:
                if not self.browser_chrome_element(element):continue
                parent=wrapper.parent();identity=tuple(parent.element_info.element.GetRuntimeId());groups.setdefault(identity,[]).append(wrapper)
            except Exception:continue
        candidates=[]
        for tabs in groups.values():
            selected=[tab for tab in tabs if self.tab_selected(tab)]
            if len(selected)==1:candidates.append((tabs,selected[0]))
        if len(candidates)!=1:raise RuntimeError("No se pudo identificar inequívocamente la barra de pestañas de Brave")
        return candidates[0]
    def select_tab(self,wrapper,cancel):
        self.wait_foreground(cancel,2)
        if self.tab_selected(wrapper):return
        try:wrapper.iface_selection_item.Select()
        except Exception:
            self.guard(cancel)
            rect=wrapper.rectangle()
            if rect.width()<4 or rect.height()<4:raise RuntimeError("Pestaña inaccesible")
            wrapper.click_input()
        self.navigation_wait(cancel,self.TAB_SETTLE);deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            cancel.check()
            if self.tab_selected(wrapper):
                self.wait_foreground(cancel,2);return
            if cancel.wait(.05):cancel.check()
        raise RuntimeError("No se pudo confirmar la selección de la pestaña")
    def confirmed_url(self,cancel):
        for _ in range(3):
            cancel.check();current=self.current_url(cancel)
            if current is not None:return current
            self.navigation_wait(cancel,.12)
        raise RuntimeError("No se pudo verificar la URL de la pestaña")
    def locate_conversation(self,target,cancel,report):
        current=self.confirmed_url(cancel)
        if self.conversation_matches(current,target):
            report("Conversación localizada en la pestaña activa");return True
        tabs,original=self.browser_tabs(cancel);report(f"Buscando conversación entre {len(tabs)} pestañas")
        original_element=original.element_info.element;identifiers={tuple(tab.element_info.element.GetRuntimeId()) for tab in tabs}
        for index,tab in enumerate(tabs,1):
            cancel.check()
            if self.same_element(tab.element_info.element,original_element):continue
            self.select_tab(tab,cancel);current=self.confirmed_url(cancel)
            if self.conversation_matches(current,target):
                report(f"Conversación localizada en la pestaña {index}/{len(tabs)}");return True
        current_tabs,_=self.browser_tabs(cancel)
        if {tuple(tab.element_info.element.GetRuntimeId()) for tab in current_tabs}!=identifiers:raise RuntimeError("Las pestañas cambiaron durante la búsqueda; transferencia detenida")
        self.select_tab(original,cancel);report("La conversación no está abierta en esta ventana");return False
    def open_conversation(self,url,cancel,report=lambda message:None):
        target=normalize_chat_url(url)
        if not target:raise ValueError("Configura la URL de la conversación de ChatGPT")
        self.clear_composer();self.activate();self.wait_foreground(cancel)
        if self.locate_conversation(target,cancel,report):
            self.local.conversation=target;return target
        report("Abriendo conversación en una pestaña nueva");self.keys(cancel,17,84);self.navigation_wait(cancel,.25);self.keys(cancel,17,76);self.navigation_wait(cancel,.075)
        focused=self.focused_element()
        if not self.browser_chrome_element(focused) or not any(name in self.identity(focused) for name in self.ADDRESS_NAMES):raise RuntimeError("No se confirmó la barra de direcciones de la nueva pestaña")
        self.clipboard.write(target);self.keys(cancel,17,86);self.navigation_wait(cancel,.10);self.keys(cancel,13);self.navigation_wait(cancel,.40);deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            cancel.check();self.wait_foreground(cancel,2)
            if self.conversation_matches(self.address_value(cancel),target):
                self.local.conversation=target;report("Conversación localizada");return target
            if cancel.wait(.25):cancel.check()
        if self.conversation_matches(self.confirmed_url(cancel),target):
            self.local.conversation=target;report("Conversación localizada");return target
        raise RuntimeError("No se pudo abrir la conversación configurada")
    def candidate_score(self,wrapper,window_rect,focused):
        try:
            info=wrapper.element_info;element=info.element;identity=self.identity(element);control=info.control_type
            if self.element_value(element,"CurrentIsOffscreen",False) or not self.element_value(element,"CurrentIsEnabled",True):return None
            if any(name in identity for name in self.EXCLUDED_NAMES) or "search" in identity or "buscar" in identity:return None
            explicit=self.explicit_composer(element);rect=wrapper.rectangle();width=rect.width();height=rect.height()
            if width<65 or height<12:return None
            if rect.right<=window_rect.left or rect.left>=window_rect.right or rect.bottom<=window_rect.top or rect.top>=window_rect.bottom:return None
            if control not in ("Edit","Document","Group","Pane","Custom"):return None
            if control!="Edit" and not explicit:return None
            if not explicit:
                if width<160 or rect.top<window_rect.top+window_rect.height()*.3:return None
                if rect.left+width/2<window_rect.left+window_rect.width()*.25:return None
            score=250 if explicit else 0
            if "prompt-textarea" in identity:score+=200
            if "prosemirror" in identity:score+=120
            if control=="Edit":score+=60
            if self.element_value(element,"CurrentIsKeyboardFocusable",False):score+=35
            if focused is not None and self.same_element(focused,element):score+=45
            score+=int(max(0,(rect.top-window_rect.top)/max(1,window_rect.height()))*30)+min(25,width//25)
            return {"score":score,"wrapper":wrapper,"element":element,"explicit":explicit,"name":info.name or info.automation_id or control}
        except Exception:return None
    def find_composer(self,cancel):
        self.guard(cancel);window=self.window();bounds=window.rectangle();focused=self.focused_element();candidates=[];edits=window.descendants(control_type="Edit")
        for wrapper in edits:
            cancel.check();candidate=self.candidate_score(wrapper,bounds,focused)
            if candidate:candidates.append(candidate)
        if not any(item["explicit"] for item in candidates):
            for control_type in ("Document","Group","Custom"):
                for wrapper in window.descendants(control_type=control_type):
                    cancel.check()
                    if not self.explicit_composer(wrapper.element_info.element):continue
                    candidate=self.candidate_score(wrapper,bounds,focused)
                    if candidate:candidates.append(candidate)
                if any(item["explicit"] for item in candidates):break
        self.guard(cancel);candidates.sort(key=lambda item:item["score"],reverse=True)
        if not candidates:raise RuntimeError("Brave no expone un editor de mensajes accesible")
        best=candidates[0]
        if not best["explicit"]:
            if best["score"]<110:raise RuntimeError("No fue posible identificar el editor con suficiente certeza")
            if len(candidates)>1 and best["score"]-candidates[1]["score"]<20:raise RuntimeError("Se encontraron varios editores posibles")
        return best
    def focus_matches(self,target):
        try:return self.descendant_or_same(self.focused_element(),target)
        except Exception:return False
    def focus_composer(self,cancel,report=lambda message:None,timeout=12,url=None):
        self.local.composer=None;self.local.composer_handle=None;self.activate();self.wait_foreground(cancel)
        if url:self.open_conversation(url,cancel,report)
        if not getattr(self.local,"conversation",None):
            current=self.confirmed_url(cancel)
            try:self.local.conversation=normalize_chat_url(current)
            except ValueError:raise RuntimeError("La pestaña activa no es una conversación de ChatGPT")
            if not self.local.conversation:raise RuntimeError("No se confirmó una conversación activa de ChatGPT")
        self.navigation_wait(cancel,.15);deadline=time.monotonic()+timeout;last_error=""
        while time.monotonic()<deadline:
            cancel.check();self.wait_foreground(cancel,2)
            try:
                focused=self.focused_element()
                if self.explicit_composer(focused):candidate={"element":focused,"wrapper":None}
                else:candidate=self.find_composer(cancel)
                target=candidate["element"];wrapper=candidate["wrapper"]
                if not self.focus_matches(target) and wrapper is not None:
                    try:wrapper.set_focus()
                    except Exception:pass
                    self.navigation_wait(cancel,.08)
                if not self.focus_matches(target) and wrapper is not None:
                    self.guard(cancel);wrapper.click_input();self.navigation_wait(cancel,.10)
                self.guard(cancel)
                if not self.focus_matches(target):raise RuntimeError("Se localizó el editor, pero Brave no le asignó el foco")
                self.local.composer=target;self.local.composer_handle=self.handle;report("Editor de ChatGPT enfocado");return target
            except InterruptedError:raise
            except Exception as error:
                last_error=str(error)
                if cancel.wait(.15):cancel.check()
        raise RuntimeError(last_error or "No se pudo localizar automáticamente el editor de ChatGPT")
    def composer(self,cancel):
        self.guard(cancel);target=getattr(self.local,"composer",None)
        if target is None or getattr(self.local,"composer_handle",None)!=self.handle:raise RuntimeError("El editor de ChatGPT no ha sido inicializado")
        if not self.focus_matches(target):raise RuntimeError("El editor de ChatGPT perdió el foco durante la transferencia")
        return target
    def editor_keys(self,cancel,*keys):self.composer(cancel);self.keys(cancel,*keys)
    def editor_wait(self,cancel,seconds):
        if cancel.wait(seconds):cancel.check()
        self.composer(cancel)
    def editor_end(self,cancel):
        self.editor_keys(cancel,39);self.editor_wait(cancel,self.EDITOR_KEY_DELAY);self.editor_keys(cancel,17,35);self.editor_wait(cancel,self.EDITOR_KEY_DELAY)
    def read_composer(self,cancel):
        self.composer(cancel);self.editor_keys(cancel,17,65);self.editor_wait(cancel,self.EDITOR_KEY_DELAY)
        try:
            sequence=self.clipboard.sequence();self.editor_keys(cancel,17,67);deadline=time.monotonic()+self.EDITOR_COPY_TIMEOUT
            while time.monotonic()<deadline:
                self.composer(cancel);current=self.clipboard.sequence()
                if current!=sequence:
                    self.editor_wait(cancel,self.EDITOR_STABILITY);before=self.clipboard.sequence();text=self.clipboard.read();after=self.clipboard.sequence()
                    if before==after:return normalize_text(text)
                self.editor_wait(cancel,.015)
            return ""
        finally:self.editor_end(cancel)
    def verify_composer(self,expected,cancel,timeout=None):
        deadline=time.monotonic()+(self.EDITOR_VERIFY_TIMEOUT if timeout is None else timeout);actual=""
        while True:
            self.composer(cancel);actual=self.read_composer(cancel)
            if actual==expected:return True,actual
            if time.monotonic()>=deadline:return False,actual
            self.editor_wait(cancel,self.EDITOR_VERIFY_INTERVAL)
    def insertion_diagnostic(self,previous,part,actual):
        expected=previous+part
        if actual==previous:return "El bloque nuevo no fue insertado"
        if previous and actual==part:return "El bloque nuevo reemplazó el contenido anterior"
        if not actual:return "Editor vacío o lectura no confirmada; posible conversión en adjunto"
        if expected.startswith(actual):return "Inserción incompleta o contenido truncado"
        if previous and actual.startswith(previous):return "Contenido anterior conservado; bloque nuevo alterado"
        if previous and actual.endswith(part):return "Bloque nuevo presente; contenido anterior perdido o alterado"
        if len(actual)<len(expected):return "Pérdida de contenido o lectura parcial; revisar adjuntos"
        if len(actual)>len(expected):return "Contenido adicional o duplicado"
        return "Contenido modificado durante la inserción"
    def insertion_error(self,index,total,previous,part,actual):
        expected=previous+part;difference=next((position for position,(first,second) in enumerate(zip(expected,actual)) if first!=second),min(len(expected),len(actual)));reason=self.insertion_diagnostic(previous,part,actual)
        return RuntimeError(f"Bloque {index}/{total} no verificado · anteriores {len(previous)} caracteres · bloque nuevo {len(part)} · esperados {len(expected)} · observados {len(actual)} · primera diferencia {difference} · diagnóstico: {reason}")
    def paste_text(self,parts,cancel,report=lambda message:None,interval=.15):
        self.composer(cancel)
        if self.read_composer(cancel):raise RuntimeError("El cuadro de mensaje debe estar vacío")
        parts=[normalize_text(str(part)) for part in parts];expected="";total=len(parts)
        for index,part in enumerate(parts,1):
            self.composer(cancel);previous=expected
            if previous:
                valid,actual=self.verify_composer(previous,cancel)
                if not valid:raise RuntimeError(f"Contenido alterado antes del bloque {index}/{total} · esperados {len(previous)} caracteres · observados {len(actual)}. Transferencia detenida sin insertar otro bloque.")
            self.editor_end(cancel);self.clipboard.write(part);self.editor_wait(cancel,self.EDITOR_KEY_DELAY);self.editor_keys(cancel,17,86);self.editor_wait(cancel,max(.15,interval));expected=previous+part
            verified,actual=self.verify_composer(expected,cancel)
            if not verified:
                report(f"Bloques confirmados: {index-1}/{total}");raise self.insertion_error(index,total,previous,part,actual)
            report(f"Bloque {index}/{total} verificado")
        if total:
            verified,actual=self.verify_composer(expected,cancel)
            if not verified:raise RuntimeError(f"Verificación final fallida · esperados {len(expected)} caracteres · observados {len(actual)}")
        self.editor_end(cancel);return len(expected)
    def paste_file(self,path,cancel,report=lambda message:None,timeout=8):
        path=Path(path).resolve(strict=True);self.composer(cancel)
        if self.read_composer(cancel):raise RuntimeError("El cuadro de mensaje debe estar vacío")
        self.clipboard.write_file(path);self.editor_keys(cancel,17,86);deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.guard(cancel)
            if any(path.name.casefold() in (element.element_info.name or "").casefold() for element in self.window().descendants()):
                report(f"Adjunto detectado: {path.name}");return str(path)
            if cancel.wait(.4):cancel.check()
        raise RuntimeError(f"No se confirmó el adjunto: {path}")
    def diagnostics(self):
        if not self.authorized():return "Brave no autorizado"
        result=[f"Ventana: {self.gui.GetWindowText(self.handle)}",f"Ventana activa: {self.foreground()}"]
        try:
            window=self.window();bounds=window.rectangle();focused=self.focused_element();result.append(f"Foco: {self.identity(focused)}")
            if self.foreground():
                try:
                    tabs,selected=self.browser_tabs(Cancellation());result.append(f"Pestañas detectadas: {len(tabs)}");result.append(f"Pestaña activa: {selected.element_info.name}")
                except Exception as error:result.append(f"Pestañas: {error}")
            for wrapper in window.descendants(control_type="Edit"):
                candidate=self.candidate_score(wrapper,bounds,focused)
                if candidate:result.append(f"Editor posible: {candidate['name']} · puntuación {candidate['score']}")
        except Exception as error:result.append(str(error))
        return "\n".join(result)
    def mouse_state(self):return bool(self.api.GetAsyncKeyState(1)&0x8000),self.gui.GetCursorPos()
class TaskManager:
    def __init__(self):self.lock=threading.RLock();self.tasks={}
    def start(self,name,function,on_result=lambda result:None,on_error=lambda error:None,on_status=lambda status:None,on_finished=lambda:None):
        with self.lock:
            if name in self.tasks:raise RuntimeError(f"Tarea activa: {name}")
            cancel=Cancellation()
            def execute():
                initialized=False
                try:
                    if os.name=="nt":
                        import pythoncom
                        pythoncom.CoInitialize();initialized=True
                    result=function(cancel,on_status);on_result(result)
                except Exception as error:on_error(str(error))
                finally:
                    if initialized:pythoncom.CoUninitialize()
                    with self.lock:self.tasks.pop(name,None)
                    on_finished()
            thread=threading.Thread(target=execute,name=f"CodeReceiver-{name}",daemon=True);self.tasks[name]=(thread,cancel);thread.start()
        return cancel
    def active(self,name=None):
        with self.lock:return name in self.tasks if name else bool(self.tasks)
    def cancel(self,name):
        with self.lock:
            task=self.tasks.get(name)
            if task:task[1].cancel()
    def cancel_all(self):
        with self.lock:
            for _,cancel in self.tasks.values():cancel.cancel()
    def close(self,timeout=3):
        self.cancel_all()
        with self.lock:threads=[thread for thread,_ in self.tasks.values()]
        deadline=time.monotonic()+timeout
        for thread in threads:thread.join(max(0,deadline-time.monotonic()))
        return not self.active()
class Infrastructure:
    def __init__(self):
        if os.name!="nt":raise RuntimeError("CodeReceiver requiere Windows")
        self.configuration=Configuration();self.filesystem=FileSystem();self.project=Project(self.configuration,self.filesystem);self.protocol=BlockProtocol();self.clipboard=Clipboard();self.browser=Browser(self.clipboard);self.scanner=SelectionScanner(self.browser,self.clipboard);self.path_selection=PathSelection();self.tasks=TaskManager()
    def close(self):
        self.scanner.stop();self.tasks.cancel_all();self.tasks.close();self.browser.revoke()