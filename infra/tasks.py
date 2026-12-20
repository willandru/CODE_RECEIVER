import os,time,threading
class Cancellation:
    def __init__(self):self.event=threading.Event()
    def cancel(self):self.event.set()
    def reset(self):self.event.clear()
    def is_set(self):return self.event.is_set()
    def wait(self,seconds):return self.event.wait(seconds)
    def check(self):
        if self.is_set():raise InterruptedError("Operación cancelada")
class TaskManager:
    def __init__(self):self.lock=threading.RLock();self.tasks={}
    def start(self,name,function,on_result=lambda result:None,on_error=lambda error:None,on_status=lambda status:None,on_finished=lambda:None):
        with self.lock:
            if name in self.tasks:raise RuntimeError(f"Tarea activa: {name}")
            cancel=Cancellation()
            def execute():
                initialized=False
                try:
                    if os.name=="nt":
                        import pythoncom
                        pythoncom.CoInitialize();initialized=True
                    result=function(cancel,on_status);on_result(result)
                except Exception as error:on_error(str(error))
                finally:
                    if initialized:pythoncom.CoUninitialize()
                    with self.lock:self.tasks.pop(name,None)
                    on_finished()
            thread=threading.Thread(target=execute,name=f"CodeReceiver-{name}",daemon=True);self.tasks[name]=(thread,cancel);thread.start()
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
        self.cancel_all()
        with self.lock:threads=[thread for thread,_ in self.tasks.values()]
        deadline=time.monotonic()+timeout
        for thread in threads:thread.join(max(0,deadline-time.monotonic()))
        return not self.active()
