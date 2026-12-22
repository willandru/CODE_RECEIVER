import sys,os,logging
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import QLockFile,QObject
from infrastructure import DATA_DIRECTORY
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
        super().__init__(application);self.initialize_git()
def main():
    application=QApplication(sys.argv);application.setApplicationName("CodeReceiver");application.setApplicationVersion("1.3.8");application.setOrganizationName("CodeReceiver");application.setQuitOnLastWindowClosed(False)
    if os.name!="nt":
        QMessageBox.critical(None,"CodeReceiver","Esta versión requiere Windows.");return 1
    DATA_DIRECTORY.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(DATA_DIRECTORY/"application.lock"))
    if not lock.tryLock(0):
        QMessageBox.warning(None,"CodeReceiver","Ya existe una instancia activa.");return 1
    try:
        receiver=CodeReceiver(application);receiver.start();return application.exec()
    except Exception as error:
        logging.getLogger("CodeReceiver").exception("Error fatal");QMessageBox.critical(None,"CodeReceiver",str(error));return 1
    finally:lock.unlock()
if __name__=="__main__":sys.exit(main())
