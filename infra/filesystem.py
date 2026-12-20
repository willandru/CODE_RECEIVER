import os,hashlib,stat
from pathlib import Path
from .common import safe_path,atomic_write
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
                    if entry.is_symlink() or attributes&reparse and (getattr(metadata,"st_reparse_tag",0)==getattr(stat,"IO_REPARSE_TAG_MOUNT_POINT",0xA0000003) or (Path(entry.path).is_symlink() or getattr(Path(entry.path),"is_junction",lambda:False)())):records.append((False,name,entry.path,{"kind":"link"}))
                    elif stat.S_ISDIR(metadata.st_mode):records.append((True,name,entry.path,{"kind":"dir"}))
                    elif stat.S_ISREG(metadata.st_mode):records.append((False,name,entry.path,{"kind":"file","size":metadata.st_size,"mtime":metadata.st_mtime_ns}))
            for directory,name,path,metadata in sorted(records,key=lambda record:(not record[0],record[1].casefold())):
                items[name]=metadata
                if directory:visit(path,name+"/")
        visit(root);return items
    def read_bytes(self,path):return Path(path).read_bytes()
    def read_text(self,path):
        from .common import normalize_text
        return normalize_text(Path(path).read_bytes().decode("utf-8-sig"))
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
