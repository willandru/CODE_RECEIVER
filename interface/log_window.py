from PySide6.QtCore import Qt,QTimer,QPoint,QEvent,QRect
from PySide6.QtGui import QColor,QPainter,QFont,QFontMetrics,QTextLayout,QTextOption
from PySide6.QtWidgets import QWidget
class LogWindow(QWidget):
    COLORS={"DEBUG":"#666666","INFO":"#303030","WARNING":"#805400","ERROR":"#b71c1c","CRITICAL":"#a00000"}
    MAX_LINES=12
    GAP=6
    PADDING=4
    SPACING=4
    def __init__(self,system,toolbar):
        flags=Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None,flags);self.system=system;self.toolbar=toolbar;self.records=[];self.rows=[];self.signature=None;self.enabled=True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True);self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True);self.setFont(QFont("Segoe UI",10))
        self.timer=QTimer(self);self.timer.setInterval(150);self.timer.timeout.connect(self.refresh);self.toolbar.installEventFilter(self);self.timer.start()
    def eventFilter(self,watched,event):
        if watched is self.toolbar and event.type() in (QEvent.Type.Move,QEvent.Type.Resize,QEvent.Type.Show,QEvent.Type.Hide):
            QTimer.singleShot(0,self.refresh)
        return super().eventFilter(watched,event)
    def create_layout(self,text,width):
        layout=QTextLayout(text,self.font());option=QTextOption();option.setAlignment(Qt.AlignmentFlag.AlignLeft);option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere);layout.setTextOption(option);layout.beginLayout();height=0
        while True:
            line=layout.createLine()
            if not line.isValid():break
            line.setLineWidth(width);line.setPosition(QPoint(0,int(height)));height+=line.height()
        layout.endLayout();return layout,int(height+0.99)
    def reposition(self):
        screen=self.toolbar.screen()
        if not screen:return
        origin=self.toolbar.mapToGlobal(QPoint(0,0));width=self.toolbar.width();metrics=QFontMetrics(self.font());available=max(0,origin.y()-screen.availableGeometry().top()-self.GAP);limit=min(available,self.MAX_LINES*(metrics.lineSpacing()+self.SPACING)+self.PADDING*2);rows=[];height=self.PADDING*2
        for record in reversed(self.records):
            message=" ".join(record["message"].split());text=f"{record['time'][:8]} · {message}";layout,row_height=self.create_layout(text,max(1,width-self.PADDING*2));row_height+=self.SPACING
            if height+row_height>limit:
                if not rows and limit>height:rows.append((record["level"],layout,limit-height));height=limit
                break
            rows.append((record["level"],layout,row_height));height+=row_height
        self.rows=list(reversed(rows));height=min(height,limit);self.setGeometry(origin.x(),origin.y()-height-self.GAP,width,max(1,height))
    def refresh(self):
        if not self.enabled or not self.toolbar.isVisible():
            if self.isVisible():self.hide()
            return
        records=self.system.memory.snapshot()[-self.MAX_LINES:];signature=(self.toolbar.width(),tuple(record["id"] for record in records));changed=signature!=self.signature
        if changed:self.signature=signature;self.records=records
        self.reposition()
        if changed:self.update()
        if not self.isVisible():self.show();self.raise_()
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.TextAntialiasing,True);y=self.PADDING
        for level,layout,height in self.rows:
            painter.save();painter.setClipRect(QRect(self.PADDING,y,max(1,self.width()-self.PADDING*2),height));painter.setPen(QColor(self.COLORS.get(level,"#303030")));layout.draw(painter,QPoint(self.PADDING,y));painter.restore();y+=height
        painter.end()
    def toggle(self):
        self.enabled=not self.enabled;self.refresh()
    def shutdown(self):
        self.enabled=False;self.timer.stop();self.toolbar.removeEventFilter(self);self.hide();self.close()
