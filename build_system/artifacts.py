import re,json
from pathlib import Path
class CMakeArtifacts:
    def __init__(self,configuration):self.configuration=configuration
    def query(self,build):
        path=build/".cmake"/"api"/"v1"/"query"/"codemodel-v2";fresh=not path.exists()
        if fresh:
            from infrastructure import atomic_write
            atomic_write(path,b"")
        return fresh
    def reply_directory(self,build):return build/".cmake"/"api"/"v1"/"reply"
    def read(self,path):return json.loads(path.read_text(encoding="utf-8-sig"))
    def index(self,build):
        folder=self.reply_directory(build);indices=sorted(folder.glob("index-*.json"),key=lambda path:path.name,reverse=True)
        if not indices:return None
        try:
            data=self.read(indices[0]);filename=data.get("reply",{}).get("codemodel-v2",{}).get("jsonFile")
            if filename and (folder/filename).is_file():return folder/filename
        except (OSError,ValueError):pass
        return None
    def project_name(self,root,build):
        cache=build/"CMakeCache.txt"
        if cache.is_file():
            text=cache.read_text(encoding="utf-8",errors="replace");match=re.search(r"^CMAKE_PROJECT_NAME:[^=]+=(.+)$",text,re.M)
            if match:return match.group(1).strip()
        return root.name
    def artifacts(self,build):
        index=self.index(build)
        if not index:return []
        model=self.read(index);configurations=model.get("configurations",[]);configuration=str(self.configuration.get("cpp_build_configuration","Release")).casefold();selected=next((item for item in configurations if str(item.get("name","")).casefold()==configuration),None)
        if selected is None and len(configurations)==1:selected=configurations[0]
        if selected is None:return []
        result=[];seen=set()
        for reference in selected.get("targets",[]):
            filename=reference.get("jsonFile")
            if not filename:continue
            target=self.read(index.parent/filename)
            if target.get("type")!="EXECUTABLE":continue
            for artifact in target.get("artifacts",[]):
                value=artifact.get("path")
                if not value:continue
                path=Path(value);path=(path if path.is_absolute() else build/path).resolve()
                if path.suffix.casefold()!=".exe" or not path.is_file():continue
                identity=str(path).casefold()
                if identity in seen:continue
                seen.add(identity);result.append({"name":target.get("name",reference.get("name",path.stem)),"path":path})
        return result
    def from_output(self,build,output):
        from infrastructure import normalize_text
        result=[];seen=set()
        for line in normalize_text(output).splitlines():
            match=re.search(r'->\s*(.+?\.exe)"?\s*$',line,re.I)
            if not match:continue
            path=Path(match.group(1).strip().strip('"'));path=(path if path.is_absolute() else build/path).resolve()
            if not path.is_file():continue
            identity=str(path).casefold()
            if identity in seen:continue
            seen.add(identity);result.append({"name":path.stem,"path":path})
        return result
    def locate(self,root,build,output):
        candidates=self.artifacts(build) or self.from_output(build,output);expected=[self.project_name(root,build),self.configuration.get("project_name",""),root.name]
        if not candidates:raise FileNotFoundError("Compilación correcta, pero no se encontró un ejecutable generado por CMake")
        for name in expected:
            if not name:continue
            matches=[item["path"] for item in candidates if item["name"].casefold()==name.casefold() or item["path"].stem.casefold()==name.casefold()]
            if len(matches)==1:return matches[0]
        if len(candidates)==1:return candidates[0]["path"]
        raise RuntimeError("No se pudo identificar el ejecutable principal:\n"+"\n".join(str(item["path"]) for item in candidates))
