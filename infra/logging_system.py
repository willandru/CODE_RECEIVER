import logging
import threading
from collections import deque
from datetime import datetime
from logging.handlers import RotatingFileHandler
class MemoryLogHandler(logging.Handler):
    def __init__(self,capacity=10000):
        super().__init__(logging.DEBUG);self.records=deque(maxlen=capacity);self.sequence=0;self.mutex=threading.RLock()
    def emit(self,record):
        try:
            message=self.format(record);module=getattr(record,"component",record.module).upper()
            with self.mutex:
                self.sequence+=1;self.records.append({"id":self.sequence,"time":datetime.fromtimestamp(record.created).strftime("%H:%M:%S.%f")[:-3],"level":record.levelname,"module":module,"thread":record.threadName,"message":message})
        except Exception:self.handleError(record)
    def snapshot(self):
        with self.mutex:return list(self.records)
    def clear(self):
        with self.mutex:self.records.clear()
class LogSystem:
    def __init__(self,directory):
        self.directory=directory/"logs";self.directory.mkdir(parents=True,exist_ok=True);self.logger=logging.getLogger("CodeReceiver");self.logger.setLevel(logging.DEBUG);self.logger.propagate=False;self.memory=MemoryLogHandler();self.memory.setFormatter(logging.Formatter("%(message)s"));self.logger.addHandler(self.memory)
        if not any(isinstance(handler,RotatingFileHandler) for handler in self.logger.handlers):
            handler=RotatingFileHandler(self.directory/"codereceiver.log",maxBytes=2097152,backupCount=3,encoding="utf-8");handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d [%(levelname)s] [%(module)s] [%(threadName)s] %(message)s",datefmt="%Y-%m-%d %H:%M:%S"));self.logger.addHandler(handler)
        self.logger.info("Sistema LOG inicializado")
    def event(self,component,message,level=logging.INFO):
        self.logger.log(level,message,extra={"component":component})
    def close(self):
        self.logger.info("Sistema LOG finalizado")
        for handler in list(self.logger.handlers):
            handler.flush()
        self.logger.removeHandler(self.memory);self.memory.close()
