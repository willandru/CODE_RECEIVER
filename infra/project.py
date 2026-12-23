import threading
from pathlib import Path
from .common import safe_path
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
    def clear(self):
        with self.lock:
            self.root=None;self.base=None;self.entries={};self.language=None;self.identifier=None;self.indexed=False
    def remove(self,identifier):
        with self.lock:
            configuration=self.configuration.remove_project(identifier)
            if self.identifier==identifier:self.clear()
            return configuration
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
    def resolve(self,name):
        root,base=self.require()
        name=str(name).strip().replace("\\","/")
        if not name:raise ValueError("Ruta vacía")
        try:
            base_candidate=safe_path(base,name)
            if base_candidate.exists():return base_candidate
        except (ValueError,OSError):
            base_candidate=None
        try:
            root_candidate=safe_path(root,name)
            if root_candidate.exists():return root_candidate
        except (ValueError,OSError):
            root_candidate=None
        if base_candidate is not None:return base_candidate
        if root_candidate is not None:return root_candidate
        raise ValueError(f"Ruta fuera del proyecto o inválida: {name}")
    def project_relative(self,name):return self.resolve(name).relative_to(self.require()[0]).as_posix()
    def tree(self):
        with self.lock:
            if self.indexed:return dict(self.entries)
        return dict(self.refresh())
    def exists(self,name):return self.resolve(name).is_file()
