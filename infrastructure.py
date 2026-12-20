import os,re,time,json,hashlib,tempfile,threading,struct,stat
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
        self.configuration=Configuration();self.filesystem=FileSystem();self.project=Project(self.configuration,self.filesystem);self.protocol=BlockProtocol();self.clipboard=Clipboard();self.browser=Browser(self.clipboard);self.scanner=SelectionScanner(self.browser,self.clipboard);self.path_selection=PathSelection();self.tasks=TaskManager()
    def close(self):
        self.scanner.stop();self.tasks.cancel_all();self.tasks.close();self.browser.revoke()
