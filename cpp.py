import re,uuid
from pathlib import Path
from infrastructure import DATA_DIRECTORY,FileBlock,Cancellation,normalize_path,normalize_text,atomic_write,normalize_chat_url
class CppFilePolicy:
    SOURCE_EXTENSIONS={".cpp",".cxx",".cc",".c",".hpp",".hxx",".hh",".h",".inl",".ipp",".tpp",".ixx",".cppm"}
    SHADER_EXTENSIONS={".glsl",".vert",".frag",".geom",".comp",".tesc",".tese",".vs",".fs",".gs",".hlsl"}
    CONFIG_EXTENSIONS={".cmake",".json",".xml",".yaml",".yml",".ini",".cfg",".toml",".txt",".md",".rc",".def",".natvis",".props",".targets",".sln",".vcxproj",".filters"}
    SPECIAL_NAMES={"cmakelists.txt","makefile","readme","license",".gitignore",".gitattributes",".clang-format",".clang-tidy",".editorconfig",".gitmodules"}
    @classmethod
    def supported(cls,name):
        path=Path(name)
        return path.suffix.lower() in cls.SOURCE_EXTENSIONS|cls.SHADER_EXTENSIONS|cls.CONFIG_EXTENSIONS or path.name.lower() in cls.SPECIAL_NAMES
    @classmethod
    def source(cls,name):return Path(name).suffix.lower() in cls.SOURCE_EXTENSIONS
    @classmethod
    def validate(cls,name):
        name=normalize_path(name)
        if not cls.supported(name):raise ValueError(f"Archivo no admitido por C++: {name}")
        return name
    @classmethod
    def validate_content(cls,name,text):
        cls.validate(name)
        if "\x00" in text:raise ValueError(f"Contenido binario o inválido: {name}")
        text.encode("utf-8");return text
    @classmethod
    def unwrap(cls,name,text):
        if Path(name).suffix.lower()==".md":return text
        match=re.fullmatch(r'\n*```[a-zA-Z0-9_+.\-]*[ \t]*\n(.*?)\n```[ \t]*\n*',text,re.S)
        return match.group(1)+"\n" if match else text
class CppTransfer:
    MAX_LINES=100
    MAX_CHARS=8000
    INTERVAL=.15
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.project=infrastructure.project;self.filesystem=infrastructure.filesystem;self.protocol=infrastructure.protocol;self.browser=infrastructure.browser;self.path_selection=infrastructure.path_selection;self.configuration=infrastructure.configuration
    def extract_paths(self,text):return self.path_selection.extract(text,self.project,CppFilePolicy.supported)
    def parse_paths(self,paths):
        if isinstance(paths,str):paths=paths.splitlines()
        result=[];seen=set()
        for raw in paths:
            name=str(raw).strip()
            if not name:continue
            name=CppFilePolicy.validate(self.path_selection.resolve(self.project,name));identity=name.casefold()
            if identity in seen:continue
            seen.add(identity);result.append(name)
        if not result:raise ValueError("No se han seleccionado archivos C++")
        return result
    def inspect(self,paths):
        if isinstance(paths,str):paths=paths.splitlines()
        result=[];seen=set()
        for raw in paths:
            name=str(raw).strip()
            if not name:continue
            try:
                name=CppFilePolicy.validate(self.path_selection.resolve(self.project,name));identity=name.casefold()
                if identity in seen:continue
                seen.add(identity);path=self.project.resolve(name);exists=path.is_file();result.append({"name":name,"path":str(path),"status":"existing" if exists else "missing","size":path.stat().st_size if exists else 0,"message":"Localizado" if exists else "No localizado"})
            except Exception as error:result.append({"name":name,"path":"","status":"invalid","size":0,"message":str(error)})
        return result
    def prepare(self,paths,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();root,base=self.project.require();names=self.parse_paths(paths);blocks=[];missing=[]
        for name in names:
            cancel.check();path=self.project.resolve(name)
            if not path.is_file():missing.append(name);continue
            text=self.filesystem.read_text(path);CppFilePolicy.validate_content(name,text);blocks.append(FileBlock(name,text))
        if missing:raise FileNotFoundError("Archivos no encontrados:\n"+"\n".join(missing))
        combined=self.protocol.encode(blocks)
        if not self.protocol.verify(combined,blocks):raise RuntimeError("Error de integridad durante preparación C++")
        parts=self.protocol.chunks(combined,self.MAX_LINES,self.MAX_CHARS);destination=DATA_DIRECTORY/"transfers"/"cpp"/uuid.uuid4().hex[:12]/"combined_code.txt";data=combined.encode("utf-8");atomic_write(destination,data)
        if destination.read_bytes()!=data:raise IOError("Error verificando combined_code.txt")
        result={"language":"C++","blocks":blocks,"text":combined,"path":str(destination),"chunks":parts,"files":len(blocks),"characters":len(combined),"lines":len(combined.splitlines()),"project":str(root),"base":str(base),"mode":"text","chat_url":self.configuration.get("chat_url","")}
        report(f"{len(blocks)} archivos · {len(parts)} bloques de hasta {self.MAX_LINES} líneas · {len(combined)} caracteres");return result
    def validate_prepared(self,prepared):
        root,base=self.project.require()
        if prepared.get("language")!="C++":raise ValueError("Transferencia incompatible con C++")
        if prepared.get("project")!=str(root) or prepared.get("base")!=str(base):raise RuntimeError("El proyecto activo ha cambiado")
        combined=prepared["text"];blocks=prepared["blocks"];parts=prepared["chunks"];path=Path(prepared["path"])
        if "".join(parts)!=combined or not self.protocol.verify(combined,blocks):raise RuntimeError("El contenido preparado perdió integridad")
        if any(part.count("\n")+1>self.MAX_LINES or len(part)>self.MAX_CHARS for part in parts):raise RuntimeError("Límite de bloque C++ excedido")
        if not path.is_file() or path.read_bytes()!=combined.encode("utf-8"):raise RuntimeError("El archivo preparado fue modificado")
        return combined,blocks,parts,path
    def deliver(self,prepared,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();cancel.check();combined,blocks,parts,path=self.validate_prepared(prepared);url=normalize_chat_url(prepared.get("chat_url"))
        if not url:raise RuntimeError("Configura la URL de la conversación del proyecto")
        if not self.browser.authorized():raise RuntimeError("Autoriza Brave antes de transferir")
        try:
            report("Localizando conversación");self.browser.focus_composer(cancel,report,url=url);cancel.check();report(f"Transferencia C++: {len(parts)} bloques");transferred=self.browser.paste_text(parts,cancel,report,self.INTERVAL)
            if transferred!=len(combined):raise RuntimeError("Transferencia C++ incompleta")
            report(f"Transferencia C++ completada: {len(blocks)} archivos");return {"success":True,"files":len(blocks),"blocks":len(parts),"characters":transferred,"path":str(path),"mode":"text","submitted":False}
        except InterruptedError:raise
        except Exception as error:raise RuntimeError(f"{error}\nArchivo preparado: {path}") from error
        finally:self.browser.clear_composer()
    def transfer(self,paths,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();return self.deliver(self.prepare(paths,cancel,report),cancel,report)
    def copy(self,prepared):
        combined,blocks,parts,path=self.validate_prepared(prepared);self.infrastructure.clipboard.write(combined);return len(combined)
class CppReceiver:
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.project=infrastructure.project;self.protocol=infrastructure.protocol;self.filesystem=infrastructure.filesystem
    def detect(self,text):return self.protocol.detect(text)
    def receive(self,text):
        blocks=self.protocol.decode(text);result=[];seen=set()
        for block in blocks:
            name=CppFilePolicy.validate(block.name);identity=name.casefold()
            if identity in seen:raise ValueError(f"Archivo duplicado: {name}")
            self.project.resolve(name);content=CppFilePolicy.unwrap(name,normalize_text(block.text));CppFilePolicy.validate_content(name,content);result.append(FileBlock(name,content));seen.add(identity)
        return result
    def inspect(self,blocks):
        result=[]
        for block in blocks:
            name=CppFilePolicy.validate(block.name);path=self.project.resolve(name);exists=path.is_file()
            if path.exists() and not exists:raise ValueError(f"La ruta corresponde a un directorio: {name}")
            data=self.encode_content(path,block.text);previous=path.read_bytes() if exists else None;status="unchanged" if previous==data else "existing" if exists else "new";message={"unchanged":"Sin modificaciones","existing":"Archivo existente","new":"Archivo nuevo"}[status];result.append({"name":name,"path":str(path),"status":status,"message":message,"size":len(data),"lines":len(block.text.splitlines()),"checksum":block.checksum()})
        return result
    def encode_content(self,path,text):
        text=normalize_text(text)
        if not path.is_file():return text.encode("utf-8")
        previous=path.read_bytes();bom=previous.startswith(b"\xef\xbb\xbf")
        if b"\r\n" in previous and previous.count(b"\r\n")==previous.count(b"\n"):text=text.replace("\n","\r\n")
        return text.encode("utf-8-sig" if bom else "utf-8")
    def changes(self,blocks):
        result={};seen=set()
        for block in blocks:
            name=CppFilePolicy.validate(block.name);CppFilePolicy.validate_content(name,block.text);path=self.project.resolve(name);relative=self.project.project_relative(name)
            if relative.casefold() in seen:raise ValueError(f"Archivo duplicado: {relative}")
            if path.exists() and not path.is_file():raise ValueError(f"La ruta no es un archivo: {name}")
            seen.add(relative.casefold());data=self.encode_content(path,block.text)
            if not path.exists() or path.read_bytes()!=data:result[relative]=data
        return result
    def scan_selection(self,cancel=None):
        cancel=cancel or Cancellation();text=self.infrastructure.browser.copy_selection(cancel);return self.receive(text) if text and self.detect(text) else []
    def scan_clipboard(self):
        text=self.infrastructure.clipboard.read();return self.receive(text) if text and self.detect(text) else []
class CppLanguage:
    name="C++"
    identifier="cpp"
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.transfer_engine=CppTransfer(infrastructure);self.receiver_engine=CppReceiver(infrastructure);self.policy=CppFilePolicy
    def supports(self,name):return self.policy.supported(name)
    def extract_paths(self,text):return self.transfer_engine.extract_paths(text)
    def inspect_paths(self,paths):return self.transfer_engine.inspect(paths)
    def prepare(self,paths,cancel=None,report=lambda message:None):return self.transfer_engine.prepare(paths,cancel,report)
    def deliver(self,prepared,cancel=None,report=lambda message:None):return self.transfer_engine.deliver(prepared,cancel,report)
    def transfer(self,paths,cancel=None,report=lambda message:None):return self.transfer_engine.transfer(paths,cancel,report)
    def copy_transfer(self,prepared):return self.transfer_engine.copy(prepared)
    def detect(self,text):return self.receiver_engine.detect(text)
    def receive(self,text):return self.receiver_engine.receive(text)
    def inspect_received(self,blocks):return self.receiver_engine.inspect(blocks)
    def changes(self,blocks):return self.receiver_engine.changes(blocks)
    def scan_selection(self,cancel=None):return self.receiver_engine.scan_selection(cancel)
    def scan_clipboard(self):return self.receiver_engine.scan_clipboard()