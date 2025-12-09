from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, 
                             QPushButton, QTableWidget, QTableWidgetItem, 
                             QHeaderView, QComboBox, QLabel, QGroupBox, 
                             QFormLayout, QTextEdit, QSplitter, QMessageBox, QProgressBar,
                             QTabWidget, QFileDialog)
from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtGui import QColor, QBrush
import paramiko
import re
import time
import os
import json
from widgets.nlp_processor import NLPProcessor

class AuditFileWorker(QThread):
    log_signal = pyqtSignal(str)
    result_signal = pyqtSignal(list)
    finished_signal = pyqtSignal()
    error_signal = pyqtSignal(str)

    def __init__(self, file_path, device_type, nlp_processor):
        super().__init__()
        self.file_path = file_path
        self.device_type = device_type
        self.nlp_processor = nlp_processor

    def run(self):
        try:
            self.log_signal.emit(f"正在读取文件: {self.file_path}")
            if os.path.getsize(self.file_path) > 10 * 1024 * 1024:
                raise Exception("文件大小超过 10MB 限制")

            with open(self.file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            self.log_signal.emit("正在调用 AI 进行分析 (这可能需要几十秒)...")
            
            # Call AI
            issues = self.nlp_processor.audit_config(content, self.device_type)
            
            # Map to result format
            results = []
            for issue in issues:
                results.append({
                    "name": issue.get('name', '未知问题'),
                    "status": "AI 发现", 
                    "detail": issue.get('description', '') + "\n建议: " + issue.get('suggestion', ''),
                    "severity": issue.get('severity', '中危')
                })
            
            self.result_signal.emit(results)
            self.log_signal.emit("AI 分析完成。")

        except Exception as e:
            self.error_signal.emit(str(e))
        finally:
            self.finished_signal.emit()

class AuditWorker(QThread):
    log_signal = pyqtSignal(str)
    result_signal = pyqtSignal(list) # List of dicts: {name, status, detail, severity}
    finished_signal = pyqtSignal()
    error_signal = pyqtSignal(str)

    def __init__(self, host, port, user, password, device_type, enable_password=""):
        super().__init__()
        self.host = host
        self.port = int(port)
        self.user = user
        self.password = password
        self.device_type = device_type # 'cisco', 'huawei', 'h3c'
        self.enable_password = enable_password
        self.is_running = True

    def run(self):
        client = None
        try:
            self.log_signal.emit(f"正在连接到 {self.host}...")
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            client.connect(self.host, port=self.port, username=self.user, password=self.password, timeout=10, look_for_keys=False)
            
            channel = client.invoke_shell()
            time.sleep(1)
            
            # Receive initial banner
            while channel.recv_ready():
                channel.recv(4096)

            # Disable paging
            self.log_signal.emit("正在禁用分页...")
            if self.device_type == 'cisco':
                channel.send("terminal length 0\n")
            elif self.device_type in ['huawei', 'h3c']:
                channel.send("screen-length 0 temporary\n")
            
            time.sleep(0.5)
            while channel.recv_ready():
                channel.recv(4096)

            # Get Configuration
            self.log_signal.emit("正在获取配置...")
            cmd = ""
            if self.device_type == 'cisco':
                cmd = "show running-config\n"
            elif self.device_type in ['huawei', 'h3c']:
                cmd = "display current-configuration\n"
            
            channel.send(cmd)
            
            # Wait for data
            config_data = ""
            start_time = time.time()
            while True:
                if channel.recv_ready():
                    chunk = channel.recv(4096).decode('utf-8', errors='ignore')
                    config_data += chunk
                    start_time = time.time() # Reset timeout on data
                else:
                    if time.time() - start_time > 5: # 5 seconds silence
                        break
                    time.sleep(0.1)
            
            self.log_signal.emit("配置获取完成，正在分析...")
            results = self.analyze_config(config_data)
            self.result_signal.emit(results)
            self.log_signal.emit("分析完成。")

        except Exception as e:
            self.error_signal.emit(str(e))
        finally:
            if client:
                client.close()
            self.finished_signal.emit()

    def analyze_config(self, config):
        results = []
        
        # Helper to add result
        def add_issue(name, status, detail, severity="High"):
            # Localize status and severity
            status_map = {
                "Fail": "未通过",
                "Pass": "通过",
                "Warning": "警告"
            }
            severity_map = {
                "High": "高危",
                "Medium": "中危",
                "Low": "低危"
            }
            results.append({
                "name": name,
                "status": status_map.get(status, status),
                "detail": detail,
                "severity": severity_map.get(severity, severity)
            })

        # --- Common Checks ---
        
        # 1. Weak SNMP Community
        if re.search(r'snmp-agent community read public', config, re.IGNORECASE) or \
           re.search(r'snmp-server community public', config, re.IGNORECASE):
            add_issue("SNMP 弱口令", "Fail", "发现默认团体名 'public'", "High")
        elif re.search(r'snmp-agent community read private', config, re.IGNORECASE) or \
             re.search(r'snmp-server community private', config, re.IGNORECASE):
            add_issue("SNMP 弱口令", "Fail", "发现默认团体名 'private'", "High")
        else:
            add_issue("SNMP 弱口令", "Pass", "未发现默认团体名", "Low")

        # --- Huawei/H3C Specific Checks ---
        if self.device_type in ['huawei', 'h3c']:
            # 2. Telnet Server
            if "telnet server enable" in config:
                 add_issue("Telnet 服务", "Warning", "Telnet 服务已开启 (建议使用 SSH)", "Medium")
            else:
                 add_issue("Telnet 服务", "Pass", "Telnet 服务未显式开启", "Low")

            # 3. FTP Server
            if "ftp server enable" in config:
                add_issue("FTP 服务", "Warning", "FTP 服务已开启 (建议使用 SFTP)", "Medium")
            
            # 4. Super Password Simple
            if re.search(r'super password simple', config):
                 add_issue("Super 密码安全性", "Fail", "Super 密码使用明文存储 (simple)", "High")
            
            # 5. Local User Password Simple
            if re.search(r'local-user .+ password simple', config):
                 add_issue("用户密码安全性", "Fail", "发现本地用户密码使用明文存储", "High")

        # --- Cisco Specific Checks ---
        if self.device_type == 'cisco':
            # 2. Service Password Encryption
            if "no service password-encryption" in config:
                add_issue("密码加密服务", "Fail", "密码加密服务已关闭", "High")
            elif "service password-encryption" not in config:
                 add_issue("密码加密服务", "Fail", "未发现密码加密服务配置", "High")
            else:
                 add_issue("密码加密服务", "Pass", "密码加密服务已开启", "Low")

            # 3. Enable Secret vs Password
            if re.search(r'^enable password', config, re.MULTILINE):
                add_issue("Enable 密码", "Fail", "使用了弱加密的 enable password (建议使用 enable secret)", "High")
            
            # 4. Telnet (Line VTY)
            if re.search(r'transport input .*telnet', config):
                 add_issue("VTY 访问协议", "Warning", "VTY 线路允许 Telnet 访问", "Medium")

            # 5. HTTP Server
            if "ip http server" in config:
                add_issue("HTTP 服务", "Warning", "HTTP 服务已开启 (建议关闭或使用 HTTPS)", "Medium")

        # Generic Checks
        # Check if SSH is enabled (Positive check)
        if self.device_type in ['huawei', 'h3c']:
            if "stelnet server enable" in config or "ssh server enable" in config:
                 add_issue("SSH 服务", "Pass", "SSH 服务已开启", "Low")
            else:
                 add_issue("SSH 服务", "Warning", "未发现 SSH 服务开启配置", "Medium")
        
        return results

class ConfigAuditWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.nlp_processor = NLPProcessor()
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout()

        # Left Panel: Controls
        left_panel = QWidget()
        left_layout = QVBoxLayout()
        
        # Tabs for different modes
        self.tabs = QTabWidget()
        
        # Tab 1: SSH Online Audit
        self.ssh_tab = QWidget()
        ssh_layout = QVBoxLayout()
        
        # Connection Group
        conn_group = QGroupBox("设备连接信息")
        form_layout = QFormLayout()
        
        self.device_type_combo = QComboBox()
        self.device_type_combo.addItems(["Huawei", "H3C", "Cisco"])
        
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("192.168.1.1")
        
        self.port_input = QLineEdit("22")
        
        self.user_input = QLineEdit()
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        
        form_layout.addRow("设备品牌:", self.device_type_combo)
        form_layout.addRow("主机 IP:", self.host_input)
        form_layout.addRow("SSH 端口:", self.port_input)
        form_layout.addRow("用户名:", self.user_input)
        form_layout.addRow("密码:", self.pass_input)
        
        conn_group.setLayout(form_layout)
        
        self.start_btn = QPushButton("开始在线核查")
        self.start_btn.setStyleSheet("background-color: #007acc; color: white; padding: 10px;")
        self.start_btn.clicked.connect(self.start_audit)
        
        ssh_layout.addWidget(conn_group)
        ssh_layout.addWidget(self.start_btn)
        ssh_layout.addStretch()
        self.ssh_tab.setLayout(ssh_layout)
        
        # Tab 2: Local File Audit (AI)
        self.file_tab = QWidget()
        file_layout = QVBoxLayout()
        
        file_group = QGroupBox("本地文件扫描 (AI增强)")
        file_form = QFormLayout()
        
        self.file_device_combo = QComboBox()
        self.file_device_combo.addItems(["Huawei", "H3C", "Cisco"])
        
        self.file_path_input = QLineEdit()
        self.file_path_input.setReadOnly(True)
        self.file_path_input.setPlaceholderText("请选择配置文件...")
        
        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.clicked.connect(self.browse_file)
        
        file_path_layout = QHBoxLayout()
        file_path_layout.addWidget(self.file_path_input)
        file_path_layout.addWidget(self.browse_btn)
        
        file_form.addRow("设备品牌:", self.file_device_combo)
        file_form.addRow("配置文件:", file_path_layout)
        
        file_group.setLayout(file_form)
        
        self.audit_file_btn = QPushButton("开始 AI 文件核查")
        self.audit_file_btn.setStyleSheet("background-color: #28a745; color: white; padding: 10px;")
        self.audit_file_btn.clicked.connect(self.start_file_audit)
        
        file_layout.addWidget(file_group)
        file_layout.addWidget(QLabel("说明: 支持 txt, cfg, log 等文本格式，最大 10MB。\nAI 将自动分析潜在的安全风险和配置错误。"))
        file_layout.addWidget(self.audit_file_btn)
        file_layout.addStretch()
        self.file_tab.setLayout(file_layout)
        
        self.tabs.addTab(self.ssh_tab, "在线扫描")
        self.tabs.addTab(self.file_tab, "本地文件 (AI)")
        
        left_layout.addWidget(self.tabs)

        # Log Area
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setPlaceholderText("执行日志...")
        self.log_area.setMaximumHeight(150)
        
        left_layout.addWidget(QLabel("执行日志:"))
        left_layout.addWidget(self.log_area)
        left_panel.setLayout(left_layout)
        left_panel.setFixedWidth(350)

        # Right Panel: Results
        right_panel = QWidget()
        right_layout = QVBoxLayout()
        
        self.result_table = QTableWidget()
        self.result_table.setColumnCount(4)
        self.result_table.setHorizontalHeaderLabels(["检查项", "状态", "详情/建议", "严重程度"])
        self.result_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.result_table.setWordWrap(True)
        self.result_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        
        right_layout.addWidget(QLabel("配置核查结果:"))
        right_layout.addWidget(self.result_table)
        right_panel.setLayout(right_layout)

        # Main Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(1, 1)

        layout.addWidget(splitter)
        self.setLayout(layout)

    def browse_file(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "选择配置文件", "", "Config Files (*.txt *.cfg *.conf *.log *.json *.yaml *.xml);;All Files (*)")
        if file_name:
            self.file_path_input.setText(file_name)

    def load_llm_settings(self):
        # Load LLM settings from QSettings
        from PyQt6.QtCore import QSettings
        settings = QSettings("NetworkTool", "LLMConfig")
        api_url = settings.value("api_url", "")
        api_key = settings.value("api_key", "")
        model = settings.value("model", "")
        self.nlp_processor.configure_llm(api_url, api_key, model)
        
        if not api_key:
            return False
        return True

    def start_file_audit(self):
        file_path = self.file_path_input.text()
        device_type = self.file_device_combo.currentText()
        
        if not file_path or not os.path.exists(file_path):
            QMessageBox.warning(self, "提示", "请选择有效的配置文件")
            return
            
        if not self.load_llm_settings():
            QMessageBox.warning(self, "提示", "请先在 [智能配置] 模块中配置 AI 模型 API Key。")
            return

        self.audit_file_btn.setEnabled(False)
        self.result_table.setRowCount(0)
        self.log_area.clear()
        
        self.file_worker = AuditFileWorker(file_path, device_type, self.nlp_processor)
        self.file_worker.log_signal.connect(self.log_area.append)
        self.file_worker.result_signal.connect(self.show_results)
        self.file_worker.error_signal.connect(lambda e: self.log_area.append(f"Error: {e}"))
        self.file_worker.finished_signal.connect(lambda: self.audit_file_btn.setEnabled(True))
        self.file_worker.start()

    def start_audit(self):
        host = self.host_input.text().strip()
        port = self.port_input.text().strip()
        user = self.user_input.text().strip()
        password = self.pass_input.text()
        device_type = self.device_type_combo.currentText().lower()
        
        if not all([host, port, user, password]):
            QMessageBox.warning(self, "提示", "请填写所有连接信息")
            return

        self.start_btn.setEnabled(False)
        self.result_table.setRowCount(0)
        self.log_area.clear()
        
        self.worker = AuditWorker(host, port, user, password, device_type)
        self.worker.log_signal.connect(self.log_area.append)
        self.worker.result_signal.connect(self.show_results)
        self.worker.error_signal.connect(lambda e: self.log_area.append(f"Error: {e}"))
        self.worker.finished_signal.connect(lambda: self.start_btn.setEnabled(True))
        self.worker.start()

    def show_results(self, results):
        self.result_table.setRowCount(len(results))
        for i, item in enumerate(results):
            self.result_table.setItem(i, 0, QTableWidgetItem(item['name']))
            
            status_item = QTableWidgetItem(item['status'])
            status_text = item['status']
            if status_text in ["Fail", "未通过", "风险"]:
                status_item.setForeground(QBrush(QColor("red")))
            elif status_text in ["Warning", "警告"]:
                status_item.setForeground(QBrush(QColor("orange")))
            elif status_text in ["AI Found", "AI 发现"]:
                status_item.setForeground(QBrush(QColor("blue")))
            else:
                status_item.setForeground(QBrush(QColor("green")))
            self.result_table.setItem(i, 1, status_item)
            
            self.result_table.setItem(i, 2, QTableWidgetItem(item['detail']))
            self.result_table.setItem(i, 3, QTableWidgetItem(item['severity']))
            
        self.result_table.resizeRowsToContents()
