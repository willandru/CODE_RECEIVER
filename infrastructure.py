
import os,re,time,json,hashlib,tempfile,threading,struct,stat,logging
from pathlib import Path
from dataclasses import dataclass
from contextlib import contextmanager
from urllib.parse import urlsplit
from infra.common import DATA_DIRECTORY,hash_bytes,normalize_text,atomic_write,read_json,write_json,normalize_path,normalize_chat_url,is_link,safe_path
from infra.configuration import Configuration
from infra.filesystem import FileSystem
from infra.project import ProjectLanguageDetector,Project
from infra.protocol import PathSelection,FileBlock,BlockProtocol
from infra.clipboard import Clipboard,SelectionScanner
from infra.browser import Browser
from infra.tasks import Cancellation,TaskManager
class Infrastructure:
    def __init__(self):
        if os.name!="nt":raise RuntimeError("CodeReceiver requiere Windows")
        self.configuration=Configuration();self.filesystem=FileSystem();self.project=Project(self.configuration,self.filesystem);self.protocol=BlockProtocol();self.clipboard=Clipboard();self.browser=Browser(self.clipboard);self.scanner=SelectionScanner(self.browser,self.clipboard);self.path_selection=PathSelection();self.tasks=TaskManager();self.closed=False;self.logger=logging.getLogger("CodeReceiver")
    def close(self):
        if self.closed:return True
        self.closed=True;success=True
        for name,function in (("Scanner",self.scanner.stop),("Cancelacion",self.tasks.cancel_all),("Browser",self.browser.revoke),("TaskManager",self.tasks.close)):
            try:
                self.logger.info("[SHUTDOWN] Cerrando %s",name);result=function()
                if result is False:success=False;self.logger.warning("[SHUTDOWN] %s pendiente",name)
                else:self.logger.info("[SHUTDOWN] %s cerrado",name)
            except Exception:
                success=False;self.logger.exception("[SHUTDOWN] Error cerrando %s",name)
        return success
