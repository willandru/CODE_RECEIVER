
import sys,os,logging
from PySide6.QtWidgets import QApplication,QMessageBox,QMenu
from PySide6.QtCore import QLockFile,QObject
from infrastructure import DATA_DIRECTORY
from infra.logging_system import LogSystem
from infra.shutdown import ShutdownController
from interface.log_window import LogWindow
from receiver.core import CoreMixin
from receiver.project import ProjectMixin
from receiver.transfer import TransferMixin
from receiver.receive import ReceiveMixin
from receiver.scanner import ScannerMixin
from receiver.build import BuildMixin
from receiver.versions import VersionsMixin
from receiver.git import GitMixin
class CodeReceiver(CoreMixin,ProjectMixin,TransferMixin,ReceiveMixin,ScannerMixin,BuildMixin,VersionsMixin,GitMixin,QObject):
    def __init__(self,application):
        self.shutdown_controller=ShutdownController(DATA_DIRECTORY);self.shutdown_started=False;self.log_closed=False
        super().__init__(application);self.initialize_git();self.log_system=LogSystem(DATA_DIRECTORY);toolbar=self.interface.toolbar;self.log_window=LogWindow(self.log_system,toolbar);self.log_window.copy_requested.connect(self.copy_log);toolbar.customContextMenuRequested.disconnect(toolbar.context_menu);toolbar.customContextMenuRequested.connect(self.open_context_menu)
    def open_context_menu(self,position):
        toolbar=self.interface.toolbar;menu=QMenu(toolbar);log=menu.addAction("LOG");log.setCheckable(True);log.setChecked(self.log_window.enabled);copy=menu.addAction("Copiar LOG");menu.addSeparator();close=menu.addAction("Salir de CodeReceiver");selected=menu.exec(toolbar.mapToGlobal(position))
        if selected==log:self.log_window.toggle()
        elif selected==copy:self.copy_log()
        elif selected==close:self.dispatch("quit",None)
    def copy_log(self):
        if self.scanner.active:
            self.interface.notify("LOG","Desactiva TRANSFER y RECEIVE antes de copiar el LOG.","warning");return
        records=self.log_system.memory.snapshot()
        if not records:
            self.interface.notify("LOG","No hay registros disponibles.","warning");return
        text="\n".join(f"{r['time']} [{r['level']}] [{r['module']}] [{r['thread']}] {r['message']}" for r in records);QApplication.clipboard().setText(text);self.interface.notify("LOG",f"{len(records)} registros copiados.","success")
    def quit(self):
        if self.shutdown_started:return
        if self.busy() and not self.interface.confirm("Salir","Existe una operación activa. ¿Cancelar y salir?"):return
        self.shutdown_controller.arm();self.shutdown();self.application.exit(0)
    def close_log(self):
        if self.log_closed:return
        self.log_closed=True
        try:self.log_window.shutdown()
        finally:self.log_system.close()
    def shutdown(self):
        if self.shutdown_started:return
        self.shutdown_started=True;self.shutdown_controller.arm();self.closing=True;self.browser_probe_epoch+=1;controller=self.shutdown_controller
        controller.record("Bloqueando nuevas operaciones")
        controller.step("Detener temporizador SCAN",self.scan_timer.stop)
        controller.step("Detener temporizador MONITOR",self.monitor_timer.stop)
        controller.step("Detener temporizador TRANSFER",self.transfer_timer.stop)
        controller.step("Cancelar tareas activas",self.tasks.cancel_all)
        controller.step("Detener escaner",self.stop_scanner)
        controller.step("Cerrar interfaz",self.interface.close)
        controller.step("Cerrar terminal BUILD",self.build_manager.close)
        controller.step("Cerrar infraestructura",self.infrastructure.close)
        controller.step("Cerrar sistema LOG",self.close_log)
        controller.record("Limpieza principal finalizada")
def main():
    application=QApplication(sys.argv);application.setApplicationName("CodeReceiver");application.setApplicationVersion("1.3.8");application.setOrganizationName("CodeReceiver");application.setQuitOnLastWindowClosed(False)
    if os.name!="nt":
        QMessageBox.critical(None,"CodeReceiver","Esta versión requiere Windows.");return 1
    DATA_DIRECTORY.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(DATA_DIRECTORY/"application.lock"))
    if not lock.tryLock(0):
        QMessageBox.warning(None,"CodeReceiver","Ya existe una instancia activa.");return 1
    receiver=None
    try:
        receiver=CodeReceiver(application);receiver.start();receiver.log_window.refresh();return application.exec()
    except Exception as error:
        logging.getLogger("CodeReceiver").exception("Error fatal");QMessageBox.critical(None,"CodeReceiver",str(error));return 1
    finally:
        if receiver is not None:
            receiver.shutdown();receiver.shutdown_controller.record("Liberando bloqueo de instancia")
        lock.unlock()
        if receiver is not None:receiver.shutdown_controller.record("Bucle Qt finalizado; terminando proceso Python")
if __name__=="__main__":
    code=main()
    logging.shutdown()
    os._exit(code)
