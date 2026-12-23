
import os,time,threading,logging
class Cancellation:
    def __init__(self):self.event=threading.Event()
    def cancel(self):self.event.set()
    def reset(self):self.event.clear()
    def is_set(self):return self.event.is_set()
    def wait(self,seconds):return self.event.wait(seconds)
    def check(self):
        if self.is_set():raise InterruptedError("Operación cancelada")
class TaskManager:
    def __init__(self):
        self.lock=threading.RLock();self.tasks={};self.closed=False;self.logger=logging.getLogger("CodeReceiver")
    def start(self,name,function,on_result=lambda result:None,on_error=lambda error:None,on_status=lambda status:None,on_finished=lambda:None):
        with self.lock:
            if self.closed:raise RuntimeError("El administrador de tareas está cerrado")
            if name in self.tasks:raise RuntimeError(f"Tarea activa: {name}")
            cancel=Cancellation()
            def execute():
                initialized=False
                try:
                    if os.name=="nt":
                        import pythoncom
                        pythoncom.CoInitialize();initialized=True
                    cancel.check();result=function(cancel,on_status)
                    if not cancel.is_set():on_result(result)
                except Exception as error:
                    if not cancel.is_set():on_error(str(error))
                finally:
                    try:
                        if initialized:pythoncom.CoUninitialize()
                    except Exception:self.logger.exception("Error liberando COM: %s",name)
                    finally:
                        with self.lock:self.tasks.pop(name,None);closed=self.closed
                        if not closed:on_finished()
            thread=threading.Thread(target=execute,name=f"CodeReceiver-{name}",daemon=True);self.tasks[name]=(thread,cancel)
            try:thread.start()
            except Exception:
                self.tasks.pop(name,None);raise
        return cancel
    def active(self,name=None):
        with self.lock:return name in self.tasks if name else bool(self.tasks)
    def cancel(self,name):
        with self.lock:
            task=self.tasks.get(name)
            if task:task[1].cancel()
    def cancel_all(self):
        with self.lock:
            for _,cancel in self.tasks.values():cancel.cancel()
    def close(self,timeout=3):
        with self.lock:
            self.closed=True;tasks=list(self.tasks.items())
            for _,(_,cancel) in tasks:cancel.cancel()
        deadline=time.monotonic()+timeout
        for name,(thread,_) in tasks:
            if thread is threading.current_thread():continue
            thread.join(max(0,deadline-time.monotonic()))
            if thread.is_alive():self.logger.warning("[SHUTDOWN] Hilo pendiente: %s",thread.name)
        return not any(thread.is_alive() for _,(thread,_) in tasks)
