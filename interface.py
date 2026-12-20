
from pathlib import Path
__path__=[str(Path(__file__).resolve().parent/"interface")]
from PySide6.QtCore import QObject,Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication,QInputDialog,QMessageBox,QLineEdit
from notifications import Notifications
from interface.components import Theme,Toolbar
from interface.panels import ProjectPanel,TransferPanel,ReceiverPanel,BuildPanel,SettingsPanel
from interface.versions import VersionsPanel,TextDialog
class Interface(QObject):
    request=Signal(str,object)
    def __init__(self,configuration):
        super().__init__();self.configuration=configuration;self.active_panel=None;self.dialogs=[];self.margin=10;self.gap=6;self.notifications=Notifications();self._transfer_signatures={};self._receive_signatures={};QApplication.instance().setStyleSheet(Theme.STYLESHEET);self.toolbar=Toolbar();self.toolbar.request.connect(self.request.emit);self.toolbar.panel_requested.connect(self.toggle_panel);self.project=ProjectPanel();self.transfer=TransferPanel();self.receiver=ReceiverPanel();self.build=BuildPanel();self.versions=VersionsPanel();self.settings=SettingsPanel();self.panels={"project":self.project,"transfer":self.transfer,"receiver":self.receiver,"build":self.build,"versions":self.versions,"settings":self.settings}
        for panel in self.panels.values():panel.request.connect(self.request.emit);panel.closed.connect(self.close_panel);panel.setFixedWidth(self.toolbar.width())
        self.apply_configuration(configuration)
        for screen in QGuiApplication.screens():screen.availableGeometryChanged.connect(self.reposition)
        QGuiApplication.instance().screenAdded.connect(self.screen_added);QGuiApplication.instance().screenRemoved.connect(lambda screen:self.reposition())
    def notify(self,title,message="",kind="info",duration=None):self.notifications.show(title,message,kind,duration)
    def notify_status(self,message,level,panel=None):
        message=str(message).strip();level=str(level).lower()
        if level=="error":self.notify("Error",message,"error");return
        if level=="warning":self.notify("Atención",message,"warning");return
        if level!="success":return
        lower=message.casefold()
        if lower.startswith(("transfer on","transfer off","receive on","receive off")):return
        if "archivos transferidos" in lower:self.notify("Transferencia completada",message,"success")
        elif "archivos copiados" in lower:self.notify("Código copiado",message,"success")
        elif lower.startswith(("build correcto","build completado")):self.notify("BUILD completado",message,"success")
        elif lower.startswith("build fallido"):self.notify("BUILD fallido",message,"error")
        elif lower.startswith("proyecto cargado"):self.notify("Proyecto listo",message,"success")
        elif lower.startswith("brave autorizado"):self.notify("Brave autorizado",message,"success")
    def notify_transfer_changes(self,items):
        current={}
        for entry in items:
            name=str(entry.get("name",""));status=str(entry.get("status",""));current[name.casefold()]=(status,str(entry.get("path",name)))
        for key,(status,path) in current.items():
            previous=self._transfer_signatures.get(key)
            if previous==(status,path):continue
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
            elif status=="existing" and (previous is None or previous[0] not in ("existing","new")):self.notify("Archivo existente",name,"success")
            elif status=="saved" and (previous is None or previous[0]!="saved"):self.notify("Código recibido",name,"received")
            elif status=="unchanged" and (previous is None or previous[0] not in ("unchanged","saved")):self.notify("Código recibido",name,"received")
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
