import difflib
from infrastructure import hash_bytes
class VersionComparison:
    @staticmethod
    def equivalent(first,second):
        if first is None or second is None:return first is second
        if first.get("kind")!=second.get("kind"):return False
        if first.get("tracked")!=second.get("tracked"):return False
        if first.get("kind")!="file":return True
        if first.get("tracked"):return first.get("hash")==second.get("hash")
        return True
    @classmethod
    def compare(cls,before,after,renames=True):
        changes={}
        for name in sorted(set(before)|set(after),key=str.casefold):
            previous=before.get(name);current=after.get(name)
            if previous is None:status="A"
            elif current is None:status="D"
            elif not cls.equivalent(previous,current):status="M"
            else:continue
            changes[name]={"status":status,"before":previous,"after":current}
        if renames:
            deleted={};added={}
            for name,change in changes.items():
                entry=change["before"] if change["status"]=="D" else change["after"] if change["status"]=="A" else None
                if entry and entry.get("kind")=="file" and entry.get("hash"):
                    target=deleted if change["status"]=="D" else added;target.setdefault(entry["hash"],[]).append(name)
            for checksum in deleted.keys()&added.keys():
                if len(deleted[checksum])==1 and len(added[checksum])==1:
                    old=deleted[checksum][0];new=added[checksum][0];changes[old]["renamed_to"]=new;changes[new]["renamed_from"]=old;changes[new]["status"]="R"
        return changes
    @staticmethod
    def text(data):
        if b"\x00" in data:raise ValueError("El archivo contiene datos binarios")
        try:return data.decode("utf-8-sig")
        except UnicodeDecodeError:raise ValueError("El archivo no está codificado en UTF-8")
    @classmethod
    def diff(cls,first,second,first_label,second_label):
        if first==second:return ""
        try:
            before=cls.text(first).splitlines(keepends=True);after=cls.text(second).splitlines(keepends=True)
        except ValueError:return f"Contenido binario o codificación no compatible\nAnterior: {len(first)} bytes\nPosterior: {len(second)} bytes\nLos contenidos son diferentes."
        result=list(difflib.unified_diff(before,after,fromfile=first_label,tofile=second_label,n=3))
        return "".join(line if line.endswith("\n") else line+"\n" for line in result)
