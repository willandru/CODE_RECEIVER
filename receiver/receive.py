import re
from pathlib import Path
from infrastructure import FileBlock,normalize_text,atomic_write
class ReceiveMixin:
    def toggle_receive(self,active):
        if not active:
            self.stop_receiving();self.status("RECEIVE OFF","success","receiver");return
        self.ensure_idle();self.ensure_project()
        if self.receiving:return
        self.stop_scanner();self.deferred_version=None
        if not self.browser.authorized():
            windows=self.browser.windows()
            if windows:
                handle=self.interface.choose_browser(windows)
                if handle is not None:self.browser.authorize(handle);self.interface.set_authorized(True);self.browser_was_authorized=True
        self.receive_target=None;self.receive_queue.clear();self.receive_error=None;self.receive_sequence=self.clipboard.sequence();self.start_scanner("receiver");self.set_receive_stage("filename");self.refresh_received()
        if self.browser.authorized():
            self.status("RECEIVE ON · Esperando nombre de archivo","success","receiver");self.browser.activate()
        else:self.status("RECEIVE ON · Portapapeles activo. Autoriza Brave para detectar selecciones.","warning","receiver")
    def set_receive_stage(self,stage):
        self.receive_stage=stage;self.interface.set_receive_stage(stage,self.receive_target["name"] if self.receive_target else None)
    def refresh_received(self):
        items=list(self.receive_records.values())
        if self.receive_error:items.append({"name":"Selección inválida","status":"invalid","message":"Error","path":self.receive_error})
        self.interface.set_received(items)
    def update_receive_record(self,name,path,status,message):
        self.receive_records[name.casefold()]={"name":name,"path":str(path),"status":status,"message":message};self.refresh_received()
    def receive_failure(self,message,name=None):
        self.receive_error=str(message)
        if name and name.casefold() in self.receive_records:
            entry=self.receive_records[name.casefold()];entry["status"]="invalid";entry["message"]="Error";entry["path"]=str(message)
        self.refresh_received();self.status(str(message),"error","receiver")
    def filename_candidate(self,text,strict=False):
        text=normalize_text(str(text)).strip();lines=[line.strip() for line in text.split("\n") if line.strip() and not line.strip().startswith(("```","~~~"))]
        if len(lines)!=1:
            if strict:raise ValueError("Selecciona únicamente el nombre de un archivo")
            return None
        value=lines[0];marker=self.infrastructure.protocol.BEGIN.fullmatch(value)
        if marker:value=marker.group(2)
        cleaned=self.infrastructure.path_selection.clean(value)
        if not cleaned:
            if strict:raise ValueError("No se identificó un nombre de archivo")
            return None
        value,quoted=cleaned
        if not value or any(character in value for character in '<>|?*{};()=,"'):
            if strict:raise ValueError("La selección no corresponde a una ruta válida")
            return None
        extension=Path(value.replace("\\","/")).suffix.casefold()
        if not extension or not re.fullmatch(r"\.[a-zA-Z0-9_+-]+",extension):
            if strict:raise ValueError("No se identificó una extensión de archivo")
            return None
        if not strict and not quoted and any(character.isspace() for character in value):return None
        return value
    def receiver_language(self,name):
        filename=Path(name).name.casefold();extension=Path(name).suffix.casefold()
        if extension==".py":return self.languages["Python"]
        if extension in (".cpp",".hpp") or filename=="cmakelists.txt":return self.languages["C++"]
        raise ValueError(f"Extensión no admitida: {extension or 'sin extensión'}. Se permiten .cpp, .hpp, .py y CMakeLists.txt")
    def identify_receive_file(self,text):
        value=self.filename_candidate(text,True);self.receiver_language(value);name=self.infrastructure.path_selection.resolve(self.project,value);language=self.receiver_language(name);path=self.project.resolve(name)
        if path.exists() and not path.is_file():raise ValueError(f"La ruta corresponde a un directorio: {name}")
        relative=self.project.project_relative(name);excluded={str(item).casefold() for item in self.configuration.get("exclude",[])}
        if any(part.casefold() in excluded for part in Path(relative).parts):raise ValueError(f"Ruta excluida del proyecto: {name}")
        return {"name":name,"path":str(path),"relative":relative,"language":language.name,"exists":path.is_file(),"generation":self.scan_generation}
    def process_receive_filename(self,text):
        if not self.receiving:return
        try:target=self.identify_receive_file(text)
        except Exception as error:self.receive_failure(str(error));return
        if self.receive_target and self.receive_target["name"].casefold()==target["name"].casefold():
            self.status(f"Esperando código: {target['name']}","success","receiver");return
        self.receive_target=target;self.receive_error=None
        if target["exists"]:self.update_receive_record(target["name"],target["path"],"existing","Existente")
        else:self.update_receive_record(target["name"],target["path"],"new","Pendiente de recibir código")
        self.set_receive_stage("waiting");self.status(f"Esperando código: {target['name']}","success","receiver")
    def create_receive_file(self,target):
        if not self.receiving or self.receive_target is not target:return
        name=target["name"]
        try:
            path=self.project.resolve(name);path.parent.mkdir(parents=True,exist_ok=True);path=self.project.resolve(name);created=False
            try:
                with path.open("xb"):pass
                created=True
            except FileExistsError:
                if not path.is_file():raise ValueError(f"La ruta no es un archivo: {name}")
            self.update_receive_index(path);self.update_receive_record(name,path,"new" if created else "existing","Nuevo" if created else "Existente");self.set_receive_stage("waiting");self.status(f"Esperando código: {name}","success","receiver")
        except Exception as error:
            self.receive_failure(str(error),name);self.receive_target=None;self.receive_queue.clear();self.receive_sequence=self.clipboard.sequence();self.set_receive_stage("filename")
    def update_receive_index(self,path):
        root,_=self.project.require();path=Path(path);stat=path.stat();relative=path.relative_to(root).as_posix()
        with self.project.lock:
            self.project.entries[relative]={"kind":"file","size":stat.st_size,"mtime":stat.st_mtime_ns}
            parent=path.parent
            while parent!=root:
                self.project.entries[parent.relative_to(root).as_posix()]={"kind":"dir"};parent=parent.parent
    def capture_receive_clipboard(self):
        if not self.receiving:return
        sequence=self.clipboard.sequence()
        if sequence==self.receive_sequence:return
        text=self.clipboard.read();after=self.clipboard.sequence()
        if sequence!=after:return
        self.receive_sequence=sequence;self.scanner.sequence=sequence
        if text:self.receive_queue.append((sequence,normalize_text(text)))
    def drain_receive_queue(self):
        if self.closing or not self.receiving or self.busy():return
        if self.receive_stage in ("creating","saving"):return
        while self.receive_queue and self.receiving and not self.busy():
            sequence,text=self.receive_queue.popleft()
            if self.receive_target is None:self.process_receive_filename(text)
            else:self.process_receive_code(text)
            if self.receive_stage in ("creating","saving"):break
    def process_receive_code(self,text):
        if not self.receiving or self.receive_target is None or self.receive_stage!="waiting":return
        target=self.receive_target;name=target["name"];language=self.languages[target["language"]];candidate=self.filename_candidate(text,False)
        if candidate:
            self.process_receive_filename(candidate);return
        try:
            content=normalize_text(text)
            if self.infrastructure.protocol.detect(content):
                blocks=self.infrastructure.protocol.decode(content)
                if len(blocks)!=1:raise ValueError("Se esperaba el código de un único archivo")
                incoming=self.infrastructure.path_selection.resolve(self.project,blocks[0].name)
                if incoming.casefold()!=name.casefold():raise ValueError(f"El código recibido corresponde a {incoming}, no a {name}")
                content=blocks[0].text
            content=language.policy.unwrap(name,content)
            if not content.strip():raise ValueError("El código recibido está vacío")
            language.policy.validate_content(name,content);block=FileBlock(name,content);data=block.normalized().encode("utf-8")
        except Exception as error:
            self.receive_failure(f"Código no guardado: {error}");return
        self.receive_error=None;self.set_receive_stage("saving")
        try:
            path=self.project.resolve(name)
            if path.exists() and not path.is_file():raise ValueError(f"La ruta no es un archivo: {name}")
            path.parent.mkdir(parents=True,exist_ok=True)
            previous=path.read_bytes() if path.is_file() else None;changed=previous!=data
            if changed:atomic_write(path,data)
            self.update_receive_index(path);self.update_receive_record(name,path,"saved","Guardado" if changed else "Sin cambios");self.receive_target=None;self.receive_error=None;self.set_receive_stage("filename");self.status(f"Guardado: {name} · {len(content)} caracteres","success","receiver");self.scanner.reset_mouse();self.scanner.last_text=None
        except Exception as error:
            self.receive_failure(f"No se pudo guardar {name}: {error}");self.set_receive_stage("waiting")
