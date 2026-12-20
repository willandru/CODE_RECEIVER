import json
from pathlib import Path
from PySide6.QtCore import Qt,QObject,Signal,QPointF,QRectF
from PySide6.QtGui import QColor,QPainter,QPen,QBrush,QFont,QGuiApplication,QIcon,QPixmap
from PySide6.QtWidgets import QApplication,QWidget,QFrame,QLabel,QPushButton,QComboBox,QLineEdit,QPlainTextEdit,QTreeWidget,QTreeWidgetItem,QVBoxLayout,QHBoxLayout,QFormLayout,QHeaderView,QFileDialog,QMessageBox,QInputDialog,QMenu,QDialog,QToolTip,QStyle,QSizePolicy
from notifications import Notifications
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
        if event.button()==Qt.MouseButton.LeftButton:
            self.leftClicked.emit();event.accept();return
        if event.button()==Qt.MouseButton.RightButton:
            self.rightClicked.emit();event.accept();return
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
        super().__init__();self.projects=[];self.active="";self.project_name="";self.color=Theme.MUTED;self.message="";self.setFixedSize(28,28);self.setIcon(Widgets.color_icon(self.color));self.clicked.connect(self.open_menu);self.setToolTip("Seleccionar proyecto")
    def configure(self,configuration):
        self.projects=list(configuration.get("projects",[]));self.active=configuration.get("active_project","");self.project_name=configuration.get("project_name","");self.color=configuration.get("project_color",Theme.MUTED) if self.active else Theme.MUTED;self.setIcon(Widgets.color_icon(self.color));self.refresh_tooltip()
    def set_status(self,message,level):self.message=str(message);self.refresh_tooltip()
    def refresh_tooltip(self):self.setToolTip((self.project_name or "Seleccionar proyecto")+("\n"+self.message if self.message else ""))
    def open_menu(self):
        menu=QMenu(self);actions={}
        for project in self.projects:
            identifier=project["id"];name=project.get("project_name") or Path(project["root"]).name;action=menu.addAction(Widgets.color_icon(project.get("project_color",Theme.MUTED)),name+("  ✓" if identifier==self.active else ""));action.setToolTip(project.get("root",""));actions[action]=identifier
        if self.projects:menu.addSeparator()
        new=menu.addAction("+ Nuevo proyecto");edit=menu.addAction("Editar proyecto activo");edit.setEnabled(bool(self.active));Widgets.fit_menu(menu);point=self.mapToGlobal(self.rect().topLeft());point.setY(point.y()-menu.sizeHint().height()-5);selected=menu.exec(point)
        if selected in actions:self.request.emit("project_select",actions[selected])
        elif selected==new:self.request.emit("project_new",None)
        elif selected==edit:self.request.emit("project_edit",None)
class Toolbar(FloatingWindow):
    request=Signal(str,object)
    panel_requested=Signal(str)
    def __init__(self):
        super().__init__("FloatingBar",Theme.WIDTH,40);self.buttons={};self.active_panel=None;self.transfer_active=False;self.receiver_active=False;self.project=ProjectSelector();self.project.request.connect(self.request.emit);layout=QHBoxLayout(self);layout.setContentsMargins(5,3,5,3);layout.setSpacing(2);layout.addWidget(self.project);separator=QFrame();separator.setFixedSize(1,20);separator.setStyleSheet(f"background:{Theme.BORDER};border:none;");layout.addWidget(separator)
        for name,label,tooltip in [("transfer","↑ Transfer","Activar o detener transferencia"),("receiver","↓ Receive","Activar o detener recepción"),("build","BUILD","Compilar o ejecutar"),("versions","◷","Versiones"),("settings","⚙","Configuración")]:
            if name in ("transfer","receiver"):
                button=ModeButton(label);button.setToolTip(tooltip);button.leftClicked.connect(lambda key=name:self.request.emit("transfer_toggle" if key=="transfer" else "receive_toggle",not (self.transfer_active if key=="transfer" else self.receiver_active)));button.rightClicked.connect(lambda key=name:self.panel_requested.emit(key))
            else:button=Widgets.button(label,lambda key=name:self.panel_requested.emit(key),tooltip,checkable=True)
            self.buttons[name]=button;layout.addWidget(button)
        layout.addStretch();self.terminal_button=Widgets.button(">_",lambda:self.request.emit("terminal_open",None),"Abrir PowerShell en el directorio del proyecto");self.terminal_button.setFixedSize(27,26);self.terminal_button.setStyleSheet("QPushButton{font-family:Consolas;font-weight:600;}");self.close_button=Widgets.button("×",lambda:self.request.emit("quit",None),"Cerrar CodeReceiver");self.close_button.setFixedSize(24,26);self.close_button.setStyleSheet("QPushButton:hover{background:#633b42;color:#ffffff;}");layout.addWidget(self.terminal_button);layout.addWidget(self.close_button);self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.customContextMenuRequested.connect(self.context_menu);self.refresh_modes()
    def context_menu(self,position):
        menu=QMenu(self);close=menu.addAction("Salir de CodeReceiver");Widgets.fit_menu(menu)
        if menu.exec(self.mapToGlobal(position))==close:self.request.emit("quit",None)
    def refresh_modes(self):
        transfer=self.buttons["transfer"];receiver=self.buttons["receiver"];transfer.setStyleSheet(f"color:{Theme.YELLOW};font-weight:600;" if self.transfer_active else "");receiver.setStyleSheet(f"color:{Theme.BLUE};font-weight:600;" if self.receiver_active else "");transfer.setToolTip("TRANSFER ON · Clic izquierdo para detener · Clic derecho para abrir panel" if self.transfer_active else "TRANSFER OFF · Clic izquierdo para activar · Clic derecho para abrir panel");receiver.setToolTip("RECEIVE ON · Clic izquierdo para detener · Clic derecho para abrir panel" if self.receiver_active else "RECEIVE OFF · Clic izquierdo para activar · Clic derecho para abrir panel")
    def set_transfer_active(self,active):self.transfer_active=bool(active);self.refresh_modes()
    def set_receiver_active(self,active):self.receiver_active=bool(active);self.refresh_modes()
    def set_panel(self,name):
        self.active_panel=name
        for key,button in self.buttons.items():
            if key not in ("transfer","receiver"):button.setChecked(key==name)
    def configure(self,configuration):self.project.configure(configuration)
    def set_status(self,message,level="success"):self.project.set_status(message,level)
    def set_locked(self,locked):self.project.setEnabled(not locked)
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
class ProjectPanel(FloatingPanel):
    def __init__(self):
        super().__init__("Proyecto");self.root=Widgets.field("Directorio del proyecto");self.base=Widgets.field("Ruta relativa al proyecto",".");self.browse_button=Widgets.button("…",self.browse,"Examinar proyecto");self.browse_button.setFixedWidth(30);self.layout.addWidget(Widgets.label("Directorio",True));self.layout.addLayout(Widgets.horizontal(self.root,self.browse_button));self.layout.addWidget(Widgets.label("Base del código",True));self.layout.addWidget(self.base);self.load_button=Widgets.button("Abrir proyecto",self.load,primary=True);self.layout.addWidget(self.load_button);self.add_status()
    def browse(self):
        path=QFileDialog.getExistingDirectory(self,"Seleccionar proyecto",self.root.text())
        if path:self.root.setText(path)
    def load(self):self.emit("project_load",{"root":self.root.text().strip(),"base":self.base.text().strip() or "."})
    def configure(self,configuration):
        self.root.setText(str(configuration.get("root","")));self.base.setText(str(configuration.get("base",".")))
    def set_busy(self,busy):
        for widget in (self.root,self.base,self.browse_button,self.load_button):widget.setEnabled(not busy)
class TransferPanel(FloatingPanel):
    def __init__(self):
        super().__init__("Transfer",305);self.scanning=False;self.busy=False;self.countdown=False;self.entries=[];self.authorize=Widgets.button("Brave",lambda:self.emit("browser_authorize"));self.header.insertWidget(1,self.authorize);self.indicator=Widgets.label("● Pausado",True);self.header.insertWidget(2,self.indicator)
        self.files=TransferFileList();self.files.remove_requested.connect(lambda name:self.emit("transfer_remove",name));self.counter=Widgets.label("0 archivos",True,True);self.empty_label=Widgets.label("Selecciona o copia las rutas solicitadas",True,True);self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter);self.empty_label.setWordWrap(True);self.scan_button=Widgets.button("Detectar",self.toggle_scan);self.paste_button=Widgets.button("Pegar",lambda:self.emit("transfer_clipboard"));self.clear_button=Widgets.button("Limpiar",lambda:self.emit("transfer_clear"));self.copy_button=Widgets.button("Copiar código",lambda:self.emit("transfer_copy",self.get_paths()));self.retry_button=Widgets.button("Transferir",lambda:self.emit("transfer_start",self.get_paths()),primary=True);self.cancel_button=Widgets.button("Detener",lambda:self.emit("transfer_cancel"))
        self.layout.addWidget(self.files,1);self.layout.addWidget(self.empty_label);self.layout.addWidget(self.counter);self.layout.addLayout(Widgets.horizontal(self.scan_button,self.paste_button,None,self.clear_button));self.layout.addLayout(Widgets.horizontal(self.copy_button,None,self.retry_button,self.cancel_button));self.add_status();self.update_controls()
    def get_paths(self):return [entry["name"] for entry in self.entries]
    def toggle_scan(self):
        if not self.busy:self.emit("transfer_toggle",not self.scanning)
    def set_scanning(self,active):
        self.scanning=bool(active)
        if not active:self.countdown=False
        self.update_controls()
    def set_countdown(self,active):self.countdown=bool(active);self.update_controls()
    def set_files(self,items):self.entries=list(items);self.files.populate(items);self.update_controls()
    def set_authorized(self,authorized):
        self.authorize.setText("Brave ✓" if authorized else "Brave");self.authorize.setStyleSheet(f"color:{Theme.GREEN};" if authorized else "")
    def update_controls(self):
        count=len(self.entries);found=sum(entry.get("status")=="existing" for entry in self.entries);missing=count-found;self.counter.setText(f"{found} localizados"+(f" · {missing} no disponibles" if missing else ""));self.empty_label.setVisible(not count);ready=count>0 and not missing and not self.busy
        self.scan_button.setText("Pausar" if self.scanning else "Detectar");self.indicator.setText("● Transfiriendo" if self.busy else "● Preparado" if self.countdown else "● Detectando" if self.scanning else "● Pausado");self.indicator.setStyleSheet(f"color:{Theme.BLUE if self.busy else Theme.GREEN if self.scanning else Theme.MUTED};font-size:10px;")
        self.retry_button.setVisible(not self.scanning and not self.busy);self.retry_button.setEnabled(ready);self.copy_button.setEnabled(ready);self.cancel_button.setVisible(self.busy);self.clear_button.setEnabled(count>0 and not self.busy);self.paste_button.setEnabled(not self.busy);self.scan_button.setEnabled(not self.busy);self.authorize.setEnabled(not self.busy);self.files.set_locked(self.busy)
    def set_busy(self,busy):self.busy=bool(busy);self.update_controls()
class ReceiverPanel(FloatingPanel):
    def __init__(self):
        super().__init__("Receive",240);self.receiving=False;self.busy=False;self.entries=[];self.stage="off";self.target=None;self.authorize=Widgets.button("Brave",lambda:self.emit("browser_authorize"),"Autorizar Brave");self.header.insertWidget(1,self.authorize);self.indicator=Widgets.label("● OFF",True);self.header.insertWidget(2,self.indicator);self.files=FileStatusList();self.files.setHeaderHidden(True);self.files.setStyleSheet("QTreeWidget{background:#191c21;border:1px solid #383e47;border-radius:4px;padding:4px;}");self.target_label=Widgets.label("",True,True);self.target_label.setWordWrap(True);self.clear_button=Widgets.button("Limpiar",lambda:self.emit("receive_clear"));self.counter=Widgets.label("0 archivos",True)
        self.layout.addWidget(self.target_label);self.layout.addWidget(self.files,1);self.layout.addLayout(Widgets.horizontal(self.counter,None,self.clear_button));self.add_status();self.update_controls()
    def set_receiving(self,active):
        self.receiving=bool(active)
        if not active:self.stage="off";self.target=None
        elif self.stage=="off":self.stage="filename"
        self.update_controls()
    def set_stage(self,stage,target=None):
        self.stage=stage;self.target=target;self.update_controls()
    def set_authorized(self,authorized):
        self.authorize.setText("Brave ✓" if authorized else "Brave");self.authorize.setStyleSheet(f"color:{Theme.GREEN};" if authorized else "")
    def set_files(self,items,save_enabled=None):
        self.entries=list(items);self.files.populate(items);self.update_controls()
    def update_controls(self):
        self.indicator.setText("● ON" if self.receiving else "● OFF");self.indicator.setStyleSheet(f"color:{Theme.BLUE if self.receiving else Theme.MUTED};font-size:10px;")
        messages={"off":"Escaneo desactivado","filename":"Selecciona el nombre de un archivo .cpp, .hpp o .py","creating":"Creando archivo nuevo","waiting":"Esperando código en el portapapeles","saving":"Guardando código"};message=messages.get(self.stage,"")
        if self.target:message+=f"\n{self.target}"
        self.target_label.setText(message);self.target_label.setToolTip(message);self.target_label.setStyleSheet(f"color:{Theme.BLUE if self.stage=='saving' else Theme.GREEN if self.stage=='waiting' else Theme.MUTED};font-size:10px;");saved=sum(entry.get("status") in ("saved","unchanged") for entry in self.entries);self.counter.setText(f"{saved} guardados · {len(self.entries)} detectados");self.clear_button.setEnabled(bool(self.entries) and not self.busy);self.authorize.setEnabled(not self.busy)
    def set_busy(self,busy):self.busy=bool(busy);self.update_controls()
class BuildPanel(FloatingPanel):
    def __init__(self):
        super().__init__("BUILD",295);self.command=Widgets.label("",True,True);self.command.setWordWrap(True);self.output=QPlainTextEdit();self.output.setMinimumWidth(0);self.output.setReadOnly(True);self.output.setFont(QFont("Consolas",9));self.output.document().setMaximumBlockCount(5000);self.start_button=Widgets.button("BUILD",lambda:self.emit("build_start"),primary=True);self.cancel_button=Widgets.button("Detener",lambda:self.emit("build_cancel"));self.cancel_button.setEnabled(False);self.copy_button=Widgets.button("Copiar errores",lambda:self.emit("build_copy_errors"));self.copy_button.setEnabled(False);self.layout.addWidget(self.command);self.layout.addWidget(self.output,1);self.layout.addLayout(Widgets.horizontal(self.start_button,self.cancel_button,None,self.copy_button));self.add_status()
    def set_command(self,command):
        if isinstance(command,dict):command=" ".join([command.get("executable",""),*map(str,command.get("arguments",[]))])
        self.command.setText(str(command));self.command.setToolTip(str(command))
    def set_language(self,language):
        self.title.setText("BUILD" if language=="C++" else "Ejecutar");self.start_button.setText("BUILD" if language=="C++" else "Ejecutar")
    def set_output(self,text):self.output.setPlainText(str(text))
    def append_output(self,text):self.output.appendPlainText(str(text))
    def set_result(self,result):
        self.set_output(result.get("output",""));self.copy_button.setEnabled(bool(result.get("diagnostics")));self.set_status("Completado" if result.get("success") else f"Error · código {result.get('code')}","success" if result.get("success") else "error")
    def set_busy(self,busy):
        self.start_button.setEnabled(not busy);self.cancel_button.setEnabled(busy)
        if busy:self.copy_button.setEnabled(False)
class Timeline(QWidget):
    selected=Signal(str)
    def __init__(self):
        super().__init__();self.versions=[];self.index=-1;self.offset=0;self.capacity=15;self.setFixedHeight(36);self.setMouseTracking(True);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    def set_versions(self,versions,selected=None):
        self.versions=list(versions);self.index=next((index for index,version in enumerate(self.versions) if version["id"]==selected),len(self.versions)-1);self.ensure_visible();self.update()
    def identifier(self):return self.versions[self.index]["id"] if 0<=self.index<len(self.versions) else None
    def ensure_visible(self):
        if self.index<self.offset:self.offset=max(0,self.index)
        if self.index>=self.offset+self.capacity:self.offset=self.index-self.capacity+1
        self.offset=max(0,min(self.offset,max(0,len(self.versions)-self.capacity)))
    def select(self,index,notify=True):
        if not self.versions:return
        self.index=max(0,min(index,len(self.versions)-1));self.ensure_visible();self.update()
        if notify:self.selected.emit(self.identifier())
    def select_id(self,identifier,notify=True):
        for index,version in enumerate(self.versions):
            if version["id"]==identifier:self.select(index,notify);return
    def positions(self):
        count=len(self.versions[self.offset:self.offset+self.capacity]);left=13;right=self.width()-13
        if count==1:return [(self.offset,float(right))]
        return [(self.offset+index,left+(right-left)*index/max(1,count-1)) for index in range(count)]
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing);positions=self.positions();y=16
        if not positions:
            painter.setPen(QColor(Theme.MUTED));painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,"Sin versiones");return
        if len(positions)>1:
            painter.setPen(QPen(QColor("#515966"),1));painter.drawLine(QPointF(positions[0][1],y),QPointF(positions[-1][1],y))
        for index,x in positions:
            active=index==len(self.versions)-1;selected=index==self.index;color=Theme.BLUE if selected else Theme.GREEN if active else "#687383";painter.setPen(Qt.PenStyle.NoPen)
            if selected:painter.setBrush(QColor("#3d5069"));painter.drawEllipse(QPointF(x,y),7,7)
            painter.setBrush(QColor(color));painter.drawEllipse(QPointF(x,y),4,4)
        painter.setPen(QColor(Theme.MUTED))
        if self.offset>0:painter.drawText(1,20,"‹")
        if self.offset+self.capacity<len(self.versions):painter.drawText(self.width()-8,20,"›")
        painter.setFont(QFont("Segoe UI",8));painter.drawText(QRectF(0,24,self.width(),12),Qt.AlignmentFlag.AlignCenter,self.versions[self.index]["id"])
    def nearest(self,x):
        positions=self.positions();return min(positions,key=lambda pair:abs(pair[1]-x))[0] if positions else None
    def mousePressEvent(self,event):
        index=self.nearest(event.position().x())
        if index is not None:self.select(index)
    def mouseMoveEvent(self,event):
        index=self.nearest(event.position().x())
        if index is not None:
            version=self.versions[index];QToolTip.showText(event.globalPosition().toPoint(),f"{version['id']} · {version.get('created','')[:19]}\n{version.get('description','')}",self)
    def wheelEvent(self,event):
        delta=event.angleDelta().y() or event.angleDelta().x()
        if delta:self.select(self.index+(-1 if delta>0 else 1));event.accept()
    def keyPressEvent(self,event):
        key=event.key()
        if key==Qt.Key.Key_Left:self.select(self.index-1)
        elif key==Qt.Key.Key_Right:self.select(self.index+1)
        elif key==Qt.Key.Key_Home:self.select(0)
        elif key==Qt.Key.Key_End:self.select(len(self.versions)-1)
        else:super().keyPressEvent(event)
    def resizeEvent(self,event):self.capacity=max(3,min(28,self.width()//19));self.ensure_visible();super().resizeEvent(event)
class VersionTree(QTreeWidget):
    request=Signal(str,object)
    PATH_ROLE=Qt.ItemDataRole.UserRole
    KIND_ROLE=Qt.ItemDataRole.UserRole.value+1
    def __init__(self):
        super().__init__();self.entries={};self.items={};self.version=None;self.setMinimumWidth(0);self.setColumnCount(2);self.setHeaderHidden(True);self.setUniformRowHeights(True);self.setIndentation(15);self.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.header().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);self.setColumnWidth(1,28);self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.customContextMenuRequested.connect(self.menu);self.itemDoubleClicked.connect(self.double_click);self.folder_icon=self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon);self.file_icon=self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon);self.link_icon=self.style().standardIcon(QStyle.StandardPixmap.SP_FileLinkIcon)
    def expanded_paths(self):return {name for name,item in self.items.items() if item.isExpanded()}
    def populate(self,identifier,entries):
        expanded=self.expanded_paths();selected=self.currentItem();selected_name=selected.data(0,self.PATH_ROLE) if selected else None;self.version=identifier;self.entries=dict(entries);self.setUpdatesEnabled(False)
        try:
            self.clear();self.items={};complete=dict(entries)
            for name in list(complete):
                parts=name.split("/")
                for index in range(1,len(parts)):
                    parent="/".join(parts[:index])
                    if parent not in complete:complete[parent]={"kind":"dir","status":"","tracked":False}
            for name,entry in sorted(complete.items(),key=lambda pair:(pair[0].count("/"),pair[1].get("kind")!="dir",pair[0].casefold())):
                parent=name.rpartition("/")[0];kind=entry.get("kind","file");status=entry.get("status","");item=QTreeWidgetItem([name.rsplit("/",1)[-1],status]);item.setData(0,self.PATH_ROLE,name);item.setData(0,self.KIND_ROLE,kind);item.setToolTip(0,name+("\nExcluido del almacenamiento histórico" if not entry.get("tracked",False) else ""));item.setIcon(0,self.folder_icon if kind=="dir" else self.link_icon if kind=="link" else self.file_icon);color={"A":Theme.GREEN,"M":Theme.ORANGE,"D":Theme.RED,"R":Theme.BLUE}.get(status,Theme.TEXT if entry.get("tracked") else Theme.MUTED);item.setForeground(0,QBrush(QColor(Theme.RED if status=="D" else Theme.TEXT if entry.get("tracked") else Theme.MUTED)));item.setForeground(1,QBrush(QColor(color)))
                if status=="D":
                    font=item.font(0);font.setStrikeOut(True);item.setFont(0,font)
                if parent and parent in self.items:self.items[parent].addChild(item)
                else:self.addTopLevelItem(item)
                self.items[name]=item
                if kind=="dir" and (name in expanded or not expanded and name=="src"):item.setExpanded(True)
                if name==selected_name:self.setCurrentItem(item)
        finally:self.setUpdatesEnabled(True)
    def filter(self,query):
        query=query.strip().casefold();self.setUpdatesEnabled(False)
        try:
            for name,item in self.items.items():item.setHidden(bool(query) and query not in name.casefold())
            if query:
                for name,item in self.items.items():
                    if item.isHidden():continue
                    parent=item.parent()
                    while parent is not None:parent.setHidden(False);parent.setExpanded(True);parent=parent.parent()
        finally:self.setUpdatesEnabled(True)
    def payload(self,item):return {"id":self.version,"path":item.data(0,self.PATH_ROLE),"kind":item.data(0,self.KIND_ROLE)}
    def double_click(self,item,column):
        data=self.payload(item);entry=self.entries.get(data["path"],{})
        if data["kind"]=="file" and entry.get("tracked") and not entry.get("deleted"):self.request.emit("version_view",data)
    def menu(self,position):
        item=self.itemAt(position)
        if item is None:return
        data=self.payload(item);entry=self.entries.get(data["path"],{});menu=QMenu(self);actions={}
        if data["kind"]=="file":
            if entry.get("tracked") and not entry.get("deleted"):actions[menu.addAction("Ver contenido")]="version_view";actions[menu.addAction("Comparar con actual")]="version_compare"
            actions[menu.addAction("Historial del archivo")]="version_file_history"
            if entry.get("tracked"):actions[menu.addAction("Restaurar archivo")]="version_restore"
        elif data["kind"]=="dir":
            actions[menu.addAction("Expandir")]="expand";actions[menu.addAction("Contraer")]="collapse"
            if entry.get("tracked"):actions[menu.addAction("Restaurar carpeta")]="version_restore"
        menu.addSeparator();actions[menu.addAction("Copiar ruta")]="copy_path";Widgets.fit_menu(menu);action=actions.get(menu.exec(self.viewport().mapToGlobal(position)))
        if action=="expand":item.setExpanded(True)
        elif action=="collapse":item.setExpanded(False)
        elif action:self.request.emit(action,data)
class VersionsPanel(FloatingPanel):
    def __init__(self):
        super().__init__("Versiones",500);self.versions=[];self.selected=None;self.search=Widgets.field("Buscar archivo o carpeta…");self.search.hide();self.search.textChanged.connect(lambda query:self.tree.filter(query));self.search_button=Widgets.button("⌕",self.toggle_search);self.menu_button=Widgets.button("⋯",self.menu);self.search_button.setFixedWidth(26);self.menu_button.setFixedWidth(26);self.header.insertWidget(1,self.search_button);self.header.insertWidget(2,self.menu_button);self.date=Widgets.label("",True);self.version_label=Widgets.label("",True);self.description=Widgets.label("",True,True);self.description.setWordWrap(True);self.timeline=Timeline();self.timeline.selected.connect(self.select);self.tree=VersionTree();self.tree.request.connect(self.request.emit);self.counter=Widgets.label("0 archivos",True);self.current_button=Widgets.button("↦ Actual",self.go_current);self.layout.addLayout(Widgets.horizontal(self.date,None,self.version_label));self.layout.addWidget(self.timeline);self.layout.addWidget(self.description);self.layout.addWidget(self.search);self.layout.addWidget(Widgets.line());self.layout.addWidget(self.tree,1);self.layout.addWidget(Widgets.line());self.layout.addLayout(Widgets.horizontal(self.counter,None,self.current_button));self.add_status()
    def toggle_search(self):
        visible=not self.search.isVisible();self.search.setVisible(visible)
        if visible:self.search.setFocus(Qt.FocusReason.OtherFocusReason)
        else:self.search.clear()
    def set_project(self,name):self.title.setText(name or "Versiones");self.title.setToolTip(name or "Versiones")
    def set_history(self,versions,selected=None):
        self.versions=list(versions)
        if selected not in {version["id"] for version in self.versions}:selected=self.versions[-1]["id"] if self.versions else None
        self.selected=selected;self.timeline.set_versions(self.versions,selected);self.update_header();return selected
    def update_header(self):
        version=next((version for version in self.versions if version["id"]==self.selected),None)
        if not version:self.date.clear();self.version_label.clear();self.description.clear();return
        current=self.selected==self.versions[-1]["id"];self.date.setText(version.get("created","").replace("T"," · ")[:18]);self.version_label.setText(version["id"]+(" · Actual" if current else ""));self.version_label.setStyleSheet(f"color:{Theme.GREEN if current else Theme.BLUE};font-size:10px;");build=version.get("build");description=version.get("description","")
        if build is not None:description+=(" · BUILD ✓" if build.get("success") else " · BUILD ×")
        self.description.setText(description)
    def select(self,identifier):self.selected=identifier;self.update_header();self.emit("version_select",identifier)
    def set_tree(self,identifier,entries):
        if identifier!=self.selected:return
        self.tree.populate(identifier,entries)
        if self.search.text():self.tree.filter(self.search.text())
        files=sum(entry.get("kind")=="file" and not entry.get("deleted") for entry in entries.values());folders=sum(entry.get("kind")=="dir" and not entry.get("deleted") for entry in entries.values());self.counter.setText(f"{folders} carpetas · {files} archivos")
    def go_current(self):
        if self.versions:self.timeline.select_id(self.versions[-1]["id"])
    def menu(self):
        menu=QMenu(self);actions={}
        for text,action in [("Actualizar","versions_refresh"),("Nueva versión","version_create"),("Restaurar versión","version_restore"),("Almacenamiento","versions_storage")]:actions[menu.addAction(text)]=action
        menu.addSeparator();expand=menu.addAction("Expandir todo");collapse=menu.addAction("Contraer todo");Widgets.fit_menu(menu);selected=menu.exec(self.menu_button.mapToGlobal(self.menu_button.rect().bottomLeft()))
        if selected==expand:self.tree.expandAll()
        elif selected==collapse:self.tree.collapseAll()
        elif selected in actions:self.emit(actions[selected],{"id":self.selected,"path":None})
    def set_busy(self,busy):self.menu_button.setEnabled(not busy)
class SettingsPanel(FloatingPanel):
    def __init__(self):
        super().__init__("Configuración");self.chat_url=Widgets.field("https://chatgpt.com/c/...");self.project_name=Widgets.label("",True,True);self.project_name.setWordWrap(True);self.layout.addWidget(self.project_name);self.layout.addWidget(Widgets.label("Conversación de ChatGPT",True));self.layout.addWidget(self.chat_url);self.layout.addWidget(Widgets.line());self.build_dir=Widgets.field("build","build");self.build_configuration=QComboBox();self.build_configuration.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.build_configuration.setMinimumContentsLength(8);self.build_configuration.addItems(["Release","Debug","RelWithDebInfo","MinSizeRel"]);self.generator=Widgets.field("Automático");self.python_exe=Widgets.field("Intérprete automático");self.python_entry=Widgets.field("main.py","main.py");self.python_arguments=Widgets.field('["argumento"]',"[]");self.exclusions=QPlainTextEdit();self.exclusions.setMinimumWidth(0);self.exclusions.setMaximumHeight(75)
        self.cpp_fields=QWidget();cpp_form=QFormLayout(self.cpp_fields);cpp_form.setContentsMargins(0,0,0,0);cpp_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);cpp_form.addRow("BUILD",self.build_dir);cpp_form.addRow("Configuración",self.build_configuration);cpp_form.addRow("Generador CMake",self.generator)
        self.python_fields=QWidget();python_form=QFormLayout(self.python_fields);python_form.setContentsMargins(0,0,0,0);python_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);python_form.addRow("Intérprete",self.python_exe);python_form.addRow("Entrada",self.python_entry);python_form.addRow("Argumentos",self.python_arguments)
        self.layout.addWidget(self.cpp_fields);self.layout.addWidget(self.python_fields);self.layout.addWidget(Widgets.label("Exclusiones del versionado",True));self.layout.addWidget(self.exclusions);self.diagnostics_button=Widgets.button("Diagnóstico Brave",lambda:self.emit("browser_diagnostics"));self.exit_button=Widgets.button("Salir",lambda:self.emit("quit"));self.save_button=Widgets.button("Guardar",self.save,primary=True);self.layout.addLayout(Widgets.horizontal(self.exit_button,self.diagnostics_button,None,self.save_button));self.add_status()
    def configure(self,configuration):
        self.project_name.setText(configuration.get("project_name",""));self.chat_url.setText(configuration.get("chat_url",""));self.build_dir.setText(str(configuration.get("build_dir","build")));self.build_configuration.setCurrentText(configuration.get("cpp_build_configuration","Release"));self.generator.setText(configuration.get("cpp_cmake_generator",""));self.python_exe.setText(configuration.get("python_exe",""));self.python_entry.setText(configuration.get("python_entry","main.py"));self.python_arguments.setText(json.dumps(configuration.get("python_arguments",[]),ensure_ascii=False));self.exclusions.setPlainText("\n".join(configuration.get("exclude",[])));python=configuration.get("language")=="Python";self.cpp_fields.setVisible(not python);self.python_fields.setVisible(python)
    def save(self):
        try:
            arguments=json.loads(self.python_arguments.text() or "[]")
            if not isinstance(arguments,list) or not all(isinstance(argument,str) for argument in arguments):raise ValueError("Los argumentos deben ser una lista JSON de cadenas")
        except Exception as error:self.set_status(str(error),"error");return
        self.emit("settings_save",{"chat_url":self.chat_url.text().strip(),"build_dir":self.build_dir.text().strip() or "build","cpp_build_configuration":self.build_configuration.currentText(),"cpp_cmake_generator":self.generator.text().strip(),"python_exe":self.python_exe.text().strip(),"python_entry":self.python_entry.text().strip() or "main.py","python_arguments":arguments,"exclude":[line.strip() for line in self.exclusions.toPlainText().splitlines() if line.strip()]})
class TextDialog(QDialog):
    def __init__(self,title,text,parent=None):
        super().__init__(parent);self.setWindowTitle(title);self.resize(820,570);self.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowCloseButtonHint);self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose,True);self.editor=QPlainTextEdit(str(text));self.editor.setReadOnly(True);self.editor.setFont(QFont("Consolas",10));self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap);self.setLayout(Widgets.vertical(self.editor,Widgets.horizontal(None,Widgets.button("Copiar",lambda:QApplication.clipboard().setText(self.editor.toPlainText())),Widgets.button("Cerrar",self.close)),margins=9))
class Interface(QObject):
    request=Signal(str,object)
    def __init__(self,configuration):
        super().__init__();self.configuration=configuration;self.active_panel=None;self.dialogs=[];self.margin=10;self.gap=6;self.notifications=Notifications();self._transfer_signatures={};self._receive_signatures={};self._last_status_notification=None;self._last_status_level=None;QApplication.instance().setStyleSheet(Theme.STYLESHEET);self.toolbar=Toolbar();self.toolbar.request.connect(self.request.emit);self.toolbar.panel_requested.connect(self.toggle_panel);self.project=ProjectPanel();self.transfer=TransferPanel();self.receiver=ReceiverPanel();self.build=BuildPanel();self.versions=VersionsPanel();self.settings=SettingsPanel();self.panels={"project":self.project,"transfer":self.transfer,"receiver":self.receiver,"build":self.build,"versions":self.versions,"settings":self.settings}
        for panel in self.panels.values():panel.request.connect(self.request.emit);panel.closed.connect(self.close_panel);panel.setFixedWidth(self.toolbar.width())
        self.apply_configuration(configuration)
        for screen in QGuiApplication.screens():screen.availableGeometryChanged.connect(self.reposition)
        QGuiApplication.instance().screenAdded.connect(self.screen_added);QGuiApplication.instance().screenRemoved.connect(lambda screen:self.reposition())
    def notify(self,title,message="",kind="info",duration=None):
        self.notifications.show(title,message,kind,duration)
    def notify_status(self,message,level,panel=None):
        message=str(message);level=str(level).lower()
        if level=="error":
            self.notify("Error",message,"error");return
        if level=="warning":
            self.notify("Atención",message,"warning");return
        if level!="success":return
        lower=message.casefold()
        if lower.startswith("transfer on"):self.notify("TRANSFER activado","Escaneo de rutas activo.","success")
        elif lower.startswith("transfer off"):self.notify("TRANSFER detenido","El escaneo de rutas está desactivado.","info")
        elif lower.startswith("receive on"):self.notify("RECEIVE activado","Esperando nombres y contenido de archivos.","success")
        elif lower.startswith("receive off"):self.notify("RECEIVE detenido","La recepción está desactivada.","info")
        elif lower.startswith("guardado:"):self.notify("Archivo recibido",message,"received")
        elif "archivos enviados" in lower:self.notify("Transferencia completada",message,"success")
        elif "archivos copiados" in lower:self.notify("Código copiado",message,"success")
        elif lower.startswith("build correcto") or lower.startswith("build completado"):self.notify("BUILD completado",message,"success")
        elif lower.startswith("build fallido"):self.notify("BUILD fallido",message,"error")
        elif lower.startswith("proyecto cargado"):self.notify("Proyecto listo",message,"success")
        elif lower.startswith("brave autorizado"):self.notify("Brave autorizado",message,"success")
    def notify_transfer_changes(self,items):
        current={}
        for entry in items:
            name=str(entry.get("name",""));status=str(entry.get("status",""));current[name.casefold()]=(status,str(entry.get("path",name)))
        for key,(status,path) in current.items():
            previous=self._transfer_signatures.get(key)
            if previous== (status,path):continue
            name=next((str(entry.get("name","")) for entry in items if str(entry.get("name","")).casefold()==key),key)
            if previous is None and status=="existing":self.notify("Archivo detectado",name,"info")
            elif status=="missing":self.notify("Archivo no disponible",name,"warning")
            elif previous and previous[0]=="missing" and status=="existing":self.notify("Archivo localizado",name,"success")
        self._transfer_signatures=current
    def notify_receive_changes(self,items):
        current={}
        for entry in items:
            name=str(entry.get("name",""));status=str(entry.get("status",""));message=str(entry.get("message",""));path=str(entry.get("path",name));key=name.casefold();signature=(status,message,path);current[key]=signature;previous=self._receive_signatures.get(key)
            if previous==signature:continue
            if status=="new" and (previous is None or previous[0]!="new"):self.notify("Archivo nuevo",name,"create")
            elif status=="saved" and (previous is None or previous[0]!="saved"):self.notify("Archivo recibido",name,"received")
            elif status=="invalid":self.notify("Archivo inválido",message or path,"error")
        self._receive_signatures=current
    def screen_added(self,screen):screen.availableGeometryChanged.connect(self.reposition);self.reposition()
    def reposition(self,*args):
        screen=QGuiApplication.primaryScreen()
        if not screen:return
        geometry=screen.availableGeometry();width=self.toolbar.width();x=geometry.right()-width-self.margin+1;y=geometry.bottom()-self.toolbar.height()-self.margin+1;self.toolbar.move(x,y)
        for panel in self.panels.values():
            panel.setFixedWidth(width)
            if panel.maximumHeight()!=panel.minimumHeight():panel.adjustSize()
            panel.move(x,max(geometry.top()+self.margin,y-panel.height()-self.gap))
    def show(self):self.reposition();self.toolbar.show();self.toolbar.raise_()
    def show_panel(self,name,notify=True):
        if name not in self.panels:return
        previous=self.active_panel
        for key,panel in self.panels.items():
            if key!=name:panel.hide()
        self.active_panel=name;panel=self.panels[name];panel.show();self.reposition();panel.raise_();self.toolbar.raise_();self.toolbar.set_panel(name)
        if notify:
            if previous and previous!=name:self.request.emit("panel_close",previous)
            self.request.emit("panel_open",name)
        self.reposition()
    def toggle_panel(self,name):
        if not name or self.active_panel==name and self.panels[name].isVisible():self.close_panel();return
        self.show_panel(name)
    def close_panel(self,notify=True):
        previous=self.active_panel
        for panel in self.panels.values():panel.hide()
        self.active_panel=None;self.toolbar.set_panel(None)
        if previous and notify:self.request.emit("panel_close",previous)
    def apply_configuration(self,configuration):
        self.configuration=configuration;self.toolbar.configure(configuration);self.project.configure(configuration);self.settings.configure(configuration);self.build.set_language(configuration.get("language","C++"));self.versions.set_project(configuration.get("project_name",""))
    def set_project(self,name,path):self.versions.set_project(name)
    def set_language(self,language):self.build.set_language(language)
    def set_authorized(self,authorized):self.transfer.set_authorized(authorized);self.receiver.set_authorized(authorized)
    def set_status(self,message,level="success",panel=None):
        self.toolbar.set_status(message,level)
        if panel in self.panels:
            target=self.panels[panel];target.set_status(message,level)
            if target.isVisible() and target.maximumHeight()!=target.minimumHeight():self.reposition()
        self.notify_status(message,level,panel)
    def set_busy(self,name,busy):
        panel=self.panels.get(name)
        if panel is not None and hasattr(panel,"set_busy"):panel.set_busy(busy)
    def set_locked(self,locked):self.toolbar.set_locked(locked)
    def set_transfer_scanning(self,active):
        self.transfer.set_scanning(active);self.toolbar.set_transfer_active(active)
    def set_transfer_countdown(self,active):self.transfer.set_countdown(active)
    def set_transfer_files(self,items):
        self.transfer.set_files(items);self.notify_transfer_changes(items)
    def get_transfer_paths(self):return self.transfer.get_paths()
    def set_received(self,items,save_enabled=None):
        self.receiver.set_files(items);self.notify_receive_changes(items)
    def set_receiving(self,active):
        self.receiver.set_receiving(active);self.toolbar.set_receiver_active(active)
    def set_receive_stage(self,stage,target=None):self.receiver.set_stage(stage,target)
    def set_build_command(self,command):self.build.set_command(command)
    def set_build_result(self,result):self.build.set_result(result)
    def set_versions(self,history,entries=None,selected=None):
        identifier=self.versions.set_history(history,selected)
        if entries is not None:self.versions.set_tree(identifier,entries)
        return identifier
    def set_version_tree(self,identifier,entries):self.versions.set_tree(identifier,entries)
    def choose_browser(self,windows):
        if not windows:self.warning("Brave","No se encontraron ventanas de Brave.");return None
        if len(windows)==1:return windows[0][0]
        options=[f"{index+1}. {title}" for index,(_,title) in enumerate(windows)];value,accepted=QInputDialog.getItem(self.toolbar,"Autorizar Brave","Ventana",options,0,False)
        return windows[options.index(value)][0] if accepted else None
    def confirm(self,title,text):return QMessageBox.question(self.toolbar,title,str(text),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes
    def warning(self,title,text):QMessageBox.warning(self.toolbar,title,str(text))
    def information(self,title,text):QMessageBox.information(self.toolbar,title,str(text))
    def input(self,title,label,value=""):
        result,accepted=QInputDialog.getText(self.toolbar,title,label,QLineEdit.EchoMode.Normal,str(value));return result if accepted else None
    def show_text(self,title,text):
        dialog=TextDialog(title,text);self.dialogs.append(dialog);dialog.destroyed.connect(lambda obj=None,d=dialog:self.remove_dialog(d));dialog.show();dialog.raise_();dialog.activateWindow()
    def remove_dialog(self,dialog):
        if dialog in self.dialogs:self.dialogs.remove(dialog)
    def close(self):
        self.notifications.shutdown()
        for dialog in list(self.dialogs):dialog.close()
        self.close_panel(False);self.toolbar.hide()