from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, 
                             QLineEdit, QTextEdit, QPushButton, QSplitter, QGroupBox,
                             QFormLayout, QTableWidget, QTableWidgetItem, QHeaderView,
                             QMessageBox, QFileDialog, QTabWidget, QListWidget, QDialog,
                             QDialogButtonBox, QInputDialog, QWizard, QWizardPage, QCompleter)
from PyQt6.QtCore import Qt, QStringListModel
from PyQt6.QtGui import QFont, QSyntaxHighlighter, QTextCharFormat, QColor, QTextCursor
import json
import re
from modules.ensp.generator import ENSPGenerator
from modules.ensp.validator import ENSPValidator
from modules.ensp.topology import TopologyParser
from modules.ensp.diff_utils import ConfigDiffer

class CodeEditor(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.completer = None
        self.setFont(QFont("Consolas", 10))

    def setCompleter(self, completer):
        if self.completer:
            self.completer.activated.disconnect()
        
        self.completer = completer
        if not self.completer:
            return

        self.completer.setWidget(self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.activated.connect(self.insertCompletion)

    def insertCompletion(self, completion):
        if self.completer.widget() != self:
            return
        
        tc = self.textCursor()
        extra = len(completion) - len(self.completer.completionPrefix())
        tc.movePosition(QTextCursor.MoveOperation.Left)
        tc.movePosition(QTextCursor.MoveOperation.EndOfWord)
        tc.insertText(completion[-extra:])
        self.setTextCursor(tc)

    def textUnderCursor(self):
        tc = self.textCursor()
        tc.select(QTextCursor.SelectionType.WordUnderCursor)
        return tc.selectedText()

    def focusInEvent(self, e):
        if self.completer:
            self.completer.setWidget(self)
        super().focusInEvent(e)

    def keyPressEvent(self, e):
        if self.completer and self.completer.popup().isVisible():
            if e.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                e.ignore()
                return

        isShortcut = ((e.modifiers() & Qt.KeyboardModifier.ControlModifier) and e.key() == Qt.Key.Key_E)
        if not self.completer or not isShortcut:
            super().keyPressEvent(e)

        ctrlOrShift = e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        if not self.completer or (ctrlOrShift and len(e.text()) == 0):
            return

        eow = "~!@#$%^&*()_+{}|:\"<>?,./;'[]\\-="
        hasModifier = (e.modifiers() != Qt.KeyboardModifier.NoModifier) and not ctrlOrShift
        completionPrefix = self.textUnderCursor()

        if not isShortcut and (hasModifier or not e.text() or len(completionPrefix) < 1 or e.text()[-1] in eow):
            self.completer.popup().hide()
            return

        if completionPrefix != self.completer.completionPrefix():
            self.completer.setCompletionPrefix(completionPrefix)
            self.completer.popup().setCurrentIndex(self.completer.completionModel().index(0, 0))

        cr = self.cursorRect()
        cr.setWidth(self.completer.popup().sizeHintForColumn(0) + self.completer.popup().verticalScrollBar().sizeHint().width())
        self.completer.complete(cr)

class HuaweiHighlighter(QSyntaxHighlighter):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.highlightingRules = []

        keywordFormat = QTextCharFormat()
        keywordFormat.setForeground(QColor("#0000FF")) # Blue
        keywordFormat.setFontWeight(QFont.Weight.Bold)
        keywords = ["interface", "ip", "address", "ospf", "area", "network", "quit", 
                    "vlan", "port", "link-type", "default", "description", "display",
                    "undo", "shutdown", "router-id", "bgp", "peer", "acl", "rule", "permit", "deny",
                    "sysname", "traffic", "classifier", "behavior", "policy", "dhcp", "snooping"]
        for word in keywords:
            pattern = re.compile(f"\\b{word}\\b")
            self.highlightingRules.append((pattern, keywordFormat))

        numberFormat = QTextCharFormat()
        numberFormat.setForeground(QColor("#FF00FF")) # Magenta
        self.highlightingRules.append((re.compile(r"\b\d+\b"), numberFormat))
        
        commentFormat = QTextCharFormat()
        commentFormat.setForeground(QColor("#008000")) # Green
        self.highlightingRules.append((re.compile(r"#.*"), commentFormat))

    def highlightBlock(self, text):
        for pattern, format in self.highlightingRules:
            expression = pattern.finditer(text)
            for match in expression:
                self.setFormat(match.start(), match.end() - match.start(), format)

class TemplateManagerDialog(QDialog):
    def __init__(self, generator, parent=None):
        super().__init__(parent)
        self.generator = generator
        self.setWindowTitle("模板管理")
        self.resize(900, 600)
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        
        # Left: List
        left_layout = QVBoxLayout()
        self.list_widget = QListWidget()
        self.list_widget.addItems(sorted(self.generator.templates.keys()))
        self.list_widget.currentItemChanged.connect(self.load_template)
        left_layout.addWidget(QLabel("模板列表:"))
        left_layout.addWidget(self.list_widget)
        
        btn_layout = QHBoxLayout()
        self.add_btn = QPushButton("新建")
        self.add_btn.clicked.connect(self.new_template)
        self.del_btn = QPushButton("删除")
        self.del_btn.clicked.connect(self.delete_template)
        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.del_btn)
        left_layout.addLayout(btn_layout)
        
        # Right: Editor
        right_layout = QVBoxLayout()
        form_layout = QFormLayout()
        
        self.name_edit = QLineEdit()
        self.desc_edit = QLineEdit()
        self.params_edit = QLineEdit()
        self.params_edit.setPlaceholderText("参数之间用逗号分隔 (例如: VLAN号, VLAN名称)")
        
        form_layout.addRow("名称:", self.name_edit)
        form_layout.addRow("描述:", self.desc_edit)
        form_layout.addRow("参数:", self.params_edit)
        
        self.content_edit = QTextEdit()
        self.content_edit.setFont(QFont("Consolas", 10))
        self.content_edit.setPlaceholderText("在此输入配置命令模板...")
        
        right_layout.addLayout(form_layout)
        right_layout.addWidget(QLabel("模板内容:"))
        right_layout.addWidget(self.content_edit)
        
        self.save_btn = QPushButton("保存 / 更新")
        self.save_btn.clicked.connect(self.save_template)
        self.save_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 5px;")
        right_layout.addWidget(self.save_btn)
        
        layout.addLayout(left_layout, 1)
        layout.addLayout(right_layout, 2)

    def load_template(self, current, previous):
        if not current:
            return
        name = current.text()
        data = self.generator.templates.get(name)
        if data:
            self.name_edit.setText(name)
            self.name_edit.setReadOnly(True) # Prevent renaming existing keys easily
            self.desc_edit.setText(data.get("description", ""))
            self.params_edit.setText(", ".join(data.get("params", [])))
            self.content_edit.setText(data.get("template", ""))

    def new_template(self):
        self.list_widget.clearSelection()
        self.name_edit.clear()
        self.name_edit.setReadOnly(False)
        self.desc_edit.clear()
        self.params_edit.clear()
        self.content_edit.clear()
        self.name_edit.setFocus()

    def save_template(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "错误", "模板名称不能为空")
            return
            
        desc = self.desc_edit.text().strip()
        params_str = self.params_edit.text().strip()
        params = [p.strip() for p in params_str.split(",") if p.strip()]
        content = self.content_edit.toPlainText()
        
        if self.generator.add_template(name, desc, params, content):
            QMessageBox.information(self, "成功", "模板已保存")
            self.refresh_list(name)
        else:
            QMessageBox.critical(self, "错误", "保存失败")

    def delete_template(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        name = item.text()
        if QMessageBox.question(self, "确认", f"确定要删除 '{name}' 吗？") == QMessageBox.StandardButton.Yes:
            if self.generator.delete_template(name):
                self.refresh_list()
                self.new_template()

    def refresh_list(self, select_name=None):
        self.list_widget.clear()
        self.list_widget.addItems(sorted(self.generator.templates.keys()))
        if select_name:
            items = self.list_widget.findItems(select_name, Qt.MatchFlag.MatchExactly)
            if items:
                self.list_widget.setCurrentItem(items[0])

class ConfigWizard(QWizard):
    def __init__(self, generator, parent=None):
        super().__init__(parent)
        self.generator = generator
        self.setWindowTitle("ENSP Pro 配置生成向导")
        self.resize(600, 400)
        
        self.page1 = QWizardPage()
        self.page1.setTitle("选择配置模板")
        self.page1.setSubTitle("请选择您要生成的设备配置类型。")
        l1 = QVBoxLayout(self.page1)
        self.tmpl_combo = QComboBox()
        self.tmpl_combo.addItems(sorted(self.generator.templates.keys()))
        l1.addWidget(QLabel("模板列表:"))
        l1.addWidget(self.tmpl_combo)
        self.addPage(self.page1)
        
        self.page2 = QWizardPage()
        self.page2.setTitle("输入参数")
        self.page2.setSubTitle("请根据提示输入配置参数。")
        self.l2 = QFormLayout(self.page2)
        self.param_inputs = {}
        self.addPage(self.page2)
        self.page1.nextId = lambda: 1 # Force next to be page 2
        
        self.page3 = QWizardPage()
        self.page3.setTitle("配置预览")
        self.page3.setSubTitle("确认配置内容无误。")
        l3 = QVBoxLayout(self.page3)
        self.preview_edit = CodeEditor()
        l3.addWidget(self.preview_edit)
        self.addPage(self.page3)
        
        self.currentIdChanged.connect(self.on_page_changed)

    def on_page_changed(self, id):
        if id == 1: # Page 2: Params
            # Clear old
            while self.l2.count():
                item = self.l2.takeAt(0)
                if item.widget(): item.widget().deleteLater()
            
            tmpl_name = self.tmpl_combo.currentText()
            tmpl_data = self.generator.templates.get(tmpl_name)
            self.param_inputs = {}
            if tmpl_data:
                for param in tmpl_data['params']:
                    inp = QLineEdit()
                    self.l2.addRow(f"{param}:", inp)
                    self.param_inputs[param] = inp
                    
        elif id == 2: # Page 3: Preview
            tmpl_name = self.tmpl_combo.currentText()
            params = {}
            for k, v in self.param_inputs.items():
                params[k] = v.text()
            
            try:
                config = self.generator.generate_config(tmpl_name, params)
                self.preview_edit.setText(config)
            except Exception as e:
                self.preview_edit.setText(f"错误: {e}")

class ENSPConfigWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.generator = ENSPGenerator()
        self.validator = ENSPValidator()
        self.topology_parser = TopologyParser()
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        
        # Toolbar
        toolbar_layout = QHBoxLayout()
        self.wizard_btn = QPushButton("启动向导模式 (Wizard)")
        self.wizard_btn.clicked.connect(self.start_wizard)
        self.wizard_btn.setStyleSheet("background-color: #673AB7; color: white; font-weight: bold;")
        
        self.help_btn = QPushButton("帮助 (Help)")
        self.help_btn.clicked.connect(self.show_help)
        
        toolbar_layout.addWidget(self.wizard_btn)
        toolbar_layout.addStretch()
        toolbar_layout.addWidget(self.help_btn)
        main_layout.addLayout(toolbar_layout)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_single_config_tab(), "单机配置向导")
        self.tabs.addTab(self.create_topology_tab(), "拓扑批量生成")
        self.tabs.addTab(self.create_diff_tab(), "配置差异比对")
        
        main_layout.addWidget(self.tabs)

        # Setup Auto-complete
        self.setup_completer()

    def setup_completer(self):
        keywords = ["interface", "ip address", "ospf", "area", "network", "quit", 
                    "vlan", "port link-type", "port default vlan", "description", 
                    "display", "undo", "shutdown", "router-id", "bgp", "peer", 
                    "acl", "rule", "permit", "deny", "sysname", "traffic classifier", 
                    "traffic behavior", "traffic policy", "dhcp enable", "dhcp snooping"]
        self.completer = QCompleter(keywords)
        self.completer.setModel(QStringListModel(keywords))
        
        # Apply to editors
        if hasattr(self, 'preview_edit'): self.preview_edit.setCompleter(self.completer)
        if hasattr(self, 'topo_edit'): self.topo_edit.setCompleter(self.completer) # JSON, maybe not ideal but ok
        if hasattr(self, 'topo_preview'): self.topo_preview.setCompleter(self.completer)
        if hasattr(self, 'old_edit'): self.old_edit.setCompleter(self.completer)
        if hasattr(self, 'new_edit'): self.new_edit.setCompleter(self.completer)

    def start_wizard(self):
        wizard = ConfigWizard(self.generator, self)
        wizard.exec()

    def show_help(self):
        help_text = """
        <h3>ENSP Pro 配置工具使用指南</h3>
        
        <p>本工具专为网络工程师设计，支持华为 (Huawei) 和华三 (H3C) 设备的配置生成、管理与校验。</p>

        <h4>1. 单机配置向导 (Single Config)</h4>
        <p>快速生成单个网络设备的标准化配置脚本。</p>
        <ul>
            <li><b>选择配置模板</b>: 在左侧“场景模板”下拉框中选择您需要的配置功能（例如：VLAN配置、OSPF路由、ACL安全策略等）。系统已内置华为和华三的常用模板。</li>
            <li><b>输入参数</b>: 根据所选模板，界面会自动显示所需的中文参数输入框。请在框中输入具体的值（如 IP地址、VLAN ID 等）。</li>
            <li><b>生成配置</b>: 点击“生成配置”按钮，系统会将您输入的参数填入模板，在右侧“配置预览”框中生成最终的命令行脚本。</li>
            <li><b>语法检查</b>: 点击“语法检查”按钮，系统会扫描生成的配置，检查是否存在常见的语法错误或遗漏（如未闭合的命令）。</li>
            <li><b>代码高亮</b>: 预览框支持语法高亮：<span style="color:blue"><b>关键字(蓝色)</b></span>、<span style="color:magenta">数字(洋红)</span>、<span style="color:green">注释(绿色)</span>，方便阅读。</li>
            <li><b>智能补全</b>: 在编辑器中输入命令时，按下 <code>Ctrl+E</code> 可触发智能提示，自动补全常用命令。</li>
            <li><b>导出与复制</b>: 
                <ul>
                    <li><b>导出 .cfg</b>: 将当前生成的配置保存为文本文件。</li>
                    <li><b>复制到剪贴板</b>: 一键复制所有配置内容，方便粘贴到 CRT 或 eNSP 模拟器中。</li>
                </ul>
            </li>
        </ul>

        <h4>2. 模板管理 (Template Manager)</h4>
        <p>您可以完全自定义配置模板，以适应特定的项目需求。</p>
        <ul>
            <li><b>进入管理</b>: 点击“单机配置向导”面板中的“管理模板”按钮。</li>
            <li><b>新建模板</b>: 点击“新建”，填写模板名称（如“我的防火墙策略”）、描述。</li>
            <li><b>定义参数</b>: 在“参数”栏中输入需要变量化的字段名，用逗号分隔（例如：<code>源IP, 目的IP, 端口</code>）。这些将成为生成时的输入框标签。</li>
            <li><b>编写内容</b>: 在下方编辑框中编写命令脚本。使用 <code>{参数名}</code> 的格式引用上面定义的参数（例如：<code>rule permit source {源IP} 0</code>）。</li>
            <li><b>保存/更新</b>: 点击保存按钮，新模板将立即生效，可在主界面下拉框中选择。</li>
        </ul>

        <h4>3. 拓扑批量生成 (Topology Batch)</h4>
        <p>基于 JSON 格式定义的网络拓扑，一次性生成全网设备配置。</p>
        <ul>
            <li><b>定义拓扑</b>: 在“拓扑定义”编辑器中输入 JSON 数据。
                <ul>
                    <li><code>devices</code>: 定义设备列表，指定设备名称和类型（如 Core_Switch, Access_Switch）。</li>
                    <li><code>links</code>: 定义设备间的连接。设置 <code>"auto_ip": true</code> 可启用自动 IP 分配。</li>
                    <li><code>ip_allocation</code>: 定义自动分配的 IP 地址池（如 192.168.1.0/24），系统会自动切割为 /30 的互联地址。</li>
                </ul>
            </li>
            <li><b>生成全网配置</b>: 点击按钮，系统会解析拓扑，计算 IP 地址，并为每台设备生成包含基础互联配置的脚本。</li>
            <li><b>可视化预览</b>: 在右侧面板切换查看不同设备的生成结果。</li>
        </ul>

        <h4>4. 配置差异比对 (Config Diff)</h4>
        <p>用于变更管理，快速识别配置文件的变化。</p>
        <ul>
            <li><b>加载配置</b>: 将“变更前”的配置粘贴到左侧，将“变更后”的配置粘贴到右侧。</li>
            <li><b>执行比对</b>: 点击“开始比对”。</li>
            <li><b>结果解读</b>: 
                <ul>
                    <li><span style="background-color:#ccffcc">绿色背景</span>: 新增的行。</li>
                    <li><span style="background-color:#ffcccc">红色背景</span>: 删除的行。</li>
                    <li>白色背景: 未变化的行。</li>
                </ul>
            </li>
        </ul>

        <h4>5. 向导模式 (Wizard Mode)</h4>
        <p>点击顶部工具栏的“启动向导模式”，进入分步引导界面，适合初次使用者按步骤完成配置生成。</p>
        """
        QMessageBox.about(self, "使用说明", help_text)

    def create_single_config_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Splitter for Left (Templates) and Right (Preview)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # --- Left Panel: Configuration Wizard ---
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        
        # Template Selection
        template_group = QGroupBox("1. 选择配置模板")
        template_layout = QFormLayout()
        self.template_combo = QComboBox()
        self.template_combo.addItems(self.generator.templates.keys())
        self.template_combo.currentTextChanged.connect(self.on_template_changed)
        template_layout.addRow("场景模板:", self.template_combo)
        
        self.manage_tmpl_btn = QPushButton("管理模板")
        self.manage_tmpl_btn.clicked.connect(self.open_template_manager)
        template_layout.addRow("", self.manage_tmpl_btn)
        
        self.desc_label = QLabel("描述: " + self.generator.templates[self.template_combo.currentText()]['description'])
        self.desc_label.setWordWrap(True)
        self.desc_label.setStyleSheet("color: gray;")
        template_layout.addRow(self.desc_label)
        template_group.setLayout(template_layout)
        
        # Parameter Input
        self.params_group = QGroupBox("2. 输入参数")
        self.params_layout = QFormLayout()
        # Initial population
        self.on_template_changed(self.template_combo.currentText())
        self.params_group.setLayout(self.params_layout)
        
        # Actions
        action_layout = QHBoxLayout()
        self.gen_btn = QPushButton("生成配置")
        self.gen_btn.clicked.connect(self.generate_config)
        self.gen_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 5px;")
        
        self.check_btn = QPushButton("语法检查")
        self.check_btn.clicked.connect(self.check_syntax)
        
        action_layout.addWidget(self.gen_btn)
        action_layout.addWidget(self.check_btn)
        
        left_layout.addWidget(template_group)
        left_layout.addWidget(self.params_group)
        left_layout.addLayout(action_layout)
        left_layout.addStretch()

        # --- Right Panel: Preview & Output ---
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        preview_group = QGroupBox("3. 配置预览 (Preview)")
        preview_layout = QVBoxLayout()
        self.preview_edit = CodeEditor()
        self.highlighter = HuaweiHighlighter(self.preview_edit.document())
        preview_layout.addWidget(self.preview_edit)
        preview_group.setLayout(preview_layout)
        
        # Export Actions
        export_layout = QHBoxLayout()
        self.save_cfg_btn = QPushButton("导出 .cfg")
        self.save_cfg_btn.clicked.connect(self.save_cfg)
        self.copy_btn = QPushButton("复制到剪贴板")
        self.copy_btn.clicked.connect(self.copy_to_clipboard)
        
        export_layout.addWidget(self.save_cfg_btn)
        export_layout.addWidget(self.copy_btn)
        
        # Status/Issues
        self.status_label = QLabel("就绪")
        
        right_layout.addWidget(preview_group)
        right_layout.addLayout(export_layout)
        right_layout.addWidget(self.status_label)
        
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(1, 2)
        
        layout.addWidget(splitter)
        return widget

    def create_topology_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Left: JSON Input
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        
        input_group = QGroupBox("1. 拓扑定义 (JSON)")
        input_layout = QVBoxLayout()
        self.topo_edit = CodeEditor()
        self.topo_edit.setPlaceholderText('{\n  "devices": [...],\n  "links": [...]\n}')
        self.topo_edit.setText('''{
    "devices": [
        {"id": "Core-SW", "type": "S5700", "loopbacks": [{"id": 0, "ip": "1.1.1.1/32"}], 
         "protocols": {
            "ospf": {
                "process_id": 1, 
                "areas": [{"id": 0, "networks": [{"ip": "192.168.1.0", "wildcard": "0.0.0.255"}]}]
            }
         }},
        {"id": "Access-SW1", "type": "S3700"},
        {"id": "Access-SW2", "type": "S3700"}
    ],
    "links": [
        {"src": "Core-SW", "src_port": "GE0/0/1", "dst": "Access-SW1", "dst_port": "GE0/0/1", "auto_ip": true},
        {"src": "Core-SW", "src_port": "GE0/0/2", "dst": "Access-SW2", "dst_port": "GE0/0/1", "auto_ip": true}
    ],
    "ip_allocation": [
        {"cidr": "10.0.0.0/24", "usage": "p2p_pool"}
    ]
}''')
        input_layout.addWidget(self.topo_edit)
        input_group.setLayout(input_layout)
        
        btn_layout = QHBoxLayout()
        self.load_topo_btn = QPushButton("解析拓扑")
        self.load_topo_btn.clicked.connect(self.parse_topology)
        self.auto_ip_btn = QPushButton("自动分配 IP")
        self.auto_ip_btn.clicked.connect(self.allocate_ips)
        self.gen_topo_btn = QPushButton("生成全网配置")
        self.gen_topo_btn.clicked.connect(self.generate_topo_config)
        self.gen_topo_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold;")
        
        btn_layout.addWidget(self.load_topo_btn)
        btn_layout.addWidget(self.auto_ip_btn)
        btn_layout.addWidget(self.gen_topo_btn)
        
        left_layout.addWidget(input_group)
        left_layout.addLayout(btn_layout)
        
        # Right: Output List
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        output_group = QGroupBox("2. 生成结果")
        output_layout = QVBoxLayout()
        self.device_list = QListWidget()
        self.device_list.currentItemChanged.connect(self.show_device_config)
        output_layout.addWidget(QLabel("设备列表:"))
        output_layout.addWidget(self.device_list)
        
        self.topo_preview = CodeEditor()
        self.topo_highlighter = HuaweiHighlighter(self.topo_preview.document())
        output_layout.addWidget(QLabel("配置详情:"))
        output_layout.addWidget(self.topo_preview)
        
        topo_export_layout = QHBoxLayout()
        self.export_all_btn = QPushButton("批量导出所有配置")
        self.export_all_btn.clicked.connect(self.export_all_topo_configs)
        topo_export_layout.addWidget(self.export_all_btn)
        output_layout.addLayout(topo_export_layout)
        
        output_group.setLayout(output_layout)
        right_layout.addWidget(output_group)
        
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        
        layout.addWidget(splitter)
        return widget

    def create_diff_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Left: Old
        old_group = QGroupBox("1. 原始配置 (Old)")
        old_layout = QVBoxLayout()
        self.old_edit = CodeEditor()
        old_layout.addWidget(self.old_edit)
        old_group.setLayout(old_layout)
        
        # Middle: New
        new_group = QGroupBox("2. 修改后配置 (New)")
        new_layout = QVBoxLayout()
        self.new_edit = CodeEditor()
        new_layout.addWidget(self.new_edit)
        new_group.setLayout(new_layout)
        
        splitter.addWidget(old_group)
        splitter.addWidget(new_group)
        
        layout.addWidget(splitter, 2)
        
        # Compare Button
        btn_layout = QHBoxLayout()
        self.compare_btn = QPushButton("开始比对")
        self.compare_btn.clicked.connect(self.compare_configs)
        btn_layout.addWidget(self.compare_btn)
        layout.addLayout(btn_layout)
        
        # Result
        res_group = QGroupBox("3. 比对结果")
        res_layout = QVBoxLayout()
        self.diff_view = QTextEdit() # Keep standard for HTML
        self.diff_view.setFont(QFont("Consolas", 10))
        self.diff_view.setReadOnly(True)
        res_layout.addWidget(self.diff_view)
        res_group.setLayout(res_layout)
        
        layout.addWidget(res_group, 1)
        
        return widget

    # --- Single Config Methods ---
    def on_template_changed(self, text):
        # Clear existing inputs
        while self.params_layout.count():
            item = self.params_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        
        template_data = self.generator.templates.get(text)
        if not template_data:
            return

        self.desc_label.setText("描述: " + template_data['description'])
        
        self.param_inputs = {}
        for param in template_data['params']:
            inp = QLineEdit()
            inp.setPlaceholderText(f"Enter {param}")
            self.params_layout.addRow(f"{param}:", inp)
            self.param_inputs[param] = inp
            
    def generate_config(self):
        template_name = self.template_combo.currentText()
        params = {}
        for key, inp in self.param_inputs.items():
            val = inp.text().strip()
            if not val:
                QMessageBox.warning(self, "警告", f"参数 {key} 不能为空")
                return
            params[key] = val
            
        config = self.generator.generate_config(template_name, params)
        self.preview_edit.setText(config)
        self.status_label.setText("配置已生成")
        
    def check_syntax(self):
        text = self.preview_edit.toPlainText()
        issues = self.validator.check_syntax(text)
        
        if issues:
            msg = "\n".join(issues)
            QMessageBox.warning(self, "语法检查发现问题", msg)
            self.status_label.setText(f"发现 {len(issues)} 个问题")
            self.status_label.setStyleSheet("color: red")
        else:
            QMessageBox.information(self, "语法检查", "未发现明显的语法错误。")
            self.status_label.setText("语法检查通过")
            self.status_label.setStyleSheet("color: green")

    def save_cfg(self):
        text = self.preview_edit.toPlainText()
        if not text:
            return
        fname, _ = QFileDialog.getSaveFileName(self, "保存配置文件", "", "Config Files (*.cfg);;Text Files (*.txt)")
        if fname:
            try:
                with open(fname, 'w', encoding='utf-8') as f:
                    f.write(text)
                QMessageBox.information(self, "成功", "文件保存成功")
            except Exception as e:
                QMessageBox.critical(self, "错误", str(e))

    def copy_to_clipboard(self):
        self.preview_edit.selectAll()
        self.preview_edit.copy()
        self.status_label.setText("已复制到剪贴板")

    def open_template_manager(self):
        dialog = TemplateManagerDialog(self.generator, self)
        dialog.exec()
        self.refresh_templates()

    def refresh_templates(self):
        current = self.template_combo.currentText()
        self.template_combo.clear()
        self.template_combo.addItems(self.generator.templates.keys())
        if current in self.generator.templates:
            self.template_combo.setCurrentText(current)

    # --- Topology Methods ---
    def parse_topology(self):
        text = self.topo_edit.toPlainText()
        result = self.topology_parser.load_topology(text)
        if result["success"]:
            QMessageBox.information(self, "成功", result["message"])
        else:
            QMessageBox.warning(self, "解析失败", result["error"])

    def allocate_ips(self):
        self.parse_topology() # Ensure loaded
        result = self.topology_parser.allocate_ips()
        QMessageBox.information(self, "IP 分配结果", "\n".join(result))
        
    def generate_topo_config(self):
        self.parse_topology()
        self.topo_configs = self.topology_parser.generate_topology_config()
        
        self.device_list.clear()
        for dev_id in self.topo_configs:
            self.device_list.addItem(dev_id)
            
        if self.device_list.count() > 0:
            self.device_list.setCurrentRow(0)
            
    def show_device_config(self, current, previous):
        if not current:
            return
        dev_id = current.text()
        config = self.topo_configs.get(dev_id, "")
        self.topo_preview.setText(config)

    def export_all_topo_configs(self):
        if not hasattr(self, 'topo_configs') or not self.topo_configs:
             QMessageBox.warning(self, "警告", "没有可导出的配置。请先生成配置。")
             return

        dir_path = QFileDialog.getExistingDirectory(self, "选择导出目录")
        if not dir_path:
            return
            
        try:
            count = 0
            for dev_id, config in self.topo_configs.items():
                file_path = f"{dir_path}/{dev_id}.cfg"
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(config)
                count += 1
            QMessageBox.information(self, "成功", f"成功导出 {count} 个配置文件到:\n{dir_path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")

    # --- Diff Methods ---
    def compare_configs(self):
        old = self.old_edit.toPlainText()
        new = self.new_edit.toPlainText()
        
        # Simple Unified Diff
        diff_lines = ConfigDiffer.compare_text(old, new)
        
        # Colorize
        html = ""
        for line in diff_lines:
            line = line.replace("<", "&lt;").replace(">", "&gt;") # Escape HTML
            if line.startswith('---') or line.startswith('+++'):
                html += f'<span style="color: purple;">{line}</span><br>'
            elif line.startswith('@@'):
                html += f'<span style="color: blue;">{line}</span><br>'
            elif line.startswith('+'):
                html += f'<span style="color: green;">{line}</span><br>'
            elif line.startswith('-'):
                html += f'<span style="color: red;">{line}</span><br>'
            else:
                html += f'{line}<br>'
        
        self.diff_view.setHtml(html)
