
from PySide6.QtCore import QObject,Signal,Qt,QTimer
class ApplicationEvents(QObject):
    result=Signal(str,object)
    error=Signal(str,str)
    status=Signal(str,str)
    finished=Signal(str)
class EventCoordination:
    def task_result(self,name,value):
        if self.closing:return
        job=self.jobs.get(name)
        if not job:return
        try:
            callback=job.get("result")
            if callback:callback(value)
        except Exception as error:self.logger.exception("Error procesando resultado: %s",name);self.status(str(error),"error",job.get("panel"))
    def task_error(self,name,message):
        if self.closing:return
        job=self.jobs.get(name,{});self.status(message,"error",job.get("panel"));callback=job.get("error")
        if callback:
            try:callback(message)
            except Exception as error:self.status(str(error),"error",job.get("panel"))
    def task_status(self,name,message):
        if self.closing:return
        job=self.jobs.get(name)
        if job:self.status(message,"busy",job.get("panel"))
    def task_finished(self,name):
        job=self.jobs.pop(name,None)
        if not job or self.closing:return
        self.logger.info("Fin de tarea: %s · %.1f ms",name,(time.perf_counter()-job["started"])*1000)
        if self.receiving:
            try:self.capture_receive_clipboard()
            except Exception as error:self.receive_failure(str(error))
        panel=job.get("panel")
        if panel:self.interface.set_busy(panel,False)
        self.interface.set_locked(self.locked());self.scanner.synchronize()
        if self.deferred:
            callback=self.deferred;self.deferred=None;QTimer.singleShot(0,lambda:self.execute_deferred(callback));return
        if self.receiving and self.receive_queue:
            QTimer.singleShot(0,self.drain_receive_queue);return
        if self.deferred_version and not self.receiving:
            identifier=self.deferred_version;self.deferred_version=None
            if self.interface.active_panel=="versions":QTimer.singleShot(0,lambda:self.execute_deferred(lambda:self.select_version(identifier)))
    def execute_deferred(self,callback):
        if self.closing:return
        try:callback()
        except Exception as error:self.status(str(error),"error",self.interface.active_panel)
