import re,ast,io,codecs,tokenize,uuid
from pathlib import Path
from infrastructure import DATA_DIRECTORY,FileBlock,Cancellation,normalize_path,normalize_text,atomic_write,normalize_chat_url
class PythonFilePolicy:
    SOURCE_EXTENSIONS={".py",".pyw",".pyi"}
    CONFIG_EXTENSIONS={".txt",".json",".toml",".ini",".cfg",".yaml",".yml",".xml",".md",".rst",".sql",".html",".css",".js",".qss",".ui",".spec",".bat",".ps1",".sh"}
    SPECIAL_NAMES={".gitignore",".gitattributes",".editorconfig","dockerfile","makefile","license","readme","pipfile","pipfile.lock","uv.lock","poetry.lock"}
    @classmethod
    def supported(cls,name):
        path=Path(name)
        return path.suffix.lower() in cls.SOURCE_EXTENSIONS|cls.CONFIG_EXTENSIONS or path.name.lower() in cls.SPECIAL_NAMES
    @classmethod
    def source(cls,name):return Path(name).suffix.lower() in cls.SOURCE_EXTENSIONS
    @classmethod
    def validate(cls,name):
        name=normalize_path(name)
        if not cls.supported(name):raise ValueError(f"Archivo no admitido por Python: {name}")
        return name
    @classmethod
    def encoding(cls,name,data):
        if cls.source(name):
            encoding,_=tokenize.detect_encoding(io.BytesIO(data).readline);return encoding
        return "utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8"
    @classmethod
    def read(cls,path):
        path=Path(path);data=path.read_bytes();return normalize_text(data.decode(cls.encoding(path.name,data)))
    @classmethod
    def validate_content(cls,name,text):
        cls.validate(name)
        if "\x00" in text:raise ValueError(f"Contenido binario o inválido: {name}")
        if cls.source(name):
            try:ast.parse(text,filename=name)
            except SyntaxError as error:raise ValueError(f"{name}:{error.lineno}:{error.offset}: {error.msg}") from error
        return text
    @classmethod
    def unwrap(cls,name,text):
        if Path(name).suffix.lower() in {".md",".rst"}:return text
        match=re.fullmatch(r'\n*```[a-zA-Z0-9_+.\-]*[ \t]*\n(.*?)\n```[ \t]*\n*',text,re.S)
        return match.group(1)+"\n" if match else text
    @classmethod
    def encode_content(cls,path,text):
        path=Path(path);text=normalize_text(text);previous=path.read_bytes() if path.is_file() else b""
        if cls.source(path.name):
            encoding,_=tokenize.detect_encoding(io.BytesIO(text.encode("utf-8")).readline)
            if previous.startswith(codecs.BOM_UTF8) and codecs.lookup(encoding).name=="utf-8":encoding="utf-8-sig"
        else:encoding="utf-8-sig" if previous.startswith(codecs.BOM_UTF8) else "utf-8"
        if b"\r\n" in previous and previous.count(b"\r\n")==previous.count(b"\n"):text=text.replace("\n","\r\n")
        try:return text.encode(encoding)
        except UnicodeError as error:raise ValueError(f"El contenido de {path.name} no es compatible con {encoding}") from error
class PythonTransfer:
    MAX_LINES=200
    MAX_CHARS=8000
    INTERVAL=.15
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.project=infrastructure.project;self.protocol=infrastructure.protocol;self.browser=infrastructure.browser;self.clipboard=infrastructure.clipboard;self.path_selection=infrastructure.path_selection;self.configuration=infrastructure.configuration
    def extract_paths(self,text):return self.path_selection.extract(text,self.project,PythonFilePolicy.supported)
    def parse_paths(self,paths):
        if isinstance(paths,str):paths=paths.splitlines()
        result=[];seen=set()
        for raw in paths:
            name=str(raw).strip()
            if not name:continue
            name=PythonFilePolicy.validate(self.path_selection.resolve(self.project,name));identity=name.casefold()
            if identity in seen:continue
            seen.add(identity);result.append(name)
        if not result:raise ValueError("No se han seleccionado archivos Python")
        return result
    def inspect(self,paths):
        if isinstance(paths,str):paths=paths.splitlines()
        result=[];seen=set()
        for raw in paths:
            name=str(raw).strip()
            if not name:continue
            try:
                name=PythonFilePolicy.validate(self.path_selection.resolve(self.project,name));identity=name.casefold()
                if identity in seen:continue
                seen.add(identity);path=self.project.resolve(name);exists=path.is_file();result.append({"name":name,"path":str(path),"status":"existing" if exists else "missing","size":path.stat().st_size if exists else 0,"message":"Localizado" if exists else "No localizado"})
            except Exception as error:result.append({"name":name,"path":"","status":"invalid","size":0,"message":str(error)})
        return result
    def prepare(self,paths,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();root,base=self.project.require();names=self.parse_paths(paths);blocks=[];missing=[]
        for name in names:
            cancel.check();path=self.project.resolve(name)
            if not path.is_file():missing.append(name);continue
            text=PythonFilePolicy.read(path)
            if "\x00" in text:raise ValueError(f"Contenido inválido: {name}")
            blocks.append(FileBlock(name,text))
        if missing:raise FileNotFoundError("Archivos no encontrados:\n"+"\n".join(missing))
        combined=self.protocol.encode(blocks)
        if not self.protocol.verify(combined,blocks):raise RuntimeError("Error de integridad durante preparación Python")
        parts=self.protocol.chunks(combined,self.MAX_LINES,self.MAX_CHARS);destination=DATA_DIRECTORY/"transfers"/"python"/uuid.uuid4().hex[:12]/"combined_code.txt";data=combined.encode("utf-8");atomic_write(destination,data)
        if destination.read_bytes()!=data:raise IOError("Error verificando combined_code.txt")
        result={"language":"Python","blocks":blocks,"text":combined,"path":str(destination),"chunks":parts,"files":len(blocks),"characters":len(combined),"lines":len(combined.splitlines()),"project":str(root),"base":str(base),"mode":"text","chat_url":self.configuration.get("chat_url","")}
        report(f"{len(blocks)} archivos · {len(parts)} bloques de hasta {self.MAX_LINES} líneas · {len(combined)} caracteres");return result
    def validate_prepared(self,prepared):
        root,base=self.project.require()
        if prepared.get("language")!="Python":raise ValueError("Transferencia incompatible con Python")
        if prepared.get("project")!=str(root) or prepared.get("base")!=str(base):raise RuntimeError("El proyecto activo ha cambiado")
        path=Path(prepared["path"]);combined=prepared["text"];blocks=prepared["blocks"];parts=prepared["chunks"]
        if "".join(parts)!=combined or not self.protocol.verify(combined,blocks):raise RuntimeError("El contenido preparado perdió integridad")
        if any(part.count("\n")+1>self.MAX_LINES or len(part)>self.MAX_CHARS for part in parts):raise RuntimeError("Límite de bloque Python excedido")
        if not path.is_file() or path.read_bytes()!=combined.encode("utf-8"):raise RuntimeError("El archivo preparado fue modificado")
        return combined,blocks,parts,path
    def deliver(self,prepared,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();cancel.check();combined,blocks,parts,path=self.validate_prepared(prepared);url=normalize_chat_url(prepared.get("chat_url"))
        if not url:raise RuntimeError("Configura la URL de la conversación del proyecto")
        if not self.browser.authorized():raise RuntimeError("Autoriza Brave antes de transferir")
        try:
            report("Localizando conversación");self.browser.focus_composer(cancel,report,url=url);cancel.check();report(f"Transferencia Python: {len(parts)} bloques");transferred=self.browser.paste_text(parts,cancel,report,self.INTERVAL)
            if transferred!=len(combined):raise RuntimeError("Transferencia Python incompleta")
            report(f"Transferencia Python completada: {len(blocks)} archivos");return {"success":True,"files":len(blocks),"blocks":len(parts),"characters":transferred,"path":str(path),"mode":"text","submitted":False}
        except InterruptedError:raise
        except Exception as error:raise RuntimeError(f"{error}\nArchivo preparado: {path}") from error
        finally:self.browser.clear_composer()
    def transfer(self,paths,cancel=None,report=lambda message:None):
        cancel=cancel or Cancellation();return self.deliver(self.prepare(paths,cancel,report),cancel,report)
    def copy(self,prepared):
        combined,blocks,parts,path=self.validate_prepared(prepared);self.clipboard.write(combined);return len(combined)
    def copy_attachment(self,prepared):
        combined,blocks,parts,path=self.validate_prepared(prepared);self.clipboard.write_file(path);return str(path)
class PythonReceiver:
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.project=infrastructure.project;self.protocol=infrastructure.protocol
    def detect(self,text):return self.protocol.detect(text)
    def receive(self,text):
        blocks=self.protocol.decode(text);result=[];seen=set()
        for block in blocks:
            name=PythonFilePolicy.validate(block.name);identity=name.casefold()
            if identity in seen:raise ValueError(f"Archivo duplicado: {name}")
            self.project.resolve(name);content=PythonFilePolicy.unwrap(name,normalize_text(block.text));PythonFilePolicy.validate_content(name,content);result.append(FileBlock(name,content));seen.add(identity)
        return result
    def inspect(self,blocks):
        result=[]
        for block in blocks:
            name=PythonFilePolicy.validate(block.name);path=self.project.resolve(name);exists=path.is_file()
            if path.exists() and not exists:raise ValueError(f"La ruta corresponde a un directorio: {name}")
            data=PythonFilePolicy.encode_content(path,block.text);previous=path.read_bytes() if exists else None;status="unchanged" if previous==data else "existing" if exists else "new";message={"unchanged":"Sin modificaciones","existing":"Archivo existente","new":"Archivo nuevo"}[status];result.append({"name":name,"path":str(path),"status":status,"message":message,"size":len(data),"lines":len(block.text.splitlines()),"checksum":block.checksum()})
        return result
    def changes(self,blocks):
        result={};seen=set()
        for block in blocks:
            name=PythonFilePolicy.validate(block.name);PythonFilePolicy.validate_content(name,block.text);path=self.project.resolve(name);relative=self.project.project_relative(name);identity=relative.casefold()
            if identity in seen:raise ValueError(f"Archivo duplicado: {relative}")
            if path.exists() and not path.is_file():raise ValueError(f"La ruta no es un archivo: {name}")
            data=PythonFilePolicy.encode_content(path,block.text);seen.add(identity)
            if not path.exists() or path.read_bytes()!=data:result[relative]=data
        return result
    def scan_selection(self,cancel=None):
        cancel=cancel or Cancellation();text=self.infrastructure.browser.copy_selection(cancel);return self.receive(text) if text and self.detect(text) else []
    def scan_clipboard(self):
        text=self.infrastructure.clipboard.read();return self.receive(text) if text and self.detect(text) else []
class PythonLanguage:
    name="Python"
    identifier="python"
    def __init__(self,infrastructure):
        self.infrastructure=infrastructure;self.transfer_engine=PythonTransfer(infrastructure);self.receiver_engine=PythonReceiver(infrastructure);self.policy=PythonFilePolicy
    def supports(self,name):return self.policy.supported(name)
    def extract_paths(self,text):return self.transfer_engine.extract_paths(text)
    def inspect_paths(self,paths):return self.transfer_engine.inspect(paths)
    def prepare(self,paths,cancel=None,report=lambda message:None):return self.transfer_engine.prepare(paths,cancel,report)
    def deliver(self,prepared,cancel=None,report=lambda message:None):return self.transfer_engine.deliver(prepared,cancel,report)
    def transfer(self,paths,cancel=None,report=lambda message:None):return self.transfer_engine.transfer(paths,cancel,report)
    def copy_transfer(self,prepared):return self.transfer_engine.copy(prepared)
    def copy_attachment(self,prepared):return self.transfer_engine.copy_attachment(prepared)
    def detect(self,text):return self.receiver_engine.detect(text)
    def receive(self,text):return self.receiver_engine.receive(text)
    def inspect_received(self,blocks):return self.receiver_engine.inspect(blocks)
    def changes(self,blocks):return self.receiver_engine.changes(blocks)
    def scan_selection(self,cancel=None):return self.receiver_engine.scan_selection(cancel)
    def scan_clipboard(self):return self.receiver_engine.scan_clipboard()