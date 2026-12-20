import re
from infrastructure import normalize_text
class CppDiagnostics:
    FILE_PATTERN=re.compile(r'\.(?:cpp|hpp)(?=[\s(:]|$)',re.I)
    OTHER_FILE_PATTERN=re.compile(r'\.(?:cxx|cc|c|hxx|hh|h|inl|ipp|tpp|ixx|cppm)(?=[\s(:]|$)',re.I)
    ERROR_PATTERN=re.compile(r'\berror\b|\bfatal error\b|CMake Error|LNK\d{4}|MSB\d{4}|\berror\s+C\d{4}',re.I)
    WARNING_PATTERN=re.compile(r'\bwarning\b|\badvertencia\b',re.I)
    MAX_LINES=200
    @classmethod
    def extract(cls,output):
        lines=normalize_text(output).splitlines();start=next((index for index,line in enumerate(lines) if cls.FILE_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.OTHER_FILE_PATTERN.search(line)),None)
        if start is None:start=next((index for index,line in enumerate(lines) if cls.ERROR_PATTERN.search(line)),max(0,len(lines)-cls.MAX_LINES))
        return "\n".join(lines[start:start+cls.MAX_LINES]).strip()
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
    def statistics(cls,output):return {"errors":len(cls.ERROR_PATTERN.findall(output)),"warnings":len(cls.WARNING_PATTERN.findall(output))}
class BuildResult:
    @staticmethod
    def create(code,output,diagnostics,**extra):
        output=normalize_text(output);success=code==0;statistics=diagnostics.statistics(output);message="" if success else diagnostics.extract(output)
        if not success and statistics["errors"]==0:statistics["errors"]=1
        result={"success":success,"code":code,"output":output,"diagnostics":message,**statistics};result.update(extra);return result
