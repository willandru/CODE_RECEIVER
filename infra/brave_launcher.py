import os,shutil,subprocess,time
from pathlib import Path
def find_brave():
    executable=shutil.which("brave.exe")
    if executable:return executable
    candidates=[]
    for variable in ("LOCALAPPDATA","PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMW6432"):
        root=os.environ.get(variable)
        if root:candidates.append(Path(root)/"BraveSoftware"/"Brave-Browser"/"Application"/"brave.exe")
    try:
        import winreg
        keys=[(winreg.HKEY_CURRENT_USER,r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\brave.exe"),(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\brave.exe"),(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths\brave.exe")]
        for root,key in keys:
            try:
                with winreg.OpenKey(root,key) as registry:
                    value,_=winreg.QueryValueEx(registry,None)
                    if value:candidates.insert(0,Path(value))
            except OSError:pass
    except ImportError:pass
    for candidate in candidates:
        if candidate.is_file():return str(candidate)
    raise FileNotFoundError("No se encontró Brave. Comprueba que esté instalado.")
def select_window(browser,windows):
    if not windows:return None
    foreground=browser.gui.GetForegroundWindow()
    for handle,title in windows:
        if handle==foreground:return handle
    if len(windows)==1:return windows[0][0]
    raise RuntimeError("Hay varias ventanas de Brave abiertas. Activa la ventana que deseas utilizar e inténtalo nuevamente.")
def ensure_brave(browser,url,cancel,report=lambda message:None):
    if browser.authorized():
        report("Recuperando ventana autorizada de Brave")
        browser.activate()
        browser.wait_foreground(cancel,8)
        return browser.handle
    windows=browser.windows()
    handle=select_window(browser,windows)
    if handle is None:
        executable=find_brave()
        report("Iniciando Brave y abriendo ChatGPT")
        subprocess.Popen([executable,"--new-window",url],close_fds=True)
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            cancel.check()
            windows=browser.windows()
            foreground=browser.gui.GetForegroundWindow()
            handle=next((item[0] for item in windows if item[0]==foreground),None)
            if handle is None and len(windows)==1:handle=windows[0][0]
            if handle is not None:break
            if cancel.wait(.2):cancel.check()
        if handle is None:raise RuntimeError("Brave no abrió una ventana dentro del tiempo esperado")
    report("Autorizando ventana de Brave para esta sesión")
    browser.authorize(handle)
    if not browser.activate():raise RuntimeError("No se pudo activar la ventana de Brave")
    browser.wait_foreground(cancel,8)
    return handle
