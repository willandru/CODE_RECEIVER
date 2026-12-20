import time,struct,threading
from contextlib import contextmanager
from pathlib import Path
from .common import normalize_text
class Clipboard:
    LOCK=threading.RLock()
    LOCAL=threading.local()
    RETRY_ERRORS={5,170,1418}
    def __init__(self):
        import win32clipboard,win32con,ctypes
        self.backend=win32clipboard;self.constants=win32con;self.user32=ctypes.windll.user32;self.lock=self.LOCK
    @staticmethod
    def error_code(error):
        code=getattr(error,"winerror",None)
        return code if code is not None else error.args[0] if error.args and isinstance(error.args[0],int) else None
    @contextmanager
    def opened(self):
        with self.lock:
            if getattr(self.LOCAL,"opened",False):raise RuntimeError("Sesión de portapapeles anidada")
            for attempt in range(30):
                try:self.backend.OpenClipboard();break
                except Exception as error:
                    if self.error_code(error) not in self.RETRY_ERRORS or attempt==29:raise
                    time.sleep(.02)
            self.LOCAL.opened=True
            try:yield self.backend
            finally:
                try:self.backend.CloseClipboard()
                finally:self.LOCAL.opened=False
    def sequence(self):return self.user32.GetClipboardSequenceNumber()
    def transact(self,operation):
        with self.lock:
            for attempt in range(6):
                try:
                    with self.opened() as clip:result=operation(clip)
                    return result
                except Exception as error:
                    if self.error_code(error) not in self.RETRY_ERRORS or attempt==5:raise
                    time.sleep(.025*(attempt+1))
    def read(self):
        def operation(clip):return clip.GetClipboardData(self.constants.CF_UNICODETEXT) if clip.IsClipboardFormatAvailable(self.constants.CF_UNICODETEXT) else ""
        return self.transact(operation)
    def write(self,text):
        text=str(text)
        def operation(clip):
            if clip.IsClipboardFormatAvailable(self.constants.CF_UNICODETEXT) and clip.GetClipboardData(self.constants.CF_UNICODETEXT)==text:return
            clip.EmptyClipboard();clip.SetClipboardText(text,self.constants.CF_UNICODETEXT)
        with self.lock:
            self.transact(operation)
            if self.read()!=text:raise RuntimeError("Error de integridad del portapapeles")
    def write_file(self,path):
        path=Path(path).resolve(strict=True);payload=struct.pack("<IiiII",20,0,0,0,1)+(str(path)+"\0\0").encode("utf-16le")
        def operation(clip):
            clip.EmptyClipboard();clip.SetClipboardData(self.constants.CF_HDROP,payload)
        self.transact(operation)
    def wait_change(self,sequence,timeout=1.5,cancel=None):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if cancel:cancel.check()
            if self.sequence()!=sequence:return True
            time.sleep(.015)
        return False
class SelectionScanner:
    def __init__(self,browser,clipboard):
        self.browser=browser;self.clipboard=clipboard;self.active=False;self.mode=None;self.sequence=clipboard.sequence();self.pressed=False;self.origin=None;self.dragged=False;self.last_text=None
    def start(self,mode):
        if mode not in ("transfer","receiver"):raise ValueError(f"Modo de selección inválido: {mode}")
        self.mode=mode;self.active=True;self.reset();return self.mode
    def stop(self):self.mode=None;self.active=False;self.reset()
    def reset(self):self.sequence=self.clipboard.sequence();self.reset_mouse();self.last_text=None
    def reset_mouse(self):self.pressed=False;self.origin=None;self.dragged=False
    def synchronize(self):self.sequence=self.clipboard.sequence();self.reset_mouse()
    def accept(self,text):
        if not text:return None
        text=normalize_text(text)
        if text==self.last_text:return None
        self.last_text=text;return text
    def poll(self,allow_clipboard=True):
        if not self.active:return None
        sequence=self.clipboard.sequence()
        if sequence!=self.sequence:
            if allow_clipboard:
                text=self.clipboard.read()
                if self.clipboard.sequence()!=sequence:return None
                self.sequence=sequence
                if text:self.reset_mouse();return {"type":"clipboard","mode":self.mode,"text":text}
            else:self.sequence=sequence
        if not self.browser.foreground():
            self.reset_mouse();return None
        pressed,position=self.browser.mouse_state()
        if pressed and not self.pressed:self.origin=position;self.dragged=False
        elif pressed and self.origin:
            distance=abs(position[0]-self.origin[0])+abs(position[1]-self.origin[1])
            if distance>=8:self.dragged=True
        elif not pressed and self.pressed:
            dragged=self.dragged;self.reset_mouse()
            if dragged:return {"type":"selection","mode":self.mode}
        self.pressed=pressed;return None
