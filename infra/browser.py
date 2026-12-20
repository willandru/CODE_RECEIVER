
import time,threading
from pathlib import Path
from .common import normalize_text,normalize_chat_url
from .tasks import Cancellation
class Browser:
    COMPOSER_NAMES=("message chatgpt","ask anything","message input","chat input","mensaje a chatgpt","pregunta lo que quieras","pregúntame lo que quieras","escribe tu mensaje","escribe un mensaje","send a message","envía un mensaje","enviar un mensaje","¿en qué puedo ayudarte?","¿en qué estás pensando?")
    EXCLUDED_NAMES=("address and search","address bar","search tabs","search bookmarks","barra de direcciones","buscar pestañas","buscar marcadores","buscar chats","search chats","search conversations","buscar conversaciones","dirección y búsqueda")
    ADDRESS_NAMES=("address and search bar","address bar","barra de direcciones","dirección y búsqueda")
    EDITOR_KEY_DELAY=.035
    EDITOR_COPY_TIMEOUT=.85
    EDITOR_VERIFY_TIMEOUT=3.0
    EDITOR_STABILITY=.08
    EDITOR_VERIFY_INTERVAL=.12
    TAB_SETTLE=.20
    def __init__(self,clipboard):
        import win32gui,win32process,win32api,win32con,psutil
        self.gui=win32gui;self.process=win32process;self.api=win32api;self.constants=win32con;self.psutil=psutil;self.clipboard=clipboard;self.handle=None;self.lock=threading.RLock();self.local=threading.local()
    def is_brave(self,handle):
        try:return bool(handle) and self.psutil.Process(self.process.GetWindowThreadProcessId(handle)[1]).name().casefold()=="brave.exe"
        except Exception:return False
    def windows(self):
        result=[]
        def collect(handle,_):
            if self.gui.IsWindowVisible(handle) and self.is_brave(handle):
                title=self.gui.GetWindowText(handle)
                if title:result.append((handle,title))
        self.gui.EnumWindows(collect,None);return result
    def authorize(self,handle=None):
        handle=handle or self.gui.GetForegroundWindow()
        if not self.is_brave(handle):raise RuntimeError("No se ha seleccionado una ventana de Brave")
        with self.lock:self.handle=handle
        self.clear_composer();return handle
    def revoke(self):
        with self.lock:self.handle=None
        self.clear_composer()
    def authorized(self):return bool(self.handle and self.gui.IsWindow(self.handle) and self.is_brave(self.handle))
    def foreground(self):return self.authorized() and self.gui.GetForegroundWindow()==self.handle
    def restore_window(self,target):
        if not self.gui.IsIconic(target):return False
        try:
            placement=self.gui.GetWindowPlacement(target)
            show_command=placement[1]
        except Exception:show_command=None
        if show_command==self.constants.SW_SHOWMAXIMIZED:
            self.gui.ShowWindow(target,self.constants.SW_SHOWMAXIMIZED)
        else:
            self.gui.ShowWindow(target,self.constants.SW_RESTORE)
        return True
    def activate(self):
        if not self.authorized():
            if self.handle and not self.gui.IsWindow(self.handle):self.handle=None
            raise RuntimeError("La ventana autorizada de Brave ya no está disponible. Autoriza nuevamente una ventana.")
        if self.foreground():return True
        target=self.handle
        current_thread=self.api.GetCurrentThreadId()
        target_thread,target_pid=self.process.GetWindowThreadProcessId(target)
        foreground=self.gui.GetForegroundWindow()
        foreground_thread=0
        if foreground and self.gui.IsWindow(foreground):
            foreground_thread=self.process.GetWindowThreadProcessId(foreground)[0]
        attached=[]
        try:
            self.restore_window(target)
            if hasattr(self.gui,"AllowSetForegroundWindow"):
                try:self.gui.AllowSetForegroundWindow(target_pid)
                except Exception:pass
            for thread_id in {target_thread,foreground_thread}:
                if thread_id and thread_id!=current_thread:
                    try:
                        if self.gui.AttachThreadInput(current_thread,thread_id,True):attached.append(thread_id)
                    except Exception:pass
            try:self.api.keybd_event(18,0,0,0)
            except Exception:pass
            try:
                self.gui.BringWindowToTop(target)
                self.gui.SetActiveWindow(target)
                self.gui.SetForegroundWindow(target)
            except Exception:pass
            finally:
                try:self.api.keybd_event(18,0,self.constants.KEYEVENTF_KEYUP,0)
                except Exception:pass
        finally:
            for thread_id in reversed(attached):
                try:self.gui.AttachThreadInput(current_thread,thread_id,False)
                except Exception:pass
        if self.foreground():return True
        for _ in range(5):
            time.sleep(.10)
            if self.foreground():return True
            try:
                self.restore_window(target)
                self.gui.BringWindowToTop(target)
                self.gui.SetForegroundWindow(target)
            except Exception:pass
        return self.foreground()
    def wait_foreground(self,cancel,timeout=5):
        deadline=time.monotonic()+timeout;attempted=False;last_attempt=0
        while time.monotonic()<deadline:
            cancel.check()
            if not self.authorized():raise RuntimeError("Autorización de Brave inexistente o expirada")
            if self.foreground():return True
            if not attempted or time.monotonic()-last_attempt>.65:
                attempted=True;last_attempt=time.monotonic()
                try:self.activate()
                except Exception:pass
            if cancel.wait(.035):cancel.check()
        raise RuntimeError("No se pudo recuperar el foco de Brave. Comprueba que la ventana autorizada siga abierta.")
    def navigation_wait(self,cancel,seconds=.15,timeout=2):
        if cancel.wait(seconds):cancel.check()
        self.wait_foreground(cancel,timeout)
    def guard(self,cancel):
        cancel.check()
        if not self.authorized():raise RuntimeError("Autorización de Brave inexistente o expirada")
        if not self.foreground():
            if not self.activate():raise RuntimeError("Brave perdió el foco")
        if not self.foreground():raise RuntimeError("Brave perdió el foco")
    def clear_composer(self):
        self.local.composer=None;self.local.composer_handle=None;self.local.conversation=None
    def automation(self):
        from pywinauto.uia_defines import IUIA
        return IUIA().iuia
    def window(self):
        from pywinauto import Desktop
        return Desktop(backend="uia").window(handle=self.handle).wrapper_object()
    def element_value(self,element,attribute,default=""):
        try:
            value=getattr(element,attribute);return value if value is not None else default
        except Exception:return default
    def identity(self,element):return " ".join(str(self.element_value(element,name)) for name in ("CurrentName","CurrentAutomationId","CurrentClassName","CurrentHelpText","CurrentAriaRole")).casefold()
    def explicit_composer(self,element):
        identity=self.identity(element);return "prompt-textarea" in identity or "prosemirror" in identity or any(name in identity for name in self.COMPOSER_NAMES)
    def focused_element(self):return self.automation().GetFocusedElement()
    def same_element(self,first,second):
        try:return bool(self.automation().CompareElements(first,second))
        except Exception:
            try:return tuple(first.GetRuntimeId())==tuple(second.GetRuntimeId())
            except Exception:return False
    def descendant_or_same(self,element,target):
        if element is None or target is None:return False
        automation=self.automation();current=element
        for _ in range(16):
            if current is None:return False
            if self.same_element(current,target):return True
            try:current=automation.RawViewWalker.GetParentElement(current)
            except Exception:return False
        return False
    def keys(self,cancel,*keys):
        self.guard(cancel);pressed=[]
        try:
            for key in keys:self.api.keybd_event(key,0,0,0);pressed.append(key)
        finally:
            for key in reversed(pressed):self.api.keybd_event(key,0,self.constants.KEYEVENTF_KEYUP,0)
    def copy_selection(self,cancel,timeout=.65):
        self.guard(cancel);sequence=self.clipboard.sequence();self.keys(cancel,17,67);deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.guard(cancel)
            if self.clipboard.sequence()!=sequence:return normalize_text(self.clipboard.read())
            time.sleep(.015)
        return None
    def browser_chrome_element(self,element):
        walker=self.automation().RawViewWalker;current=element
        for _ in range(32):
            if current is None:return False
            if self.element_value(current,"CurrentControlType",0)==50030:return False
            if self.element_value(current,"CurrentNativeWindowHandle",0)==self.handle:return True
            try:current=walker.GetParentElement(current)
            except Exception:return False
        return False
    def address_value(self,cancel):
        self.guard(cancel);window=self.window()
        for wrapper in window.descendants(control_type="Edit"):
            cancel.check();element=wrapper.element_info.element
            if not any(name in self.identity(element) for name in self.ADDRESS_NAMES):continue
            if not self.browser_chrome_element(element):continue
            try:return str(wrapper.iface_value.CurrentValue or "").strip()
            except Exception:continue
        return None
    def current_url(self,cancel):
        self.wait_foreground(cancel,2);self.keys(cancel,17,76);self.navigation_wait(cancel,.075)
        try:
            focused=self.focused_element()
            if not self.browser_chrome_element(focused) or not any(name in self.identity(focused) for name in self.ADDRESS_NAMES):
                raise RuntimeError("No se confirmó el foco de la barra de direcciones")
            text=self.copy_selection(cancel,1.0)
            if text is not None:return str(text).strip()
            value=self.address_value(cancel)
            return value
        finally:
            if self.foreground():self.keys(cancel,27)
    def conversation_matches(self,current,target):
        try:
            first=normalize_chat_url(current);second=normalize_chat_url(target)
            if not first or not second:return False
            return first.rsplit("/c/",1)[-1]==second.rsplit("/c/",1)[-1]
        except Exception:return False
    def tab_selected(self,wrapper):
        try:return bool(wrapper.iface_selection_item.CurrentIsSelected)
        except Exception:return False
    def browser_tabs(self,cancel):
        self.guard(cancel);window=self.window();groups={}
        for wrapper in window.descendants(control_type="TabItem"):
            cancel.check();element=wrapper.element_info.element
            try:
                if not self.browser_chrome_element(element):continue
                parent=wrapper.parent();identity=tuple(parent.element_info.element.GetRuntimeId());groups.setdefault(identity,[]).append(wrapper)
            except Exception:continue
        candidates=[]
        for tabs in groups.values():
            selected=[tab for tab in tabs if self.tab_selected(tab)]
            if len(selected)==1:candidates.append((tabs,selected[0]))
        if len(candidates)!=1:raise RuntimeError("No se pudo identificar inequívocamente la barra de pestañas de Brave")
        return candidates[0]
    def select_tab(self,wrapper,cancel):
        self.wait_foreground(cancel,2)
        if self.tab_selected(wrapper):return
        try:wrapper.iface_selection_item.Select()
        except Exception:
            self.guard(cancel)
            rect=wrapper.rectangle()
            if rect.width()<4 or rect.height()<4:raise RuntimeError("Pestaña inaccesible")
            wrapper.click_input()
        self.navigation_wait(cancel,self.TAB_SETTLE);deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            cancel.check()
            if self.tab_selected(wrapper):
                self.wait_foreground(cancel,2);return
            if cancel.wait(.05):cancel.check()
        raise RuntimeError("No se pudo confirmar la selección de la pestaña")
    def confirmed_url(self,cancel):
        for _ in range(3):
            cancel.check();current=self.current_url(cancel)
            if current is not None:return current
            self.navigation_wait(cancel,.12)
        raise RuntimeError("No se pudo verificar la URL de la pestaña")
    def locate_conversation(self,target,cancel,report):
        current=self.confirmed_url(cancel)
        if self.conversation_matches(current,target):
            report("Conversación localizada en la pestaña activa");return True
        tabs,original=self.browser_tabs(cancel);report(f"Buscando conversación entre {len(tabs)} pestañas")
        original_element=original.element_info.element;identifiers={tuple(tab.element_info.element.GetRuntimeId()) for tab in tabs}
        for index,tab in enumerate(tabs,1):
            cancel.check()
            if self.same_element(tab.element_info.element,original_element):continue
            self.select_tab(tab,cancel);current=self.confirmed_url(cancel)
            if self.conversation_matches(current,target):
                report(f"Conversación localizada en la pestaña {index}/{len(tabs)}");return True
        current_tabs,_=self.browser_tabs(cancel)
        if {tuple(tab.element_info.element.GetRuntimeId()) for tab in current_tabs}!=identifiers:raise RuntimeError("Las pestañas cambiaron durante la búsqueda; transferencia detenida")
        self.select_tab(original,cancel);report("La conversación no está abierta en esta ventana");return False
    def open_conversation(self,url,cancel,report=lambda message:None):
        target=normalize_chat_url(url)
        if not target:raise ValueError("Configura la URL de la conversación de ChatGPT")
        self.clear_composer();self.activate();self.wait_foreground(cancel)
        if self.locate_conversation(target,cancel,report):
            self.local.conversation=target;return target
        report("Abriendo conversación en una pestaña nueva");self.keys(cancel,17,84);self.navigation_wait(cancel,.25);self.keys(cancel,17,76);self.navigation_wait(cancel,.075)
        focused=self.focused_element()
        if not self.browser_chrome_element(focused) or not any(name in self.identity(focused) for name in self.ADDRESS_NAMES):raise RuntimeError("No se confirmó la barra de direcciones de la nueva pestaña")
        self.clipboard.write(target);self.keys(cancel,17,86);self.navigation_wait(cancel,.10);self.keys(cancel,13);self.navigation_wait(cancel,.40);deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            cancel.check();self.wait_foreground(cancel,2)
            if self.conversation_matches(self.address_value(cancel),target):
                self.local.conversation=target;report("Conversación localizada");return target
            if cancel.wait(.25):cancel.check()
        if self.conversation_matches(self.confirmed_url(cancel),target):
            self.local.conversation=target;report("Conversación localizada");return target
        raise RuntimeError("No se pudo abrir la conversación configurada")
    def candidate_score(self,wrapper,window_rect,focused):
        try:
            info=wrapper.element_info;element=info.element;identity=self.identity(element);control=info.control_type
            if self.element_value(element,"CurrentIsOffscreen",False) or not self.element_value(element,"CurrentIsEnabled",True):return None
            if any(name in identity for name in self.EXCLUDED_NAMES) or "search" in identity or "buscar" in identity:return None
            explicit=self.explicit_composer(element);rect=wrapper.rectangle();width=rect.width();height=rect.height()
            if width<65 or height<12:return None
            if rect.right<=window_rect.left or rect.left>=window_rect.right or rect.bottom<=window_rect.top or rect.top>=window_rect.bottom:return None
            if control not in ("Edit","Document","Group","Pane","Custom"):return None
            if control!="Edit" and not explicit:return None
            if not explicit:
                if width<160 or rect.top<window_rect.top+window_rect.height()*.3:return None
                if rect.left+width/2<window_rect.left+window_rect.width()*.25:return None
            score=250 if explicit else 0
            if "prompt-textarea" in identity:score+=200
            if "prosemirror" in identity:score+=120
            if control=="Edit":score+=60
            if self.element_value(element,"CurrentIsKeyboardFocusable",False):score+=35
            if focused is not None and self.same_element(focused,element):score+=45
            score+=int(max(0,(rect.top-window_rect.top)/max(1,window_rect.height()))*30)+min(25,width//25)
            return {"score":score,"wrapper":wrapper,"element":element,"explicit":explicit,"name":info.name or info.automation_id or control}
        except Exception:return None
    def find_composer(self,cancel):
        self.guard(cancel);window=self.window();bounds=window.rectangle();focused=self.focused_element();candidates=[];edits=window.descendants(control_type="Edit")
        for wrapper in edits:
            cancel.check();candidate=self.candidate_score(wrapper,bounds,focused)
            if candidate:candidates.append(candidate)
        if not any(item["explicit"] for item in candidates):
            for control_type in ("Document","Group","Custom"):
                for wrapper in window.descendants(control_type=control_type):
                    cancel.check()
                    if not self.explicit_composer(wrapper.element_info.element):continue
                    candidate=self.candidate_score(wrapper,bounds,focused)
                    if candidate:candidates.append(candidate)
                if any(item["explicit"] for item in candidates):break
        self.guard(cancel);candidates.sort(key=lambda item:item["score"],reverse=True)
        if not candidates:raise RuntimeError("Brave no expone un editor de mensajes accesible")
        best=candidates[0]
        if not best["explicit"]:
            if best["score"]<110:raise RuntimeError("No fue posible identificar el editor con suficiente certeza")
            if len(candidates)>1 and best["score"]-candidates[1]["score"]<20:raise RuntimeError("Se encontraron varios editores posibles")
        return best
    def focus_matches(self,target):
        try:return self.descendant_or_same(self.focused_element(),target)
        except Exception:return False
    def focus_composer(self,cancel,report=lambda message:None,timeout=12,url=None):
        self.local.composer=None;self.local.composer_handle=None;self.activate();self.wait_foreground(cancel)
        if url:self.open_conversation(url,cancel,report)
        if not getattr(self.local,"conversation",None):
            current=self.confirmed_url(cancel)
            try:self.local.conversation=normalize_chat_url(current)
            except ValueError:raise RuntimeError("La pestaña activa no es una conversación de ChatGPT")
            if not self.local.conversation:raise RuntimeError("No se confirmó una conversación activa de ChatGPT")
        self.navigation_wait(cancel,.15);deadline=time.monotonic()+timeout;last_error=""
        while time.monotonic()<deadline:
            cancel.check();self.wait_foreground(cancel,2)
            try:
                focused=self.focused_element()
                if self.explicit_composer(focused):candidate={"element":focused,"wrapper":None}
                else:candidate=self.find_composer(cancel)
                target=candidate["element"];wrapper=candidate["wrapper"]
                if not self.focus_matches(target) and wrapper is not None:
                    try:wrapper.set_focus()
                    except Exception:pass
                    self.navigation_wait(cancel,.08)
                if not self.focus_matches(target) and wrapper is not None:
                    self.guard(cancel);wrapper.click_input();self.navigation_wait(cancel,.10)
                self.guard(cancel)
                if not self.focus_matches(target):raise RuntimeError("Se localizó el editor, pero Brave no le asignó el foco")
                self.local.composer=target;self.local.composer_handle=self.handle;report("Editor de ChatGPT enfocado");return target
            except InterruptedError:raise
            except Exception as error:
                last_error=str(error)
                if cancel.wait(.15):cancel.check()
        raise RuntimeError(last_error or "No se pudo localizar automáticamente el editor de ChatGPT")
    def composer(self,cancel):
        self.guard(cancel);target=getattr(self.local,"composer",None)
        if target is None or getattr(self.local,"composer_handle",None)!=self.handle:raise RuntimeError("El editor de ChatGPT no ha sido inicializado")
        if not self.focus_matches(target):raise RuntimeError("El editor de ChatGPT perdió el foco durante la transferencia")
        return target
    def editor_keys(self,cancel,*keys):self.composer(cancel);self.keys(cancel,*keys)
    def editor_wait(self,cancel,seconds):
        if cancel.wait(seconds):cancel.check()
        self.composer(cancel)
    def editor_end(self,cancel):
        self.editor_keys(cancel,39);self.editor_wait(cancel,self.EDITOR_KEY_DELAY);self.editor_keys(cancel,17,35);self.editor_wait(cancel,self.EDITOR_KEY_DELAY)
    def read_composer(self,cancel):
        self.composer(cancel);self.editor_keys(cancel,17,65);self.editor_wait(cancel,self.EDITOR_KEY_DELAY)
        try:
            sequence=self.clipboard.sequence();self.editor_keys(cancel,17,67);deadline=time.monotonic()+self.EDITOR_COPY_TIMEOUT
            while time.monotonic()<deadline:
                self.composer(cancel);current=self.clipboard.sequence()
                if current!=sequence:
                    self.editor_wait(cancel,self.EDITOR_STABILITY);before=self.clipboard.sequence();text=self.clipboard.read();after=self.clipboard.sequence()
                    if before==after:return normalize_text(text)
                self.editor_wait(cancel,.015)
            return ""
        finally:self.editor_end(cancel)
    def verify_composer(self,expected,cancel,timeout=None):
        deadline=time.monotonic()+(self.EDITOR_VERIFY_TIMEOUT if timeout is None else timeout);actual=""
        while True:
            self.composer(cancel);actual=self.read_composer(cancel)
            if actual==expected:return True,actual
            if time.monotonic()>=deadline:return False,actual
            self.editor_wait(cancel,self.EDITOR_VERIFY_INTERVAL)
    def insertion_diagnostic(self,previous,part,actual):
        expected=previous+part
        if actual==previous:return "El bloque nuevo no fue insertado"
        if previous and actual==part:return "El bloque nuevo reemplazó el contenido anterior"
        if not actual:return "Editor vacío o lectura no confirmada; posible conversión en adjunto"
        if expected.startswith(actual):return "Inserción incompleta o contenido truncado"
        if previous and actual.startswith(previous):return "Contenido anterior conservado; bloque nuevo alterado"
        if previous and actual.endswith(part):return "Bloque nuevo presente; contenido anterior perdido o alterado"
        if len(actual)<len(expected):return "Pérdida de contenido o lectura parcial"
        if len(actual)>len(expected):return "Contenido adicional o duplicado"
        return "Contenido modificado durante la inserción"
    def insertion_error(self,index,total,previous,part,actual):
        expected=previous+part;difference=next((position for position,(first,second) in enumerate(zip(expected,actual)) if first!=second),min(len(expected),len(actual)));reason=self.insertion_diagnostic(previous,part,actual)
        return RuntimeError(f"Bloque {index}/{total} no verificado · anteriores {len(previous)} caracteres · bloque nuevo {len(part)} · esperados {len(expected)} · observados {len(actual)} · primera diferencia {difference} · diagnóstico: {reason}")
    def paste_text(self,parts,cancel,report=lambda message:None,interval=.15):
        self.composer(cancel)
        if self.read_composer(cancel):raise RuntimeError("El cuadro de mensaje debe estar vacío")
        parts=[normalize_text(str(part)) for part in parts];expected="";total=len(parts)
        for index,part in enumerate(parts,1):
            self.composer(cancel);previous=expected
            if previous:
                valid,actual=self.verify_composer(previous,cancel)
                if not valid:raise RuntimeError(f"Contenido alterado antes del bloque {index}/{total} · esperados {len(previous)} caracteres · observados {len(actual)}. Transferencia detenida sin insertar otro bloque.")
            self.editor_end(cancel);self.clipboard.write(part);self.editor_wait(cancel,self.EDITOR_KEY_DELAY);self.editor_keys(cancel,17,86);self.editor_wait(cancel,max(.15,interval));expected=previous+part
            verified,actual=self.verify_composer(expected,cancel)
            if not verified:
                report(f"Bloques confirmados: {index-1}/{total}");raise self.insertion_error(index,total,previous,part,actual)
            report(f"Bloque {index}/{total} verificado")
        if total:
            verified,actual=self.verify_composer(expected,cancel)
            if not verified:raise RuntimeError(f"Verificación final fallida · esperados {len(expected)} caracteres · observados {len(actual)}")
        self.editor_end(cancel);return len(expected)
    def paste_file(self,path,cancel,report=lambda message:None,timeout=8):
        path=Path(path).resolve(strict=True);self.composer(cancel)
        if self.read_composer(cancel):raise RuntimeError("El cuadro de mensaje debe estar vacío")
        self.clipboard.write_file(path);self.editor_keys(cancel,17,86);deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.guard(cancel)
            if any(path.name.casefold() in (element.element_info.name or "").casefold() for element in self.window().descendants()):
                report(f"Adjunto detectado: {path.name}");return str(path)
            if cancel.wait(.4):cancel.check()
        raise RuntimeError(f"No se confirmó el adjunto: {path}")
    def diagnostics(self):
        if not self.authorized():return "Brave no autorizado"
        result=[f"Ventana: {self.gui.GetWindowText(self.handle)}",f"Ventana activa: {self.foreground()}"]
        try:
            window=self.window();bounds=window.rectangle();focused=self.focused_element();result.append(f"Foco: {self.identity(focused)}")
            if self.foreground():
                try:
                    tabs,selected=self.browser_tabs(Cancellation());result.append(f"Pestañas detectadas: {len(tabs)}");result.append(f"Pestaña activa: {selected.element_info.name}")
                except Exception as error:result.append(f"Pestañas: {error}")
            for wrapper in window.descendants(control_type="Edit"):
                candidate=self.candidate_score(wrapper,bounds,focused)
                if candidate:result.append(f"Editor posible: {candidate['name']} · puntuación {candidate['score']}")
        except Exception as error:result.append(str(error))
        return "\n".join(result)
    def mouse_state(self):return bool(self.api.GetAsyncKeyState(1)&0x8000),self.gui.GetCursorPos()
