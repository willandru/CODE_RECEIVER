from PySide6.QtCore import QObject,QTimer,Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget,QFrame,QLabel,QVBoxLayout,QHBoxLayout
class Notifications(QObject):
    DURATION=3000
    WIDTH=360
    COLORS={"success":"#42D392","update":"#42D392","create":"#F5A64A","received":"#65A7FF","missing":"#F07178","error":"#F07178","warning":"#F5A64A","ambiguous":"#E1C45B","info":"#65A7FF","busy":"#86B1EE"}
    BG="#151F2D"
    TEXT="#E8EEF7"
    MUTED="#91A0B4"
    def __init__(self,parent=None):
        super().__init__(parent)
        self.window=None
        self.timer=None
        self.generation=0
        self.closed=False
    def show(self,title,message="",kind="info",duration=None):
        if self.closed:return
        self.close()
        self.generation+=1
        generation=self.generation
        color=self.COLORS.get(str(kind).lower(),self.COLORS["info"])
        window=QWidget(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.window=window
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        window.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
        window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose,True)
        window.setObjectName("CodeReceiverNotification")
        window.setFixedWidth(self.WIDTH)
        window.setStyleSheet(f"QWidget#CodeReceiverNotification{{background:{self.BG};border:1px solid {color};border-radius:9px;}}")
        outer=QHBoxLayout(window)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        indicator=QFrame()
        indicator.setFixedWidth(5)
        indicator.setStyleSheet(f"background:{color};border:none;border-top-left-radius:8px;border-bottom-left-radius:8px;")
        outer.addWidget(indicator)
        content=QVBoxLayout()
        content.setContentsMargins(13,11,13,11)
        content.setSpacing(5)
        brand=QLabel("CODERECEIVER")
        brand.setStyleSheet(f"color:{self.MUTED};font-size:9px;font-weight:600;border:none;")
        heading=QLabel(str(title))
        heading.setWordWrap(True)
        heading.setStyleSheet(f"color:{color};font-size:12px;font-weight:700;border:none;")
        description=QLabel(str(message))
        description.setWordWrap(True)
        description.setStyleSheet(f"color:{self.TEXT};font-size:10px;border:none;")
        content.addWidget(brand)
        content.addWidget(heading)
        if message:content.addWidget(description)
        outer.addLayout(content,1)
        window.adjustSize()
        self.position(window)
        window.show()
        window.raise_()
        timer=QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda:self.close(generation))
        self.timer=timer
        timer.start(max(500,int(duration if duration is not None else self.DURATION)))
    def position(self,window):
        screen=QGuiApplication.primaryScreen()
        if screen is None:return
        area=screen.availableGeometry()
        x=area.right()-window.width()-18
        y=area.bottom()-window.height()-90
        window.move(max(area.left(),x),max(area.top(),y))
    def success(self,title,message="",duration=None):self.show(title,message,"success",duration)
    def update(self,title,message="",duration=None):self.show(title,message,"update",duration)
    def created(self,title,message="",duration=None):self.show(title,message,"create",duration)
    def received(self,title,message="",duration=None):self.show(title,message,"received",duration)
    def warning(self,title,message="",duration=None):self.show(title,message,"warning",duration)
    def error(self,title,message="",duration=None):self.show(title,message,"error",duration)
    def info(self,title,message="",duration=None):self.show(title,message,"info",duration)
    def busy(self,title,message="",duration=None):self.show(title,message,"busy",duration)
    def close(self,generation=None):
        if generation is not None and generation!=self.generation:return
        if self.timer is not None:
            self.timer.stop()
            self.timer.deleteLater()
            self.timer=None
        if self.window is not None:
            window=self.window
            self.window=None
            window.close()
            window.deleteLater()
    def shutdown(self):
        if self.closed:return
        self.closed=True
        self.generation+=1
        self.close()