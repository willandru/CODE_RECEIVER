import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget,QComboBox,QLineEdit,QPlainTextEdit,QFileDialog,QFormLayout,QInputDialog,QApplication
from interface.components import Theme,Widgets,FloatingPanel,FileStatusList,TransferFileList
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
    def set_stage(self,stage,target=None):self.stage=stage;self.target=target;self.update_controls()
    def set_authorized(self,authorized):
        self.authorize.setText("Brave ✓" if authorized else "Brave");self.authorize.setStyleSheet(f"color:{Theme.GREEN};" if authorized else "")
    def set_files(self,items,save_enabled=None):self.entries=list(items);self.files.populate(items);self.update_controls()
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
