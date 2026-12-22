import re
from infrastructure import normalize_text
class CppDiagnostics:
    FILE_PATTERN=re.compile(r'\.(?:cpp|hpp)(?=[\s(:]|$)',re.I)
    OTHER_FILE_PATTERN=re.compile(r'\.(?:cxx|cc|c|hxx|hh|h|inl|ipp|tpp|ixx|cppm)(?=[\s(:]|$)',re.I)
    ERROR_PATTERN=re.compile(r'\berror\b|\bfatal error\b|CMake Error|LNK\d{4}|MSB\d{4}|\berror\s+C\d{4}',re.I)
    WARNING_PATTERN=re.compile(r'\bwarning\b|\badvertencia\b',re.I)
    COMPILER_PATTERN=re.compile(r'\b(?:fatal\s+)?error\s+C\d{4}\s*:|\.(?:cpp|hpp|cxx|cc|c|hxx|hh|h|inl|ipp|tpp|ixx|cppm):\d+(?::\d+)?:\s*(?:fatal\s+)?error\s*:',re.I)
    LINKER_PATTERN=re.compile(r'\bLNK(?:2001|2005|2019|2028|2038|1120|1169)\s*:|\bundefined reference to\b|\bmultiple definition of\b',re.I)
    INFRASTRUCTURE_PATTERN=re.compile(r'\bC(?:1033|1041|1083|1090|1356|1853|1902|1903|1904|1905)\b|\bLNK(?:1104|1168|1201|1318)\b|permission denied|access is denied|acceso denegado|sharing violation|no space left|disk full',re.I)
    MAX_LINES=200
    @classmethod
    def extract(cls,output):
        lines=normalize_text(output).splitlines();start=next((index for index,line in enumerate(lines) if cls.FILE_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.OTHER_FILE_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.ERROR_PATTERN.search(line)),max(0,len(lines)-cls.MAX_LINES))
        return "\n".join(lines[start:start+cls.MAX_LINES]).strip()
    @classmethod
    def compilation(cls,output):
        lines=normalize_text(output).splitlines();selected=[]
        for line in lines:
            if cls.INFRASTRUCTURE_PATTERN.search(line):continue
            if cls.COMPILER_PATTERN.search(line) or cls.LINKER_PATTERN.search(line):selected.append(line)
        return "\n".join(selected[:cls.MAX_LINES]).strip()
    @classmethod
    def statistics(cls,output):
        lines=normalize_text(output).splitlines();return {"errors":sum(bool(cls.ERROR_PATTERN.search(line)) for line in lines),"warnings":sum(bool(cls.WARNING_PATTERN.search(line)) for line in lines)}
class PythonDiagnostics:
    TRACEBACK_PATTERN=re.compile(r"Traceback \(most recent call last\):")
    FILE_PATTERN=re.compile(r'File\s+["\'].+?\.pyw?["\'],\s+line\s+\d+',re.I)
    ERROR_PATTERN=re.compile(r"^\s*(?:[\w.]*Error|[\w.]*Exception|KeyboardInterrupt|SystemExit)\s*(?::|$)",re.M)
    WARNING_PATTERN=re.compile(r"\b\w*Warning\b",re.I)
    MAX_LINES=200
    @classmethod
    def extract(cls,output):
        lines=normalize_text(output).splitlines();start=next((index for index,line in enumerate(lines) if cls.TRACEBACK_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.FILE_PATTERN.search(line)),max(0,len(lines)-cls.MAX_LINES))
        selected=lines[start:]
        if len(selected)>cls.MAX_LINES:selected=selected[:20]+["..."]+selected[-(cls.MAX_LINES-21):]
        return "\n".join(selected).strip()
    @classmethod
    def compilation(cls,output):return ""
    @classmethod
    def statistics(cls,output):return {"errors":len(cls.ERROR_PATTERN.findall(output)),"warnings":len(cls.WARNING_PATTERN.findall(output))}
class BuildResult:
    INTERRUPTED_CODES={130,3221225786}
    @classmethod
    def interrupted(cls,code):return (int(code)&0xffffffff) in cls.INTERRUPTED_CODES
    @classmethod
    def create(cls,code,output,diagnostics,**extra):
        output=normalize_text(output);success=code==0;statistics=diagnostics.statistics(output);interrupted=cls.interrupted(code)
        message="" if success else diagnostics.extract(output)
        compilation="" if success or interrupted else diagnostics.compilation(output)
        if extra.get("compiled") is True:compilation=""
        if not success and not interrupted and statistics["errors"]==0:statistics["errors"]=1
        if interrupted:statistics["errors"]=0
        category="success" if success else "interrupted" if interrupted else "compilation" if compilation else "execution"
        result={"success":success,"code":code,"output":output,"diagnostics":message,"compilation_diagnostics":compilation,"category":category,**statistics};result.update(extra);return result
