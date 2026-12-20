import fnmatch
from infrastructure import normalize_path
class VersionPolicy:
    def __init__(self,configuration):self.configuration=configuration
    def patterns(self):return tuple(str(pattern).replace("\\","/").strip("/").casefold() for pattern in self.configuration.get("exclude",[]) if str(pattern).strip())
    def excluded(self,name,patterns=None):
        name=normalize_path(name).casefold();parts=name.split("/");ancestors=["/".join(parts[:index]) for index in range(1,len(parts)+1)]
        for pattern in self.patterns() if patterns is None else patterns:
            if "/" in pattern:
                if any(fnmatch.fnmatchcase(path,pattern) for path in ancestors):return True
            elif any(fnmatch.fnmatchcase(part,pattern) for part in parts):return True
        return False
    def track(self,name,entry,patterns=None):return entry.get("kind") in {"file","dir"} and not self.excluded(name,patterns)
