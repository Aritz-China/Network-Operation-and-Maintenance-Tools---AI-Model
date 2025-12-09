from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, 
                             QPushButton, QTextEdit, QFormLayout, QGroupBox, 
                             QComboBox, QLabel, QSplitter, QMessageBox, QFileDialog, QCheckBox, QDialog, QDialogButtonBox,
                             QTabWidget)
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QSettings, QDateTime
import paramiko
import time
import json
import sys
import os
import pyqtgraph as pg
from widgets.nlp_processor import NLPProcessor
from modules.ai.knowledge_base import KnowledgeBaseManager
from widgets.kb_dialog import KnowledgeBaseDialog, KBLoaderThread

class PerformanceDashboard(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AI 模型性能监控面板")
        self.resize(800, 600)
        self.init_ui()
        self.load_data()
        
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Header Stats
        stats_layout = QHBoxLayout()
        self.total_label = QLabel("总请求: 0")
        self.accuracy_label = QLabel("总体准确率: 0%")
        self.confidence_label = QLabel("平均置信度: 0%")
        
        for lbl in [self.total_label, self.accuracy_label, self.confidence_label]:
            lbl.setStyleSheet("font-size: 16px; font-weight: bold; padding: 10px; border: 1px solid #ccc; border-radius: 5px;")
            stats_layout.addWidget(lbl)
            
        layout.addLayout(stats_layout)
        
        # Charts Tab
        tabs = QTabWidget()
        
        # Accuracy Trend Chart
        self.trend_widget = pg.PlotWidget(title="历史准确率趋势")
        self.trend_widget.setBackground('w')
        self.trend_widget.setLabel('left', '准确率', units='%')
        self.trend_widget.setLabel('bottom', '请求批次')
        self.trend_widget.showGrid(x=True, y=True)
        tabs.addTab(self.trend_widget, "准确率趋势")
        
        # Category Bar Chart
        self.category_widget = pg.PlotWidget(title="分类准确率")
        self.category_widget.setBackground('w')
        self.category_widget.setLabel('left', '准确率', units='%')
        tabs.addTab(self.category_widget, "分类性能")
        
        layout.addWidget(tabs)
        
    def load_data(self):
        settings = QSettings("NetworkTool", "LLMFeedbackHistory")
        history_json = settings.value("history", "[]")
        try:
            history = json.loads(history_json)
        except:
            history = []
            
        if not history:
            return

        # Calculate Stats
        total = len(history)
        correct = sum(1 for h in history if h['correct'])
        avg_conf = sum(h.get('confidence', 0) for h in history) / total if total else 0
        
        self.total_label.setText(f"总请求: {total}")
        self.accuracy_label.setText(f"总体准确率: {correct/total*100:.1f}%")
        self.confidence_label.setText(f"平均置信度: {avg_conf:.1f}%")
        
        # Plot Trend (Moving Average)
        accuracy_points = []
        running_correct = 0
        for i, h in enumerate(history):
            if h['correct']:
                running_correct += 1
            accuracy_points.append((running_correct / (i + 1)) * 100)
            
        self.trend_widget.plot(accuracy_points, pen=pg.mkPen('b', width=2), symbol='o', symbolSize=5)
        
        # Plot Category Stats
        categories = {}
        for h in history:
            cat = h.get('category', 'Unknown')
            if cat not in categories:
                categories[cat] = {'total': 0, 'correct': 0}
            categories[cat]['total'] += 1
            if h['correct']:
                categories[cat]['correct'] += 1
                
        cats = list(categories.keys())
        accs = [d['correct']/d['total']*100 for d in categories.values()]
        
        # Bar chart hack with BarGraphItem
        bg = pg.BarGraphItem(x=range(len(cats)), height=accs, width=0.6, brush='g')
        self.category_widget.addItem(bg)
        
        # Custom Axis for categories (Basic implementation)
        # Proper string axis requires custom AxisItem, simplifying for now
        # Just show the bars
        
class LLMConfigDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("大语言模型配置 (AI)")
        self.resize(400, 200)
        self.init_ui()
        
    def init_ui(self):
        layout = QVBoxLayout()
        form = QFormLayout()
        
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("自定义 (Custom)", "custom")
        self.preset_combo.addItem("DeepSeek (深度求索)", "deepseek")
        self.preset_combo.addItem("OpenAI (ChatGPT)", "openai")
        self.preset_combo.addItem("Ollama (Local)", "ollama")
        self.preset_combo.currentIndexChanged.connect(self.apply_preset)
        
        self.api_url = QLineEdit()
        self.api_url.setPlaceholderText("https://api.openai.com/v1")
        
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        
        self.model = QLineEdit()
        self.model.setPlaceholderText("gpt-3.5-turbo")
        
        form.addRow("快速预设:", self.preset_combo)
        form.addRow("API 地址:", self.api_url)
        form.addRow("API Key:", self.api_key)
        form.addRow("模型名称:", self.model)
        
        layout.addLayout(form)
        
        # Help text
        help_label = QLabel("说明: 支持 OpenAI 格式的 API (如 OpenAI, DeepSeek, Moonshot, Ollama 等)。\nOllama 本地地址示例: http://localhost:11434/v1")
        help_label.setStyleSheet("color: gray; font-size: 11px;")
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
        self.setLayout(layout)
        
        # Load settings
        self.settings = QSettings("NetworkTool", "LLMConfig")
        self.api_url.setText(self.settings.value("api_url", ""))
        self.api_key.setText(self.settings.value("api_key", ""))
        self.model.setText(self.settings.value("model", ""))
        
    def apply_preset(self):
        preset = self.preset_combo.currentData()
        if preset == "deepseek":
            self.api_url.setText("https://api.deepseek.com")
            self.model.setText("deepseek-chat")
        elif preset == "openai":
            self.api_url.setText("https://api.openai.com/v1")
            self.model.setText("gpt-3.5-turbo")
        elif preset == "ollama":
            self.api_url.setText("http://localhost:11434/v1")
            self.model.setText("qwen:7b")

    def save_settings(self):
        self.settings.setValue("api_url", self.api_url.text().strip())
        self.settings.setValue("api_key", self.api_key.text().strip())
        self.settings.setValue("model", self.model.text().strip())
        return self.api_url.text().strip(), self.api_key.text().strip(), self.model.text().strip()

class ConfigExecutor(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()
    error_signal = pyqtSignal(str)

    def __init__(self, host, port, user, password, device_type, commands, super_pass=""):
        super().__init__()
        self.host = host
        self.port = int(port)
        self.user = user
        self.password = password
        self.device_type = device_type
        self.commands = commands
        self.super_pass = super_pass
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
            
            # Read banner
            self.read_output(channel)

            # Escalation & Mode Setup
            self.log_signal.emit("\n--- 正在进入配置模式 ---\n")
            
            if self.device_type == 'cisco':
                channel.send("enable\n")
                time.sleep(0.5)
                output = self.read_output(channel)
                if "Password:" in output and self.super_pass:
                    channel.send(self.super_pass + "\n")
                    time.sleep(0.5)
                    self.read_output(channel)
                
                channel.send("terminal length 0\n")
                channel.send("configure terminal\n")
                
            elif self.device_type in ['huawei', 'h3c']:
                channel.send("super\n") # Try super just in case
                time.sleep(0.5)
                output = self.read_output(channel)
                if "Password:" in output and self.super_pass:
                    channel.send(self.super_pass + "\n")
                    time.sleep(0.5)
                    self.read_output(channel)
                
                channel.send("screen-length 0 temporary\n")
                channel.send("system-view\n")

            time.sleep(0.5)
            self.read_output(channel)

            # Execute Commands
            self.log_signal.emit("\n--- 开始执行命令 ---\n")
            commands_list = self.commands.split('\n')
            total = len(commands_list)
            
            for i, line in enumerate(commands_list):
                line = line.strip()
                if not line or line.startswith("#"): continue
                
                channel.send(line + "\n")
                # Wait for execution - simple pacing
                time.sleep(0.3) 
                
                # Read output continuously to keep buffer clear and show progress
                self.read_output(channel)
            
            self.log_signal.emit("\n--- 执行完毕 ---\n")
            
            # Optional: Explicit save if not in commands? 
            # Better to let user add 'save' or 'write' in script.

        except Exception as e:
            self.error_signal.emit(str(e))
        finally:
            if client:
                client.close()
            self.finished_signal.emit()

    def read_output(self, channel):
        output = ""
        while channel.recv_ready():
            chunk = channel.recv(4096).decode('utf-8', errors='ignore')
            output += chunk
            self.log_signal.emit(chunk)
        return output

class NLPWorker(QThread):
    finished_signal = pyqtSignal(object) # Changed to object to support dict
    error_signal = pyqtSignal(str)

    def __init__(self, processor, text, device_type):
        super().__init__()
        self.processor = processor
        self.text = text
        self.device_type = device_type

    def run(self):
        try:
            result = self.processor.parse(self.text, self.device_type)
            self.finished_signal.emit(result)
        except Exception as e:
            self.error_signal.emit(str(e))

class AutoConfigWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.executor = None
        self.nlp_worker = None
        self.nlp_processor = NLPProcessor()
        self.kb_manager = KnowledgeBaseManager() # Initialize KB Manager
        self.current_meta = {} # Store metadata for current request
        self.init_ui()
        self.load_llm_settings()
        self.check_and_preload_knowledge()
        self.load_knowledge_base_async() # Auto load on startup

    def check_and_preload_knowledge(self):
        settings = QSettings("NetworkTool", "KnowledgeBase")
        # Use a new key to force reload for v1.5 content in AppData (fixing permission issue)
        if not settings.value("preloaded_v1.5_appdata", False, type=bool):
            # Try to load preload_knowledge.json
            json_path = "preload_knowledge.json"
            # If running in PyInstaller bundle
            if getattr(sys, 'frozen', False):
                if hasattr(sys, '_MEIPASS'):
                    # --onefile mode
                    json_path = os.path.join(sys._MEIPASS, "preload_knowledge.json")
                else:
                    # --onedir mode
                    base_path = os.path.dirname(sys.executable)
                    # Check root of dist
                    path1 = os.path.join(base_path, "preload_knowledge.json")
                    # Check _internal (PyInstaller 6+)
                    path2 = os.path.join(base_path, "_internal", "preload_knowledge.json")
                    
                    if os.path.exists(path1):
                        json_path = path1
                    elif os.path.exists(path2):
                        json_path = path2
            
            if os.path.exists(json_path):
                try:
                    count = self.kb_manager.import_data(json_path)
                    if count > 0:
                        settings.setValue("preloaded_v1.5_appdata", True)
                        # Optional: Log to console or status
                        print(f"Preloaded {count} knowledge items to AppData DB.")
                except Exception as e:
                    print(f"Failed to preload knowledge: {e}")
            else:
                 print(f"Preload file not found at: {json_path}")

    def load_knowledge_base_async(self):
        self.kb_loader = KBLoaderThread(self.kb_manager)
        self.kb_loader.loaded_signal.connect(self.on_kb_loaded)
        self.kb_loader.start()

    def on_kb_loaded(self, data):
        # Pass raw data to NLP Processor for retrieval-based context
        if data:
            self.nlp_processor.set_knowledge_base(data)
            
            # Calculate total size for display
            total_size = 0
            for item in data:
                content = item.get('content', '')
                total_size += len(content.encode('utf-8'))
            
            size_kb = total_size / 1024
            self.kb_status_label.setText(f"✅ 知识库已自动加载 ({len(data)} 条, 约 {size_kb:.1f} KB)")
            self.kb_status_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            self.kb_status_label.setText("ℹ️ 知识库为空")
            self.nlp_processor.set_knowledge_base([])

    def init_ui(self):
        layout = QHBoxLayout()

        # Left Panel: Settings
        left_panel = QWidget()
        left_layout = QVBoxLayout()
        
        # Connection Group
        conn_group = QGroupBox("设备连接")
        form_layout = QFormLayout()
        
        self.device_type_combo = QComboBox()
        self.device_type_combo.addItems(["Huawei", "H3C", "Cisco"])
        self.device_type_combo.currentIndexChanged.connect(self.update_templates)
        
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("192.168.1.1")
        
        self.port_input = QLineEdit("22")
        
        self.user_input = QLineEdit()
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        
        self.super_pass_input = QLineEdit()
        self.super_pass_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.super_pass_input.setPlaceholderText("Enable/Super 密码 (选填)")
        
        form_layout.addRow("品牌:", self.device_type_combo)
        form_layout.addRow("IP地址:", self.host_input)
        form_layout.addRow("端口:", self.port_input)
        form_layout.addRow("用户名:", self.user_input)
        form_layout.addRow("密码:", self.pass_input)
        form_layout.addRow("特权密码:", self.super_pass_input)
        
        conn_group.setLayout(form_layout)
        
        # Template Group
        tpl_group = QGroupBox("快速模板")
        tpl_layout = QVBoxLayout()
        self.tpl_combo = QComboBox()
        self.tpl_combo.addItem("请选择模板...", "")
        self.tpl_combo.addItem("基础配置 (Sysname/Time)", "base")
        self.tpl_combo.addItem("创建 VLAN", "vlan")
        self.tpl_combo.addItem("配置接口 IP", "interface_ip")
        self.tpl_combo.addItem("配置静态路由", "static_route")
        self.tpl_combo.addItem("配置 Trunk 接口", "trunk")
        self.tpl_combo.addItem("配置 Access 接口", "access")
        self.tpl_combo.addItem("配置 Hybrid 接口", "hybrid")
        self.tpl_combo.addItem("配置 SNMP", "snmp")
        self.tpl_combo.addItem("配置 SSH 服务", "ssh")
        self.tpl_combo.addItem("配置 Telnet 服务", "telnet")
        self.tpl_combo.addItem("配置 FTP 服务", "ftp")
        self.tpl_combo.addItem("配置 DHCP 服务", "dhcp")
        self.tpl_combo.addItem("配置 ACL (标准)", "acl_basic")
        self.tpl_combo.addItem("配置 ACL (高级)", "acl_adv")
        self.tpl_combo.addItem("配置 NAT (EasyIP)", "nat")
        self.tpl_combo.addItem("配置链路聚合 (LACP)", "lacp")
        self.tpl_combo.addItem("配置 STP/RSTP", "stp")
        self.tpl_combo.addItem("配置 NTP 时钟", "ntp")
        self.tpl_combo.addItem("配置端口镜像", "mirror")
        self.tpl_combo.addItem("配置 Voice VLAN", "voice_vlan")
        self.tpl_combo.addItem("配置 DHCP Snooping", "dhcp_snooping")
        self.tpl_combo.addItem("配置 ARP 防攻击", "arp_anti_attack")
        self.tpl_combo.addItem("配置端口安全", "port_security")
        self.tpl_combo.addItem("配置 OSPF (单区域)", "ospf_basic")
        self.tpl_combo.addItem("配置 RIP v2", "rip_basic")
        self.tpl_combo.addItem("配置 VRRP (主)", "vrrp_master")
        self.tpl_combo.addItem("配置 VRRP (备)", "vrrp_backup")
        self.tpl_combo.addItem("配置 LLDP", "lldp")
        self.tpl_combo.addItem("配置系统日志中心", "syslog")
        self.tpl_combo.addItem("配置端口限速", "rate_limit")
        self.tpl_combo.addItem("配置端口隔离", "port_isolate")
        self.tpl_combo.addItem("配置环路检测", "loopback_detection")
        self.tpl_combo.addItem("恢复出厂设置 (慎用)", "factory_reset")
        self.tpl_combo.addItem("重启设备 (慎用)", "reboot")
        self.tpl_combo.addItem("保存配置", "save")
        self.tpl_combo.currentIndexChanged.connect(self.apply_template)
        tpl_layout.addWidget(self.tpl_combo)
        tpl_group.setLayout(tpl_layout)

        # Action Buttons
        self.run_btn = QPushButton("执行配置")
        self.run_btn.setStyleSheet("background-color: #F44336; color: white; font-weight: bold; padding: 10px;")
        self.run_btn.clicked.connect(self.start_execution)

        left_layout.addWidget(conn_group)
        left_layout.addWidget(tpl_group)
        left_layout.addStretch()
        left_layout.addWidget(self.run_btn)
        
        left_panel.setLayout(left_layout)
        left_panel.setFixedWidth(300)

        # Middle Panel: Script Editor
        mid_panel = QWidget()
        mid_layout = QVBoxLayout()

        # NLP Group
        nlp_group = QGroupBox("智能配置 (Beta)")
        nlp_layout = QVBoxLayout()
        self.nlp_input = QTextEdit()
        self.nlp_input.setPlaceholderText("请输入自然语言需求 (例如: 创建 VLAN 10 名字 Office)...")
        self.nlp_input.setFixedHeight(60)
        self.nlp_input.setStyleSheet("font-family: Consolas, Monospace; font-size: 12px;")
        
        nlp_buttons_layout = QHBoxLayout()
        
        self.nlp_btn = QPushButton("生成配置命令")
        self.nlp_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 5px;")
        self.nlp_btn.clicked.connect(self.generate_nlp_commands)
        
        self.llm_config_btn = QPushButton("AI 模型配置")
        self.llm_config_btn.setStyleSheet("padding: 5px;")
        self.llm_config_btn.clicked.connect(self.open_llm_config)
        
        self.kb_manage_btn = QPushButton("知识库管理")
        self.kb_manage_btn.setStyleSheet("padding: 5px;")
        self.kb_manage_btn.clicked.connect(self.open_kb_manager)
        
        self.feed_btn = QPushButton("投喂知识库")
        self.feed_btn.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; padding: 5px;")
        self.feed_btn.clicked.connect(self.feed_knowledge_base)

        nlp_buttons_layout.addWidget(self.nlp_btn)
        nlp_buttons_layout.addWidget(self.llm_config_btn)
        nlp_buttons_layout.addWidget(self.kb_manage_btn)
        nlp_buttons_layout.addWidget(self.feed_btn)
        
        nlp_layout.addWidget(self.nlp_input)
        nlp_layout.addLayout(nlp_buttons_layout)
        
        self.kb_status_label = QLabel("正在加载知识库...")
        self.kb_status_label.setStyleSheet("color: gray; font-size: 11px;")
        nlp_layout.addWidget(self.kb_status_label)

        # Feedback UI
        self.feedback_group = QWidget()
        self.feedback_group.setVisible(False)
        feedback_layout = QHBoxLayout()
        feedback_layout.setContentsMargins(0, 5, 0, 5)
        
        feedback_label = QLabel("AI 回答准确吗？")
        
        self.btn_correct = QPushButton("正确 (+1)")
        self.btn_correct.setStyleSheet("background-color: #4CAF50; color: white;")
        self.btn_correct.clicked.connect(lambda: self.submit_feedback(True))
        
        self.btn_incorrect = QPushButton("错误")
        self.btn_incorrect.setStyleSheet("background-color: #F44336; color: white;")
        self.btn_incorrect.clicked.connect(lambda: self.submit_feedback(False))
        
        self.accuracy_label = QLabel("准确率: 0%")
        
        self.perf_btn = QPushButton("📊 性能监控")
        self.perf_btn.setStyleSheet("padding: 5px;")
        self.perf_btn.clicked.connect(self.show_performance)

        feedback_layout.addWidget(feedback_label)
        feedback_layout.addWidget(self.btn_correct)
        feedback_layout.addWidget(self.btn_incorrect)
        feedback_layout.addWidget(self.accuracy_label)
        feedback_layout.addWidget(self.perf_btn)
        feedback_layout.addStretch()
        
        self.feedback_group.setLayout(feedback_layout)
        nlp_layout.addWidget(self.feedback_group)

        nlp_group.setLayout(nlp_layout)
        
        mid_layout.addWidget(nlp_group)

        mid_layout.addWidget(QLabel("配置脚本 (每行一条命令):"))
        self.script_edit = QTextEdit()
        self.script_edit.setPlaceholderText("在此输入要执行的命令...\nsystem-view\nvlan 10\n...")
        self.script_edit.setStyleSheet("font-family: Consolas, Monospace; font-size: 12px;")
        
        btn_row = QHBoxLayout()
        self.load_btn = QPushButton("从文件加载")
        self.load_btn.clicked.connect(self.load_from_file)
        self.clear_btn = QPushButton("清空")
        self.clear_btn.clicked.connect(self.script_edit.clear)
        btn_row.addWidget(self.load_btn)
        btn_row.addWidget(self.clear_btn)
        btn_row.addStretch()

        mid_layout.addWidget(self.script_edit)
        mid_layout.addLayout(btn_row)
        mid_panel.setLayout(mid_layout)

        # Right Panel: Output
        right_panel = QWidget()
        right_layout = QVBoxLayout()
        right_layout.addWidget(QLabel("执行结果:"))
        self.output_edit = QTextEdit()
        self.output_edit.setReadOnly(True)
        self.output_edit.setStyleSheet("background-color: #1E1E1E; color: #00FF00; font-family: Consolas, Monospace; font-size: 12px;")
        right_layout.addWidget(self.output_edit)
        right_panel.setLayout(right_layout)

        # Splitters
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(mid_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 2)

        layout.addWidget(splitter)
        self.setLayout(layout)

    def update_templates(self):
        # Re-trigger template application if one is selected to switch syntax
        self.apply_template()

    def apply_template(self):
        tpl_code = self.tpl_combo.currentData()
        if not tpl_code:
            return
            
        device = self.device_type_combo.currentText()
        script = ""
        
        if tpl_code == "base":
            if device == "Cisco":
                script = "hostname MyDevice\nservice timestamp log datetime\n"
            else:
                script = "sysname MyDevice\nclock timezone Beijing add 08:00:00\n"
                
        elif tpl_code == "vlan":
            if device == "Cisco":
                script = "vlan 10\nname Office\nexit\ninterface vlan 10\nip address 192.168.10.1 255.255.255.0\nno shutdown\nexit\n"
            else:
                script = "vlan 10\ndescription Office\nquit\ninterface Vlan-interface10\nip address 192.168.10.1 24\nquit\n"
        
        elif tpl_code == "interface_ip":
            if device == "Cisco":
                script = "interface GigabitEthernet0/1\ndescription Link_To_PC\nip address 192.168.1.1 255.255.255.0\nno shutdown\nexit\n"
            else:
                script = "interface GigabitEthernet0/0/1\ndescription Link_To_PC\nip address 192.168.1.1 24\nundo shutdown\nquit\n"

        elif tpl_code == "static_route":
            if device == "Cisco":
                script = "ip route 0.0.0.0 0.0.0.0 192.168.1.254\n"
            else:
                script = "ip route-static 0.0.0.0 0.0.0.0 192.168.1.254\n"

        elif tpl_code == "trunk":
            if device == "Cisco":
                script = "interface GigabitEthernet0/24\ndescription Uplink\nswitchport trunk encapsulation dot1q\nswitchport mode trunk\nswitchport trunk allowed vlan all\nno shutdown\nexit\n"
            else:
                script = "interface GigabitEthernet0/0/24\ndescription Uplink\nport link-type trunk\nport trunk allow-pass vlan all\nundo shutdown\nquit\n"

        elif tpl_code == "access":
            if device == "Cisco":
                script = "interface GigabitEthernet0/2\ndescription Access_Port\nswitchport mode access\nswitchport access vlan 10\nno shutdown\nexit\n"
            else:
                script = "interface GigabitEthernet0/0/2\ndescription Access_Port\nport link-type access\nport default vlan 10\nundo shutdown\nquit\n"

        elif tpl_code == "hybrid":
            if device == "Cisco":
                script = "! Cisco switches typically use Trunk/Access modes, Hybrid is less common\n"
            else:
                script = "interface GigabitEthernet0/0/3\ndescription Hybrid_Port\nport link-type hybrid\nport hybrid pvid vlan 10\nport hybrid untagged vlan 10 20\nport hybrid tagged vlan 100\nundo shutdown\nquit\n"

        elif tpl_code == "snmp":
            if device == "Cisco":
                script = "snmp-server community public RO\n"
            else:
                script = "snmp-agent\nsnmp-agent community read public\nsnmp-agent sys-info version v2c\n"
                
        elif tpl_code == "ssh":
            if device == "Cisco":
                script = "ip domain-name example.com\ncrypto key generate rsa modulus 2048\nip ssh version 2\nusername admin privilege 15 secret admin123\nline vty 0 4\ntransport input ssh\nlogin local\nexit\n"
            else: # Huawei/H3C
                script = "rsa local-key-pair create\nuser-interface vty 0 4\nauthentication-mode scheme\nprotocol inbound ssh\nquit\nssh server enable\n"

        elif tpl_code == "telnet":
            if device == "Cisco":
                script = "line vty 0 4\ntransport input telnet\npassword cisco\nlogin\nexit\n"
            else:
                script = "telnet server enable\nuser-interface vty 0 4\nauthentication-mode scheme\nprotocol inbound telnet\nquit\n"

        elif tpl_code == "ftp":
            if device == "Cisco":
                script = "ip ftp username admin\nip ftp password cisco\n"
            else:
                script = "ftp server enable\nlocal-user admin\npassword simple admin123\nservice-type ftp\nauthorization-attribute user-role level-15\nquit\n"

        elif tpl_code == "dhcp":
            if device == "Cisco":
                script = "ip dhcp pool VLAN10\nnetwork 192.168.10.0 255.255.255.0\ndefault-router 192.168.10.1\ndns-server 114.114.114.114\nexit\n"
            else:
                script = "dhcp enable\nip pool VLAN10\nnetwork 192.168.10.0 mask 24\ngateway-list 192.168.10.1\ndns-list 114.114.114.114\nquit\n"

        elif tpl_code == "acl_basic":
            if device == "Cisco":
                script = "access-list 10 permit 192.168.10.0 0.0.0.255\n"
            elif device == "H3C":
                script = "acl basic 2000\nrule permit source 192.168.10.0 0.0.0.255\nquit\n"
            else: # Huawei
                script = "acl number 2000\nrule permit source 192.168.10.0 0.0.0.255\nquit\n"

        elif tpl_code == "acl_adv":
            if device == "Cisco":
                script = "access-list 100 permit tcp 192.168.10.0 0.0.0.255 any eq 80\n"
            elif device == "H3C":
                script = "acl advanced 3000\nrule permit tcp source 192.168.10.0 0.0.0.255 destination any destination-port eq 80\nquit\n"
            else: # Huawei
                script = "acl number 3000\nrule permit tcp source 192.168.10.0 0.0.0.255 destination any destination-port eq 80\nquit\n"

        elif tpl_code == "nat":
            if device == "Cisco":
                script = "interface GigabitEthernet0/0\nip nat outside\nexit\ninterface Vlan10\nip nat inside\nexit\naccess-list 1 permit 192.168.10.0 0.0.0.255\nip nat inside source list 1 interface GigabitEthernet0/0 overload\n"
            else:
                script = "acl number 2000\nrule permit source 192.168.10.0 0.0.0.255\nquit\ninterface GigabitEthernet0/0/0\nnat outbound 2000\nquit\n"

        elif tpl_code == "lacp":
            if device == "Cisco":
                script = "interface range GigabitEthernet0/1 - 2\nchannel-group 1 mode active\nexit\n"
            elif device == "H3C":
                script = "interface Bridge-Aggregation 1\nlink-aggregation mode dynamic\nquit\ninterface GigabitEthernet1/0/1\nport link-aggregation group 1\nquit\ninterface GigabitEthernet1/0/2\nport link-aggregation group 1\nquit\n"
            else: # Huawei
                script = "interface Eth-Trunk 1\nmode lacp\nquit\ninterface GigabitEthernet0/0/1\neth-trunk 1\nquit\ninterface GigabitEthernet0/0/2\neth-trunk 1\nquit\n"

        elif tpl_code == "stp":
            if device == "Cisco":
                script = "spanning-tree mode rapid-pvst\n"
            else:
                script = "stp mode rstp\nstp enable\n"

        elif tpl_code == "ntp":
            if device == "Cisco":
                script = "ntp server 1.cn.pool.ntp.org\n"
            else:
                script = "ntp-service unicast-server 1.cn.pool.ntp.org\n"

        elif tpl_code == "mirror":
            if device == "Cisco":
                script = "monitor session 1 source interface GigabitEthernet0/1\nmonitor session 1 destination interface GigabitEthernet0/2\n"
            elif device == "H3C":
                script = "mirroring-group 1 local\nmirroring-group 1 mirroring-port GigabitEthernet1/0/1 both\nmirroring-group 1 monitor-port GigabitEthernet1/0/2\n"
            else: # Huawei
                script = "observe-port 1 interface GigabitEthernet0/0/2\ninterface GigabitEthernet0/0/1\nport-mirroring to observe-port 1 both\nquit\n"

        elif tpl_code == "voice_vlan":
            if device == "Cisco":
                script = "interface GigabitEthernet0/1\nswitchport voice vlan 100\nmls qos trust cos\nexit\n"
            else:
                script = "voice-vlan mac-address 0001-0000-0000 mask ffff-0000-0000\ninterface GigabitEthernet0/0/1\nvoice-vlan 100 enable\nvoice-vlan mode auto\nquit\n"

        elif tpl_code == "dhcp_snooping":
            if device == "Cisco":
                script = "ip dhcp snooping\nip dhcp snooping vlan 10\ninterface GigabitEthernet0/24\nip dhcp snooping trust\nexit\n"
            else:
                script = "dhcp snooping enable\ninterface GigabitEthernet0/0/24\ndhcp snooping trust\nquit\n"

        elif tpl_code == "arp_anti_attack":
            if device == "Cisco":
                script = "ip arp inspection vlan 10\ninterface GigabitEthernet0/24\nip arp inspection trust\nexit\n"
            else:
                script = "arp detection enable\ninterface GigabitEthernet0/0/24\narp detection trust\nquit\n"

        elif tpl_code == "port_security":
            if device == "Cisco":
                script = "interface GigabitEthernet0/1\nswitchport port-security\nswitchport port-security maximum 2\nswitchport port-security violation restrict\nexit\n"
            else:
                script = "interface GigabitEthernet0/0/1\nport-security enable\nport-security max-mac-count 2\nport-security protect-action restrict\nquit\n"

        elif tpl_code == "ospf_basic":
            if device == "Cisco":
                script = "router ospf 1\nnetwork 192.168.10.0 0.0.0.255 area 0\nexit\n"
            else:
                script = "ospf 1\narea 0.0.0.0\nnetwork 192.168.10.0 0.0.0.255\nquit\n"

        elif tpl_code == "rip_basic":
            if device == "Cisco":
                script = "router rip\nversion 2\nno auto-summary\nnetwork 192.168.10.0\nexit\n"
            else:
                script = "rip 1\nversion 2\nnetwork 192.168.10.0\nquit\n"

        elif tpl_code == "vrrp_master":
            if device == "Cisco":
                script = "interface Vlan10\nvrrp 1 ip 192.168.10.254\nvrrp 1 priority 120\nexit\n"
            else:
                script = "interface Vlan-interface10\nvrrp vrid 1 virtual-ip 192.168.10.254\nvrrp vrid 1 priority 120\nquit\n"

        elif tpl_code == "vrrp_backup":
            if device == "Cisco":
                script = "interface Vlan10\nvrrp 1 ip 192.168.10.254\nvrrp 1 priority 100\nexit\n"
            else:
                script = "interface Vlan-interface10\nvrrp vrid 1 virtual-ip 192.168.10.254\nvrrp vrid 1 priority 100\nquit\n"

        elif tpl_code == "lldp":
            if device == "Cisco":
                script = "lldp run\n"
            else:
                script = "lldp global enable\n"

        elif tpl_code == "syslog":
            if device == "Cisco":
                script = "logging host 192.168.1.100\nlogging trap warnings\n"
            else:
                script = "info-center enable\ninfo-center loghost 192.168.1.100\n"

        elif tpl_code == "rate_limit":
            if device == "Cisco":
                script = "interface GigabitEthernet0/1\nstorm-control broadcast level 10\nexit\n"
            else:
                script = "interface GigabitEthernet0/0/1\nqos lr outbound cir 10240 cbs 512000\nquit\n"

        elif tpl_code == "port_isolate":
            if device == "Cisco":
                script = "interface GigabitEthernet0/1\nswitchport protected\nexit\n"
            else:
                script = "interface GigabitEthernet0/0/1\nport-isolate enable group 1\nquit\n"

        elif tpl_code == "loopback_detection":
            if device == "Cisco":
                script = "errdisable recovery cause loopback\nerrdisable recovery interval 30\ninterface GigabitEthernet0/1\nkeepalive 10\nexit\n"
            else:
                script = "loopback-detection enable\nloopback-detection interval-time 30\ninterface GigabitEthernet0/0/1\nloopback-detection enable\nloopback-detection action shutdown\nquit\n"

        elif tpl_code == "factory_reset":
            if device == "Cisco":
                script = "write erase\ndelete vlan.dat\nreload\n"
            else:
                script = "reset saved-configuration\nreboot\n"

        elif tpl_code == "reboot":
            if device == "Cisco":
                script = "reload\n"
            else:
                script = "reboot\n"

        elif tpl_code == "save":
            if device == "Cisco":
                script = "end\nwrite memory\n"
            else:
                script = "return\nsave force\n"

        # Append to existing text
        current_text = self.script_edit.toPlainText()
        if current_text and not current_text.endswith('\n'):
            script = "\n" + script
        self.script_edit.insertPlainText(script)

    def load_from_file(self):
        fname, _ = QFileDialog.getOpenFileName(self, "选择脚本文件", "", "Text Files (*.txt);;All Files (*)")
        if fname:
            try:
                with open(fname, 'r', encoding='utf-8') as f:
                    self.script_edit.setPlainText(f.read())
            except Exception as e:
                QMessageBox.warning(self, "错误", f"无法读取文件: {e}")

    def start_execution(self):
        host = self.host_input.text().strip()
        port = self.port_input.text().strip()
        user = self.user_input.text().strip()
        password = self.pass_input.text()
        super_pass = self.super_pass_input.text()
        device_type = self.device_type_combo.currentText().lower()
        commands = self.script_edit.toPlainText().strip()
        
        if not all([host, port, user, password]):
            QMessageBox.warning(self, "提示", "请填写完整的连接信息")
            return
            
        if not commands:
            QMessageBox.warning(self, "提示", "请输入要执行的配置命令")
            return

        self.run_btn.setEnabled(False)
        self.output_edit.clear()
        self.output_edit.append(f"[{time.strftime('%H:%M:%S')}] 开始执行任务...\n")
        
        self.executor = ConfigExecutor(host, port, user, password, device_type, commands, super_pass)
        self.executor.log_signal.connect(self.append_log)
        self.executor.error_signal.connect(lambda e: self.append_log(f"\nERROR: {e}\n"))
        self.executor.finished_signal.connect(lambda: self.run_btn.setEnabled(True))
        self.executor.start()

    def append_log(self, text):
        cursor = self.output_edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.output_edit.setTextCursor(cursor)
        self.output_edit.insertPlainText(text)
        self.output_edit.ensureCursorVisible()

    def open_llm_config(self):
        dialog = LLMConfigDialog(self)
        if dialog.exec():
            api_url, api_key, model = dialog.save_settings()
            self.nlp_processor.configure_llm(api_url, api_key, model)
            QMessageBox.information(self, "成功", "AI 模型配置已更新！")

    def load_llm_settings(self):
        settings = QSettings("NetworkTool", "LLMConfig")
        api_url = settings.value("api_url", "")
        api_key = settings.value("api_key", "")
        model = settings.value("model", "")
        if api_url and api_key and model:
            self.nlp_processor.configure_llm(api_url, api_key, model)
            
        # Load Feedback Stats
        fb_settings = QSettings("NetworkTool", "LLMFeedback")
        self.feedback_correct = int(fb_settings.value("correct", 0))
        self.feedback_total = int(fb_settings.value("total", 0))
        self.update_feedback_ui()

    def update_feedback_ui(self):
        if self.feedback_total > 0:
            accuracy = (self.feedback_correct / self.feedback_total) * 100
            self.accuracy_label.setText(f"准确率: {accuracy:.1f}% (共 {self.feedback_total} 次)")
        else:
            self.accuracy_label.setText("准确率: 0%")

    def open_kb_manager(self):
        dialog = KnowledgeBaseDialog(self.kb_manager, self)
        dialog.exec()
        # Reload after closing manager in case changes were made
        self.load_knowledge_base_async()

    def feed_knowledge_base(self):
        fname, _ = QFileDialog.getOpenFileName(
            self, 
            "选择知识库文件 (支持 PDF/DOCX/PPTX/TXT)", 
            "", 
            "Documents (*.txt *.pdf *.docx *.pptx *.conf *.cfg *.log);;All Files (*)"
        )
        if fname:
            try:
                # Use the enhanced process_file_upload method
                success, message = self.kb_manager.process_file_upload(fname, operator="Admin") # Assuming Admin for now
                
                if success:
                     QMessageBox.information(self, "成功", f"已成功投喂并保存知识库！\n{message}")
                     self.load_knowledge_base_async() # Reload to update context
                else:
                     QMessageBox.warning(self, "警告", f"投喂失败: {message}")

            except Exception as e:
                QMessageBox.warning(self, "错误", f"处理文件时发生错误: {e}")

    def submit_feedback(self, is_correct):
        self.feedback_total += 1
        if is_correct:
            self.feedback_correct += 1
            
        # Save detailed history
        settings = QSettings("NetworkTool", "LLMFeedbackHistory")
        history_json = settings.value("history", "[]")
        try:
            history = json.loads(history_json)
        except:
            history = []
            
        record = {
            "timestamp": QDateTime.currentDateTime().toString(Qt.DateFormat.ISODate),
            "correct": is_correct,
            "category": self.current_meta.get("category", "Unknown"),
            "confidence": self.current_meta.get("confidence", 0),
            "model": self.current_meta.get("model", "Unknown")
        }
        history.append(record)
        settings.setValue("history", json.dumps(history))
            
        # Save stats
        fb_settings = QSettings("NetworkTool", "LLMFeedback")
        fb_settings.setValue("correct", self.feedback_correct)
        fb_settings.setValue("total", self.feedback_total)
        
        self.update_feedback_ui()
        self.feedback_group.setVisible(False) # Hide after feedback
        
        # Check for Reward (95% accuracy, min 10 attempts)
        if self.feedback_total >= 10:
            accuracy = self.feedback_correct / self.feedback_total
            if accuracy >= 0.95:
                self.show_reward()

    def show_reward(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("🏆 恭喜达成成就！")
        msg.setText(f"🎉 太棒了！AI 模型的准确率已达到 {self.feedback_correct / self.feedback_total * 100:.1f}%！\n\n获得成就：【运维大师 AI 训练师】\n感谢您对模型的调优与反馈！")
        msg.setIcon(QMessageBox.Icon.Information)
        msg.exec()
        
    def show_performance(self):
        dlg = PerformanceDashboard(self)
        dlg.exec()

    def generate_nlp_commands(self):
        text = self.nlp_input.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "提示", "请输入配置需求")
            return
            
        device = self.device_type_combo.currentText()
        
        # Disable button and show status
        self.nlp_btn.setEnabled(False)
        self.nlp_btn.setText("正在生成... (AI 思考中)")
        self.feedback_group.setVisible(False) # Hide previous feedback
        
        # Use thread for API call
        self.nlp_worker = NLPWorker(self.nlp_processor, text, device)
        self.nlp_worker.finished_signal.connect(self.on_nlp_finished)
        self.nlp_worker.error_signal.connect(self.on_nlp_error)
        self.nlp_worker.start()
        
    def on_nlp_finished(self, result):
        commands = ""
        if isinstance(result, dict):
            if "error" in result:
                self.on_nlp_error(result["error"])
                return
            commands = result.get("content", "")
            self.current_meta = result.get("meta", {})
        else:
            commands = str(result)
            self.current_meta = {"category": "Legacy", "confidence": 0}

        current_text = self.script_edit.toPlainText()
        if current_text and not current_text.endswith('\n'):
            commands = "\n" + commands
            
        self.script_edit.insertPlainText(commands)
        self.nlp_input.clear()
        
        # Restore button
        self.nlp_btn.setEnabled(True)
        self.nlp_btn.setText("生成配置命令")
        
        # Show Feedback UI
        self.feedback_group.setVisible(True)
        
    def on_nlp_error(self, error_msg):
        QMessageBox.warning(self, "生成失败", f"AI 生成出错: {error_msg}")
        self.nlp_btn.setEnabled(True)
        self.nlp_btn.setText("生成配置命令")
