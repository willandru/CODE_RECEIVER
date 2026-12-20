
import time
class Concurrency:
    def busy(self):return bool(self.jobs)
    def locked(self):return any(job.get("lock",True) for job in self.jobs.values())
    def ensure_idle(self):
        if self.busy():raise RuntimeError("Espera a que finalice la operación activa")
    def ensure_project(self):return self.project.require()
    def run(self,name,panel,function,result=None,error=None,lock=True):
        self.ensure_idle();self.jobs[name]={"panel":panel,"result":result,"error":error,"lock":lock,"started":time.perf_counter()};self.interface.set_locked(self.locked());self.logger.info("Inicio de tarea: %s",name)
        if panel:self.interface.set_busy(panel,True)
        try:self.tasks.start(name,function,lambda value:self.events.result.emit(name,value),lambda message:self.events.error.emit(name,message),lambda message:self.events.status.emit(name,message),lambda:self.events.finished.emit(name))
        except Exception:
            self.jobs.pop(name,None);self.interface.set_locked(self.locked())
            if panel:self.interface.set_busy(panel,False)
            raise
    def defer_scan(self,callback):
        if "scan" not in self.jobs:return False
        self.stop_scanner();self.deferred=callback;self.tasks.cancel("scan");return True
    def cancel(self,name):
        if self.tasks.active(name):
            self.tasks.cancel(name);self.status("Cancelando operación","warning",self.jobs.get(name,{}).get("panel"))
