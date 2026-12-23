
from PySide6.QtCore import Qt,QTimer,QPoint,QEvent,QRect,Signal
from PySide6.QtGui import QColor,QPainter,QFont,QFontMetrics,QTextLayout,QTextOption,QPen
from PySide6.QtWidgets import QWidget,QToolButton
class CopyIcon(QToolButton):
    def __init__(self):
        super().__init__();self.setWindowFlags(Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True);self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground,True);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True);self.setAutoFillBackground(False);self.setFixedSize(16,16);self.setFocusPolicy(Qt.FocusPolicy.NoFocus);self.setCursor(Qt.CursorShape.PointingHandCursor);self.setToolTip("Copiar LOG");self.setStyleSheet("background:transparent;border:none;padding:0;margin:0;")
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing,True);pen=QPen(QColor("#000000"));pen.setWidthF(1.2);painter.setPen(pen);painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(2,2,10,2);painter.drawLine(2,2,2,10);painter.drawLine(10,2,10,5);painter.drawLine(2,10,5,10);painter.drawRect(5,5,8,8);painter.end()
class LogWindow(QWidget):
    copy_requested=Signal()
    COLORS={"DEBUG":"#666666","INFO":"#303030","WARNING":"#805400","ERROR":"#b71c1c","CRITICAL":"#a00000"}
    MAX_LINES=12
    GAP=5
    PADDING=4
    SPACING=4
    ICON_SIZE=16
    def __init__(self,system,toolbar):
        flags=Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None,flags);self.system=system;self.toolbar=toolbar;self.records=[];self.rows=[];self.signature=None;self.enabled=True
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True);self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True);self.setFont(QFont("Segoe UI",10))
        self.copy_button=CopyIcon();self.copy_button.clicked.connect(lambda checked=False:self.copy_requested.emit())
        self.timer=QTimer(self);self.timer.setInterval(150);self.timer.timeout.connect(self.refresh);self.toolbar.installEventFilter(self);self.timer.start()
    def eventFilter(self,watched,event):
        if watched is self.toolbar and event.type() in (QEvent.Type.Move,QEvent.Type.Resize,QEvent.Type.Show,QEvent.Type.Hide):QTimer.singleShot(0,self.refresh)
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
        origin=self.toolbar.mapToGlobal(QPoint(0,0));width=self.toolbar.width();button_y=origin.y()-self.ICON_SIZE-2;log_bottom=button_y-self.GAP;metrics=QFontMetrics(self.font());available=max(0,log_bottom-screen.availableGeometry().top());limit=min(available,self.MAX_LINES*(metrics.lineSpacing()+self.SPACING)+self.PADDING*2);rows=[];height=self.PADDING*2
        for record in reversed(self.records):
            message=" ".join(record["message"].split());text=f"{record['time'][:8]} · {message}";layout,row_height=self.create_layout(text,max(1,width-self.PADDING*2));row_height+=self.SPACING
            if height+row_height>limit:
                if not rows and limit>height:rows.append((record["level"],layout,limit-height));height=limit
                break
            rows.append((record["level"],layout,row_height));height+=row_height
        self.rows=list(reversed(rows));height=min(height,limit);self.setGeometry(origin.x(),log_bottom-height,width,max(1,height));self.copy_button.move(origin.x()+width-self.ICON_SIZE-5,button_y)
    def refresh(self):
        if not self.enabled or not self.toolbar.isVisible():
            self.hide();self.copy_button.hide();return
        records=self.system.memory.snapshot()[-self.MAX_LINES:];signature=(self.toolbar.width(),tuple(record["id"] for record in records));changed=signature!=self.signature
        if changed:self.signature=signature;self.records=records
        self.reposition()
        if changed:self.update()
        if not self.isVisible():self.show()
        if records:
            if not self.copy_button.isVisible():self.copy_button.show()
            self.copy_button.raise_()
        else:self.copy_button.hide()
        self.raise_()
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.TextAntialiasing,True);y=self.PADDING
        for level,layout,height in self.rows:
            painter.save();painter.setClipRect(QRect(self.PADDING,y,max(1,self.width()-self.PADDING*2),height));painter.setPen(QColor(self.COLORS.get(level,"#303030")));layout.draw(painter,QPoint(self.PADDING,y));painter.restore();y+=height
        painter.end()
    def toggle(self):
        self.enabled=not self.enabled;self.refresh()
    def shutdown(self):
        self.enabled=False;self.timer.stop();self.toolbar.removeEventFilter(self);self.copy_button.hide();self.copy_button.close();self.hide();self.close()
