
import re
from pathlib import Path
from infrastructure import FileBlock,normalize_text,atomic_write
class StateManagement:
    @property
    def language_name(self):return self.project.language or self.configuration.get("language","C++")
    @property
    def language(self):return self.languages.get(self.language_name,self.languages["C++"])
    @property
    def receiving(self):return self.scanner.active and self.scanner.mode=="receiver"
    @property
    def transferring_scan(self):return self.scanner.active and self.scanner.mode=="transfer"
    def stop_countdown(self):self.transfer_timer.stop();self.interface.set_transfer_countdown(False)
    def stop_scanner(self):
        self.stop_countdown();self.scan_generation+=1
        if self.receiving:
            self.receive_target=None;self.receive_queue.clear();self.receive_stage="off";self.receive_sequence=self.clipboard.sequence()
        self.scanner.stop();self.interface.set_transfer_scanning(False);self.interface.set_receiving(False);self.interface.set_receive_stage("off")
    def stop_receiving(self):
        if self.receiving:self.stop_scanner()
        else:self.interface.set_receiving(False)
    def stop_transfer_scan(self):
        self.stop_countdown()
        if self.transferring_scan:self.stop_scanner()
        else:self.interface.set_transfer_scanning(False)
    def start_scanner(self,mode):
        self.ensure_project();self.scan_generation+=1;self.scanner.start(mode);self.interface.set_transfer_scanning(mode=="transfer");self.interface.set_receiving(mode=="receiver")
    def clear_received(self):
        self.receive_records.clear();self.receive_target=None;self.receive_queue.clear();self.receive_error=None;self.receive_sequence=self.clipboard.sequence();self.receive_stage="filename" if self.receiving else "off";self.interface.set_received([]);self.interface.set_receive_stage(self.receive_stage)
        if self.receiving:self.scan_generation+=1;self.scanner.reset()
    def refresh_transfer(self):
        items=self.language.inspect_paths(list(self.transfer_paths.values())) if self.transfer_paths and self.project.root else [];self.interface.set_transfer_files(items);return items
    def clear_transfer(self,reset_detection=False):
        if "transfer" in self.jobs:return
        self.stop_countdown();self.transfer_paths.clear()
        if reset_detection:self.transfer_last_text=None
        else:
            try:self.transfer_last_text=self.clipboard.read()
            except Exception:pass
        self.scanner.synchronize();self.interface.set_transfer_files([])
    def clear_transfer_after_success(self):self.transfer_paths.clear();self.interface.set_transfer_files([]);self.stop_countdown()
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
        extension=Path(name).suffix.casefold()
        if extension not in self.RECEIVER_EXTENSIONS:raise ValueError(f"Extensión no admitida: {extension or 'sin extensión'}. Solo .cpp, .hpp y .py")
        return self.languages["Python" if extension==".py" else "C++"]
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
        if target["exists"]:
            self.update_receive_record(target["name"],target["path"],"existing","Existente");self.set_receive_stage("waiting");self.status(f"Esperando código: {target['name']}","success","receiver")
        else:
            self.update_receive_record(target["name"],target["path"],"new","Nuevo");self.set_receive_stage("creating");self.create_receive_file(target)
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
            previous=path.read_bytes() if path.is_file() else None;changed=previous!=data
            if changed:atomic_write(path,data)
            self.update_receive_index(path);self.update_receive_record(name,path,"saved","Guardado" if changed else "Sin cambios");self.receive_target=None;self.receive_error=None;self.set_receive_stage("filename");self.status(f"Guardado: {name} · {len(content)} caracteres","success","receiver");self.scanner.reset_mouse();self.scanner.last_text=None
        except Exception as error:
            self.receive_failure(f"No se pudo guardar {name}: {error}");self.set_receive_stage("waiting")
    def route_selection(self,mode,text,automatic=True,sequence=None):
        if not text:return
        if automatic and (not self.scanner.active or self.scanner.mode!=mode):return
        if mode=="transfer":
            text=self.scanner.accept(text)
            if text:self.process_transfer_text(text,automatic)
        elif mode=="receiver":
            self.receive_sequence=sequence if sequence is not None else self.clipboard.sequence();self.scanner.sequence=self.receive_sequence
            if self.receive_target is None:self.process_receive_filename(text)
            else:
                self.receive_queue.append((self.receive_sequence,normalize_text(text)))
                if not self.busy():self.drain_receive_queue()
