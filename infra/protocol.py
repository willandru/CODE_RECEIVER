import re
from dataclasses import dataclass
from pathlib import Path
from .common import normalize_text,normalize_path,hash_bytes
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
        prefix=base.relative_to(root).as_posix()
        if prefix!="." and value.casefold().startswith(prefix.casefold()+"/"):
            name=normalize_path(value[len(prefix)+1:]);project.resolve(name);return name
        if ".." not in value.split("/"):
            name=normalize_path(value);project.resolve(name);return name
        parts=[] if base==root else list(base.relative_to(root).parts)
        for part in value.split("/"):
            if part in ("","."):continue
            if part=="..":
                if not parts:raise ValueError("Ruta fuera de la raíz del proyecto")
                parts.pop()
            else:parts.append(part)
        if not parts:raise ValueError("La ruta no identifica un archivo")
        relative="/".join(parts)
        base_parts=[] if base==root else list(base.relative_to(root).parts)
        if parts[:len(base_parts)]==base_parts:
            name="/".join(parts[len(base_parts):])
        else:name=relative
        name=normalize_path(name);project.resolve(name);return name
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
