import os
from pathlib import Path
from PySide6.QtCore import Qt,Signal,QPoint
from PySide6.QtGui import QColor,QPainter,QBrush,QIcon,QPixmap
from PySide6.QtWidgets import QWidget,QFrame,QLabel,QPushButton,QTreeWidget,QTreeWidgetItem,QHBoxLayout,QVBoxLayout,QHeaderView,QMenu,QSizePolicy,QStyle,QApplication
class Theme:
    WIDTH=330
    BACKGROUND="#22252b"
    SURFACE="#191c21"
    CONTROL="#2c3139"
    HOVER="#373e49"
    BORDER="#383e47"
    TEXT="#dce0e7"
    MUTED="#919aa8"
    GREEN="#70cfa0"
    BLUE="#86b1ee"
    ORANGE="#dcb17a"
    RED="#e1757e"
    YELLOW="#e6c75a"
    SELECTED="#35465e"
    STYLESHEET="""
    QWidget{background:#22252b;color:#dce0e7;font-family:'Segoe UI';font-size:11px;}
    QFrame#FloatingBar,QFrame#FloatingPanel{background:#22252b;border:1px solid #383e47;border-radius:7px;}
    QLabel{background:transparent;}
    QLabel#PanelTitle{font-weight:600;font-size:12px;}
    QLabel#Muted{color:#919aa8;font-size:10px;}
    QPushButton{background:transparent;border:1px solid transparent;border-radius:4px;padding:5px 6px;min-height:18px;}
    QPushButton:hover{background:#373e49;}
    QPushButton:pressed,QPushButton:checked{background:#35465e;}
    QPushButton:disabled{color:#606772;}
    QPushButton#Primary{background:#344963;border:1px solid #435d7e;color:#dceaff;}
    QPushButton#Primary:hover{background:#415d7d;}
    QLineEdit,QPlainTextEdit,QComboBox,QTreeWidget{background:#191c21;border:1px solid #383e47;border-radius:4px;padding:4px;selection-background-color:#35465e;selection-color:#edf3ff;}
    QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus{border:1px solid #6485af;}
    QComboBox::drop-down{border:0;width:16px;}
    QComboBox QAbstractItemView{background:#252930;border:1px solid #414854;selection-background-color:#35465e;}
    QTreeWidget{outline:0;border:0;padding:2px;}
    QTreeWidget::item{min-height:22px;border-radius:3px;}
    QTreeWidget::item:hover{background:#303640;}
    QTreeWidget::item:selected{background:#35465e;}
    QHeaderView::section{background:#22252b;border:0;border-bottom:1px solid #383e47;padding:5px;color:#919aa8;}
    QScrollBar:vertical{background:#22252b;width:7px;margin:0;}
    QScrollBar::handle:vertical{background:#454c58;min-height:22px;border-radius:3px;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}
    QScrollBar:horizontal{background:#22252b;height:7px;}
    QScrollBar::handle:horizontal{background:#454c58;min-width:22px;border-radius:3px;}
    QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{width:0;}
    QMenu{background:#282c34;border:1px solid #414853;padding:4px;border-radius:5px;}
    QMenu::item{padding:6px 18px;}
    QMenu::item:selected{background:#35465e;}
    QMenu::separator{height:1px;background:#383e47;margin:4px;}
    QToolTip{background:#30353e;color:#e0e5ec;border:1px solid #454c58;padding:5px;}
    """
class Widgets:
    @staticmethod
    def button(text,callback=None,tooltip="",primary=False,checkable=False):
        button=QPushButton(text);button.setCheckable(checkable)
        if tooltip:button.setToolTip(tooltip)
        if primary:button.setObjectName("Primary")
        if callback:button.clicked.connect(lambda checked=False:callback())
        return button
    @staticmethod
    def label(text="",muted=False,flexible=False):
        label=QLabel(text)
        if muted:label.setObjectName("Muted")
        if flexible:label.setMinimumWidth(0);label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        return label
    @staticmethod
    def horizontal(*widgets,spacing=5):
        layout=QHBoxLayout();layout.setContentsMargins(0,0,0,0);layout.setSpacing(spacing)
        for widget in widgets:
            if widget is None:layout.addStretch()
            elif isinstance(widget,QWidget):layout.addWidget(widget)
            else:layout.addLayout(widget)
        return layout
    @staticmethod
    def vertical(*widgets,spacing=6,margins=0):
        layout=QVBoxLayout();layout.setContentsMargins(margins,margins,margins,margins);layout.setSpacing(spacing)
        for widget in widgets:
            if widget is None:layout.addStretch()
            elif isinstance(widget,QWidget):layout.addWidget(widget)
            else:layout.addLayout(widget)
        return layout
    @staticmethod
    def line():
        line=QFrame();line.setFixedHeight(1);line.setStyleSheet(f"background:{Theme.BORDER};border:none;");return line
    @staticmethod
    def field(placeholder="",value=""):
        from PySide6.QtWidgets import QLineEdit
        field=QLineEdit(str(value));field.setPlaceholderText(placeholder);field.setMinimumWidth(0);field.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);return field
    @staticmethod
    def status_color(status):
        return {"existing":Theme.GREEN,"new":Theme.ORANGE,"saved":Theme.BLUE,"unchanged":Theme.MUTED,"missing":Theme.RED,"invalid":Theme.RED,"error":Theme.RED,"success":Theme.GREEN,"warning":Theme.ORANGE,"busy":Theme.BLUE}.get(status,Theme.MUTED)
    @staticmethod
    def color_icon(color):
        pixmap=QPixmap(16,16);pixmap.fill(Qt.GlobalColor.transparent);painter=QPainter(pixmap);painter.setRenderHint(QPainter.RenderHint.Antialiasing);painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(color));painter.drawEllipse(2,2,12,12);painter.end();return QIcon(pixmap)
    @staticmethod
    def fit_menu(menu,width=Theme.WIDTH):
        menu.ensurePolished();metrics=menu.fontMetrics()
        for action in menu.actions():
            if action.isSeparator():continue
            text=action.text();maximum=width-56;shortened=metrics.elidedText(text,Qt.TextElideMode.ElideRight,maximum)
            if shortened!=text:
                if not action.toolTip():action.setToolTip(text)
                action.setText(shortened)
        menu.setMaximumWidth(width);menu.setToolTipsVisible(True);menu.adjustSize()
class ModeButton(QPushButton):
    leftClicked=Signal()
    rightClicked=Signal()
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.leftClicked.emit();event.accept();return
        if event.button()==Qt.MouseButton.RightButton:self.rightClicked.emit();event.accept();return
        super().mousePressEvent(event)
class FloatingWindow(QFrame):
    def __init__(self,name,width=Theme.WIDTH,height=None):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName(name);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True);self.setFixedWidth(width)
        if height:self.setFixedHeight(height)
    def closeEvent(self,event):self.hide();event.ignore()
class ProjectSelector(QPushButton):
    request=Signal(str,object)
    def __init__(self):
        super().__init__();self.projects=[];self.active="";self.project_name="";self.color=Theme.MUTED;self.message="";self.popup=None;self.expanded="";self.rows={};self.setFixedSize(28,28);self.setIcon(Widgets.color_icon(self.color));self.clicked.connect(self.open_menu);self.setToolTip("Seleccionar proyecto")
    def configure(self,configuration):
        self.projects=list(configuration.get("projects",[]));self.active=configuration.get("active_project","");self.project_name=configuration.get("project_name","");self.color=configuration.get("project_color",Theme.MUTED) if self.active else Theme.MUTED;self.setIcon(Widgets.color_icon(self.color));self.refresh_tooltip()
        if self.popup and self.popup.isVisible():self.refresh_rows()
    def set_status(self,message,level):self.message=str(message);self.refresh_tooltip()
    def refresh_tooltip(self):self.setToolTip((self.project_name or "Seleccionar proyecto")+("\n"+self.message if self.message else ""))
    def position_popup(self):
        if not self.popup:return
        self.popup.layout().activate();self.popup.adjustSize();point=self.mapToGlobal(QPoint(0,0));screen=QApplication.screenAt(point) or QApplication.primaryScreen()
        if screen:
            area=screen.availableGeometry();x=max(area.left(),min(point.x(),area.right()-self.popup.width()+1));y=point.y()-self.popup.height()-5
            if y<area.top():y=point.y()+self.height()+5
            y=max(area.top(),min(y,area.bottom()-self.popup.height()+1));self.popup.move(x,y)
        else:self.popup.move(point.x(),point.y()-self.popup.height()-5)
    def refresh_rows(self):
        for identifier,(button,actions,name) in self.rows.items():
            button.setText(name+("  ✓" if identifier==self.active else ""));button.setChecked(identifier==self.expanded);actions.setVisible(identifier==self.expanded)
        self.position_popup()
    def expand_project(self,identifier):
        self.expanded="" if self.expanded==identifier else identifier;self.refresh_rows()
        if identifier!=self.active:self.request.emit("project_select",identifier)
    def execute_action(self,action,identifier=None):
        if self.popup:self.popup.hide()
        self.request.emit(action,identifier)
    def open_menu(self):
        if self.popup:
            if self.popup.isVisible():self.popup.hide();return
            self.popup.deleteLater();self.popup=None
        self.expanded="";self.rows={};self.popup=QFrame(self,Qt.WindowType.Popup|Qt.WindowType.FramelessWindowHint);self.popup.setObjectName("ProjectPopup");self.popup.setFixedWidth(215);self.popup.setStyleSheet("QFrame#ProjectPopup{background:#282c34;border:1px solid #414853;border-radius:5px;}QPushButton{border:none;border-radius:3px;padding:4px 7px;min-height:18px;}QPushButton:hover{background:#373e49;}QPushButton:checked{background:#35465e;}")
        layout=QVBoxLayout(self.popup);layout.setContentsMargins(5,5,5,5);layout.setSpacing(2)
        for project in self.projects:
            identifier=project["id"];name=project.get("project_name") or Path(project["root"]).name;button=Widgets.button(name,lambda key=identifier:self.expand_project(key),project.get("root",""),checkable=True);button.setIcon(Widgets.color_icon(project.get("project_color",Theme.MUTED)));button.setStyleSheet("text-align:left;");layout.addWidget(button)
            actions=QWidget(self.popup);action_layout=QVBoxLayout(actions);action_layout.setContentsMargins(24,0,0,0);action_layout.setSpacing(1)
            edit=Widgets.button("Editar",lambda key=identifier:self.execute_action("project_edit",key));edit.setStyleSheet("text-align:left;color:#919aa8;");remove=Widgets.button("Eliminar",lambda key=identifier:self.execute_action("project_remove",key));remove.setStyleSheet("QPushButton{text-align:left;color:#919aa8;}QPushButton:hover{color:#e1757e;background:#373e49;}");action_layout.addWidget(edit);action_layout.addWidget(remove);layout.addWidget(actions);actions.hide();self.rows[identifier]=(button,actions,name)
        if self.projects:layout.addWidget(Widgets.line())
        new=Widgets.button("+",lambda:self.execute_action("project_new"),"Nuevo proyecto");new.setStyleSheet("font-size:16px;color:#919aa8;padding:1px;");layout.addWidget(new);self.refresh_rows();self.popup.show();self.position_popup()
class Toolbar(FloatingWindow):
    request=Signal(str,object)
    panel_requested=Signal(str)
    QUICK_MESSAGES=("Hola","Buenos días","Buenas tardes","Buenas noches","¿Cómo estás?","Muchas gracias","Continuemos.","Tengo una pregunta.")
    def __init__(self):
        super().__init__("FloatingBar",Theme.WIDTH,40);self.buttons={};self.active_panel=None;self.transfer_active=False;self.receiver_active=False;self.build_mode="build";self.project=ProjectSelector();self.project.request.connect(self.request.emit);layout=QHBoxLayout(self);layout.setContentsMargins(5,3,5,3);layout.setSpacing(2);layout.addWidget(self.project);separator=QFrame();separator.setFixedSize(1,20);separator.setStyleSheet(f"background:{Theme.BORDER};border:none;");layout.addWidget(separator)
        self.quick_menu=QMenu(self)
        for message in self.QUICK_MESSAGES:
            action=self.quick_menu.addAction(message)
            action.triggered.connect(lambda checked=False,value=message:self.request.emit("quick_message",value))
        Widgets.fit_menu(self.quick_menu)
        self.quick_button=Widgets.button("☁",tooltip="Mensajes rápidos para ChatGPT");self.quick_button.setFixedSize(29,28);self.quick_button.setMenu(self.quick_menu);self.quick_button.setStyleSheet("QPushButton{font-size:17px;padding:2px;}QPushButton::menu-indicator{image:none;width:0px;}");layout.addWidget(self.quick_button)
        for name,label,tooltip in [("transfer","↑ Transfer","Activar o detener transferencia"),("receiver","↓ Receive","Activar o detener recepción"),("build","BUILD","Clic izquierdo: compilar · Clic derecho: configurar"),("versions","◷","Versiones"),("settings","⚙","Configuración")]:
            if name in ("transfer","receiver"):
                button=ModeButton(label);button.setToolTip(tooltip);button.leftClicked.connect(lambda key=name:self.request.emit("transfer_toggle" if key=="transfer" else "receive_toggle",not (self.transfer_active if key=="transfer" else self.receiver_active)));button.rightClicked.connect(lambda key=name:self.panel_requested.emit(key))
            elif name=="build":
                button=ModeButton(label);button.setToolTip(tooltip);button.leftClicked.connect(lambda:self.request.emit("build_start",None));button.rightClicked.connect(lambda:self.panel_requested.emit("build"))
            else:button=Widgets.button(label,lambda key=name:self.panel_requested.emit(key),tooltip,checkable=True)
            self.buttons[name]=button;layout.addWidget(button)
        layout.addStretch();self.terminal_button=Widgets.button(">_",lambda:self.request.emit("terminal_open",None),"Abrir PowerShell en el directorio del proyecto");self.terminal_button.setFixedSize(27,26);self.terminal_button.setStyleSheet("QPushButton{font-family:Consolas;font-weight:600;}");self.close_button=Widgets.button("×",lambda:self.request.emit("quit",None),"Cerrar CodeReceiver");self.close_button.setFixedSize(24,26);self.close_button.setStyleSheet("QPushButton:hover{background:#633b42;color:#ffffff;}");layout.addWidget(self.terminal_button);layout.addWidget(self.close_button);self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.customContextMenuRequested.connect(self.context_menu);self.refresh_modes()
    def context_menu(self,position):
        menu=QMenu(self);close=menu.addAction("Salir de CodeReceiver");Widgets.fit_menu(menu)
        if menu.exec(self.mapToGlobal(position))==close:self.request.emit("quit",None)
    def refresh_modes(self):
        transfer=self.buttons["transfer"];receiver=self.buttons["receiver"];transfer.setStyleSheet(f"color:{Theme.YELLOW};font-weight:600;" if self.transfer_active else "");receiver.setStyleSheet(f"color:{Theme.BLUE};font-weight:600;" if self.receiver_active else "");transfer.setToolTip("TRANSFER ON · Clic izquierdo para detener · Clic derecho para abrir panel" if self.transfer_active else "TRANSFER OFF · Clic izquierdo para activar · Clic derecho para abrir panel");receiver.setToolTip("RECEIVE ON · Clic izquierdo para detener · Clic derecho para abrir panel" if self.receiver_active else "RECEIVE OFF · Clic izquierdo para activar · Clic derecho para abrir panel")
        build=self.buttons["build"];run=self.build_mode=="build_run";build.setText("B & R" if run else "BUILD");build.setToolTip("BUILD & RUN · Clic izquierdo: compilar y ejecutar · Clic derecho: configurar" if run else "BUILD · Clic izquierdo: compilar · Clic derecho: configurar")
    def set_transfer_active(self,active):self.transfer_active=bool(active);self.refresh_modes()
    def set_receiver_active(self,active):self.receiver_active=bool(active);self.refresh_modes()
    def set_panel(self,name):
        self.active_panel=name
        for key,button in self.buttons.items():
            if key not in ("transfer","receiver"):button.setChecked(key==name)
    def configure(self,configuration):
        self.project.configure(configuration);self.build_mode=configuration.get("build_mode","build");self.refresh_modes()
    def set_status(self,message,level="success"):self.project.set_status(message,level)
    def set_locked(self,locked):self.project.setEnabled(not locked);self.quick_button.setEnabled(not locked)
    def set_receiver_active_legacy(self,active):self.set_receiver_active(active)
class FloatingPanel(FloatingWindow):
    request=Signal(str,object)
    closed=Signal()
    def __init__(self,title,height=None):
        super().__init__("FloatingPanel",Theme.WIDTH,height);self.layout=QVBoxLayout(self);self.layout.setContentsMargins(9,8,9,9);self.layout.setSpacing(7);self.title=Widgets.label(title,flexible=True);self.title.setObjectName("PanelTitle");self.close_button=Widgets.button("×",self.dismiss,"Cerrar");self.close_button.setFixedWidth(24);self.header=Widgets.horizontal(self.title,self.close_button);self.header.setStretch(0,1);self.layout.addLayout(self.header);self.status=Widgets.label("",True,True);self.status.setWordWrap(True);self.status.hide()
    def dismiss(self):self.hide();self.closed.emit()
    def add_status(self):self.layout.addWidget(self.status)
    def set_status(self,message,level=""):
        self.status.setText(str(message));self.status.setToolTip(str(message));self.status.setStyleSheet(f"color:{Widgets.status_color(level)};font-size:10px;");self.status.setVisible(bool(message))
    def emit(self,action,payload=None):self.request.emit(action,payload)
class FileStatusList(QTreeWidget):
    def __init__(self):
        super().__init__();self.setMinimumWidth(0);self.setColumnCount(2);self.setHeaderLabels(["Archivo","Estado"]);self.setRootIsDecorated(False);self.setUniformRowHeights(True);self.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.header().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
    def populate(self,items):
        self.setUpdatesEnabled(False)
        try:
            self.clear()
            for entry in items:
                name=entry.get("name","");status=entry.get("status","");item=QTreeWidgetItem([name,entry.get("message",status)]);color=QBrush(QColor(Widgets.status_color(status)));item.setForeground(0,color);item.setForeground(1,color);item.setToolTip(0,entry.get("path",name));item.setData(0,Qt.ItemDataRole.UserRole,name);self.addTopLevelItem(item)
        finally:self.setUpdatesEnabled(True)
class TransferFileList(QTreeWidget):
    remove_requested=Signal(str)
    def __init__(self):
        super().__init__();self.entries=[];self.locked=False;self.setMinimumWidth(0);self.setColumnCount(2);self.setHeaderHidden(True);self.setRootIsDecorated(False);self.setUniformRowHeights(True);self.setMouseTracking(True);self.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.header().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);self.setColumnWidth(1,25);self.setStyleSheet("QTreeWidget{background:#191c21;border:1px solid #383e47;border-radius:4px;padding:4px;}");self.file_icon=self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon);self.itemClicked.connect(self.remove_item);self.itemEntered.connect(lambda item,column:self.viewport().setCursor(Qt.CursorShape.ArrowCursor if self.locked else Qt.CursorShape.PointingHandCursor))
    def populate(self,items):
        self.entries=list(items);self.setUpdatesEnabled(False)
        try:
            self.clear()
            for entry in items:
                name=entry.get("name","");status=entry.get("status","");item=QTreeWidgetItem([name,"×"]);item.setIcon(0,self.file_icon);item.setData(0,Qt.ItemDataRole.UserRole,name);item.setForeground(0,QBrush(QColor(Widgets.status_color(status))));item.setForeground(1,QBrush(QColor(Theme.MUTED)));item.setTextAlignment(1,Qt.AlignmentFlag.AlignCenter);item.setToolTip(0,f"{entry.get('message','')}\n{entry.get('path',name)}\nClic para eliminar");self.addTopLevelItem(item)
        finally:self.setUpdatesEnabled(True)
    def remove_item(self,item,column):
        if not self.locked:self.remove_requested.emit(item.data(0,Qt.ItemDataRole.UserRole))
    def set_locked(self,locked):self.locked=locked;self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
