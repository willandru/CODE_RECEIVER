import os,re,json,hashlib,tempfile
from pathlib import Path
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
