
from PySide6.QtCore import Qt,Signal,QPointF,QRectF
from PySide6.QtGui import QColor,QPainter,QPen,QBrush,QFont
from PySide6.QtWidgets import QWidget,QTreeWidget,QTreeWidgetItem,QHeaderView,QMenu,QToolTip,QDialog,QPlainTextEdit,QApplication
from interface.components import Theme,Widgets,FloatingPanel
class Timeline(QWidget):
    selected=Signal(str)
    def __init__(self):
        super().__init__();self.versions=[];self.index=-1;self.offset=0;self.capacity=15;self.base=None;self.setFixedHeight(36);self.setMouseTracking(True);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    def set_versions(self,versions,selected=None,base=None):
        self.base=base;self.versions=list(versions)+[{"id":"WORKING","created":"","description":f"Estado de trabajo · Basado en {base}" if base else "Estado de trabajo · Sin PUSH inicial"}];self.index=next((index for index,version in enumerate(self.versions) if version["id"]==selected),len(self.versions)-1);self.ensure_visible();self.update()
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
            working=self.versions[index]["id"]=="WORKING";selected=index==self.index;active=index==len(self.versions)-1;color=Theme.BLUE if selected else Theme.GREEN if active else "#687383";painter.setPen(Qt.PenStyle.NoPen)
            if selected:painter.setBrush(QColor("#3d5069"));painter.drawEllipse(QPointF(x,y),7,7)
            if working:
                painter.setPen(QPen(QColor(Theme.GREEN),1.5));painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawEllipse(QPointF(x,y),5,5);painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color));painter.drawEllipse(QPointF(x,y),3,3)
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
            version=self.versions[index];description=version.get("description","");QToolTip.showText(event.globalPosition().toPoint(),f"{version['id']} · {version.get('created','')[:19]}\n{description}",self)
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
        super().__init__();self.entries={};self.items={};self.version=None;self.setMinimumWidth(0);self.setColumnCount(2);self.setHeaderHidden(True);self.setUniformRowHeights(True);self.setIndentation(15);self.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.header().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);self.setColumnWidth(1,28);self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.customContextMenuRequested.connect(self.menu);self.itemDoubleClicked.connect(self.double_click);self.folder_icon=self.style().standardIcon(self.style().StandardPixmap.SP_DirIcon);self.file_icon=self.style().standardIcon(self.style().StandardPixmap.SP_FileIcon);self.link_icon=self.style().standardIcon(self.style().StandardPixmap.SP_FileLinkIcon)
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
        super().__init__("Versiones",500);self.versions=[];self.selected="WORKING";self.base_identifier=None;self.search=Widgets.field("Buscar archivo o carpeta…");self.search.hide();self.search.textChanged.connect(lambda query:self.tree.filter(query));self.push_button=Widgets.button("PUSH",lambda:self.emit("version_create",None),"Crear una nueva versión del proyecto",True);self.push_button.setFixedWidth(48);self.search_button=Widgets.button("⌕",self.toggle_search);self.menu_button=Widgets.button("⋯",self.menu);self.search_button.setFixedWidth(26);self.menu_button.setFixedWidth(26);self.header.insertWidget(1,self.push_button);self.header.insertWidget(2,self.search_button);self.header.insertWidget(3,self.menu_button);self.date=Widgets.label("",True);self.version_label=Widgets.label("",True);self.description=Widgets.label("",True,True);self.description.setWordWrap(True);self.timeline=Timeline();self.timeline.selected.connect(self.select);self.tree=VersionTree();self.tree.request.connect(self.request.emit);self.counter=Widgets.label("0 archivos",True);self.current_button=Widgets.button("↦ WORKING",self.go_current);self.layout.addLayout(Widgets.horizontal(self.date,None,self.version_label));self.layout.addWidget(self.timeline);self.layout.addWidget(self.description);self.layout.addWidget(self.search);self.layout.addWidget(Widgets.line());self.layout.addWidget(self.tree,1);self.layout.addWidget(Widgets.line());self.layout.addLayout(Widgets.horizontal(self.counter,None,self.current_button));self.add_status()
    def toggle_search(self):
        visible=not self.search.isVisible();self.search.setVisible(visible)
        if visible:self.search.setFocus(Qt.FocusReason.OtherFocusReason)
        else:self.search.clear()
    def set_project(self,name):self.title.setText(name or "Versiones");self.title.setToolTip(name or "Versiones")
    def set_history(self,versions,selected=None):
        self.versions=list(versions)
        if selected not in {version["id"] for version in self.versions} and selected!="WORKING":selected="WORKING"
        self.selected=selected or "WORKING";self.timeline.set_versions(self.versions,self.selected,self.base_identifier);self.update_header();return self.selected
    def set_working_base(self,identifier):
        self.base_identifier=identifier;self.selected="WORKING";self.timeline.set_versions(self.versions,"WORKING",identifier);self.update_header()
    def update_header(self):
        if self.selected=="WORKING":
            self.date.setText("Estado editable");self.version_label.setText("WORKING");self.version_label.setStyleSheet(f"color:{Theme.GREEN};font-size:10px;");self.description.setText(f"Nodo virtual · Basado en {self.base_identifier}" if self.base_identifier else "Nodo virtual · Sin PUSH inicial");return
        version=next((version for version in self.versions if version["id"]==self.selected),None)
        if not version:self.date.clear();self.version_label.clear();self.description.clear();return
        current=self.selected==self.versions[-1]["id"] if self.versions else False;self.date.setText(version.get("created","").replace("T"," · ")[:18]);self.version_label.setText(version["id"]+(" · Actual" if current else ""));self.version_label.setStyleSheet(f"color:{Theme.GREEN if current else Theme.BLUE};font-size:10px;");build=version.get("build");description=version.get("description","")
        if build is not None:description+=(" · BUILD ✓" if build.get("success") else " · BUILD ×")
        self.description.setText(description)
    def select(self,identifier,notify=True):
        self.selected=identifier;self.timeline.select_id(identifier,False);self.update_header()
        if notify:self.emit("version_select",identifier)
    def set_tree(self,identifier,entries):
        if identifier!=self.selected:return
        self.tree.populate(identifier,entries)
        if self.search.text():self.tree.filter(self.search.text())
        files=sum(entry.get("kind")=="file" and not entry.get("deleted") for entry in entries.values());folders=sum(entry.get("kind")=="dir" and not entry.get("deleted") for entry in entries.values());self.counter.setText(f"{folders} carpetas · {files} archivos")
    def go_current(self):self.select("WORKING")
    def menu(self):
        menu=QMenu(self);actions={}
        for text,action in [("Actualizar","versions_refresh"),("Almacenamiento","versions_storage")]:actions[menu.addAction(text)]=action
        menu.addSeparator();expand=menu.addAction("Expandir todo");collapse=menu.addAction("Contraer todo");Widgets.fit_menu(menu);selected=menu.exec(self.menu_button.mapToGlobal(self.menu_button.rect().bottomLeft()))
        if selected==expand:self.tree.expandAll()
        elif selected==collapse:self.tree.collapseAll()
        elif selected in actions:self.emit(actions[selected],None)
    def set_busy(self,busy):
        self.menu_button.setEnabled(not busy);self.push_button.setEnabled(not busy)
class TextDialog(QDialog):
    def __init__(self,title,text,parent=None):
        super().__init__(parent);self.setWindowTitle(title);self.resize(820,570);self.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowCloseButtonHint);self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose,True);self.editor=QPlainTextEdit(str(text));self.editor.setReadOnly(True);self.editor.setFont(QFont("Consolas",10));self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap);self.setLayout(Widgets.vertical(self.editor,Widgets.horizontal(None,Widgets.button("Copiar",lambda:QApplication.clipboard().setText(self.editor.toPlainText())),Widgets.button("Cerrar",self.close)),margins=9))
