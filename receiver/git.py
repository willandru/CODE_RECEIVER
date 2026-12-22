import subprocess
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QIcon,QPixmap
class GitMixin:
    @staticmethod
    def github_icon():
        svg=b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#dce0e7" d="M12 .75a11.25 11.25 0 0 0-3.56 21.92c.56.1.77-.24.77-.54v-2.1c-3.13.68-3.79-1.33-3.79-1.33-.51-1.3-1.25-1.65-1.25-1.65-1.02-.7.08-.69.08-.69 1.13.08 1.72 1.16 1.72 1.16 1 1.72 2.63 1.22 3.27.93.1-.73.39-1.22.71-1.5-2.5-.29-5.13-1.25-5.13-5.56 0-1.23.44-2.24 1.16-3.03-.12-.28-.5-1.43.11-2.98 0 0 .95-.3 3.1 1.16a10.77 10.77 0 0 1 5.64 0c2.15-1.46 3.1-1.16 3.1-1.16.61 1.55.23 2.7.11 2.98.72.79 1.16 1.8 1.16 3.03 0 4.32-2.63 5.27-5.14 5.55.4.35.76 1.04.76 2.1v3.09c0 .3.2.65.77.54A11.25 11.25 0 0 0 12 .75Z"/></svg>'''
        pixmap=QPixmap();pixmap.loadFromData(QByteArray(svg),"SVG");return QIcon(pixmap)
    def initialize_git(self):
        menu=self.interface.toolbar.quick_menu
        menu.addSeparator()
        self.git_menu=menu.addMenu(self.github_icon(),"GitHub / Git")
        self.git_status_action=self.git_menu.addAction("git status")
        self.git_status_action.triggered.connect(lambda checked=False:self.dispatch("git_status",None))
        self.actions["git_status"]=self.git_status
    def git_status(self,payload=None):
        self.ensure_idle()
        root,_=self.project.require()
        subprocess.Popen(["powershell.exe","-NoLogo","-NoExit","-Command","git status"],cwd=str(root),creationflags=subprocess.CREATE_NEW_CONSOLE)
        self.status("PowerShell abierto · git status","success")
