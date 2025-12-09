import sys
import io
import os

# Fix for PyInstaller noconsole mode where sys.stdout/stderr is None
# This prevents libraries like speedtest-cli from crashing when trying to access fileno()
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                             QListWidget, QStackedWidget, QMessageBox, QLabel, QFrame, QPushButton, QButtonGroup)
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtCore import Qt, QSize
from widgets.ssh_widget import SSHWidget
from widgets.telnet_widget import TelnetWidget
from widgets.ping_widget import PingWidget
from widgets.speedtest_widget import SpeedTestWidget
from widgets.capture_widget import CaptureWidget
from widgets.scan_widget import ScanWidget
from widgets.config_audit_widget import ConfigAuditWidget
from widgets.auto_config_widget import AutoConfigWidget
from widgets.ensp_widget import ENSPConfigWidget

# New Modules
from modules.calculator.subnet_calc import SubnetCalcWidget
from modules.calculator.bandwidth_calc import BandwidthCalcWidget
from modules.transmission.tftp_server import TFTPWidget
from modules.transmission.port_scan import PortScanWidget
from modules.diagnosis.dns_query import DNSQueryWidget
from modules.diagnosis.traceroute import TracerouteWidget
from modules.detection.camera_detect import CameraDetectWidget
from modules.detection.device_scan import DeviceScanWidget
from modules.diagnosis.network_diag_widget import NetworkDiagWidget
from widgets.docs_widget import DocsWidget
from widgets.system_monitor_widget import SystemMonitorWidget
from PyQt6.QtWidgets import QTabWidget

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("网络运维工具箱 V2.0 - 泰州瑾白信息科技有限公司")
        self.resize(1280, 850)
        
        # Set Window Icon
        icon_path = "logo.ico"
        if getattr(sys, 'frozen', False):
            if hasattr(sys, '_MEIPASS'):
                 icon_path = os.path.join(sys._MEIPASS, "logo.ico")
            else:
                 base_path = os.path.dirname(sys.executable)
                 path1 = os.path.join(base_path, "logo.ico")
                 path2 = os.path.join(base_path, "_internal", "logo.ico")
                 if os.path.exists(path1):
                     icon_path = path1
                 elif os.path.exists(path2):
                     icon_path = path2
        
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
            
        self.init_ui()
        self.init_menu()
        self.init_status_bar()
        
        # Set default selection
        if self.nav_buttons.buttons():
            self.nav_buttons.button(0).setChecked(True)
            self.on_nav_click(self.nav_buttons.button(0))

    def init_ui(self):
        # Main layout container
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top Navigation Bar
        self.top_nav = QFrame()
        self.top_nav.setObjectName("TopNav")
        self.top_nav.setFixedHeight(80) # Increased height for more buttons
        
        nav_layout = QHBoxLayout(self.top_nav)
        nav_layout.setContentsMargins(10, 0, 10, 0)
        nav_layout.setSpacing(5)

        # Navigation Buttons Group
        self.nav_buttons = QButtonGroup(self)
        self.nav_buttons.setExclusive(True)
        self.nav_buttons.buttonClicked.connect(self.on_nav_click)

        # Define Modules Structure
        # To fit all, we will use a mixed approach or categories?
        # Let's add them sequentially for now, but maybe group visually?
        
        modules = [
            ("SSH 终端", 0),
            ("Telnet", 1),
            ("Ping 测试", 2),
            ("网络测速", 3),
            ("抓包分析", 4),
            ("IP 扫描", 5),
            ("配置核查", 6),
            ("智能配置", 7),
            ("网络计算", 8), # New Group
            ("网络传输", 9), # New Group
            ("网络诊断", 10), # New Group
            ("设备检测", 11), # New Group
            ("ENSP Pro", 12), # New Module
            ("本机监控", 13), # New Module
            ("使用说明", 14)  # New Module
        ]

        for name, idx in modules:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("nav_id", idx)
            self.nav_buttons.addButton(btn, idx)
            nav_layout.addWidget(btn)
        
        nav_layout.addStretch()

        # Right Content Area
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setStyleSheet("background-color: #f5f7fa;")
        
        # Existing Pages
        self.stacked_widget.addWidget(SSHWidget())
        self.stacked_widget.addWidget(TelnetWidget())
        self.stacked_widget.addWidget(PingWidget())
        self.stacked_widget.addWidget(SpeedTestWidget())
        self.stacked_widget.addWidget(CaptureWidget())
        self.stacked_widget.addWidget(ScanWidget())
        self.stacked_widget.addWidget(ConfigAuditWidget())
        self.stacked_widget.addWidget(AutoConfigWidget())
        
        # New Module Pages (Tabbed for sub-functions)
        
        # 8. Network Calculation
        calc_tab = QTabWidget()
        calc_tab.addTab(SubnetCalcWidget(), "子网掩码计算")
        calc_tab.addTab(BandwidthCalcWidget(), "带宽计算")
        self.stacked_widget.addWidget(calc_tab)
        
        # 9. Network Transmission
        trans_tab = QTabWidget()
        trans_tab.addTab(TFTPWidget(), "TFTP 传输")
        trans_tab.addTab(PortScanWidget(), "TCP 端口扫描")
        self.stacked_widget.addWidget(trans_tab)
        
        # 10. Network Diagnosis
        diag_tab = QTabWidget()
        diag_tab.addTab(DNSQueryWidget(), "DNS 查询")
        diag_tab.addTab(TracerouteWidget(), "路由追踪")
        diag_tab.addTab(NetworkDiagWidget(), "全面诊断")
        self.stacked_widget.addWidget(diag_tab)
        
        # 11. Device Detection
        detect_tab = QTabWidget()
        detect_tab.addTab(CameraDetectWidget(), "摄像头检测")
        detect_tab.addTab(DeviceScanWidget(), "内网设备扫描")
        self.stacked_widget.addWidget(detect_tab)

        # 12. ENSP Pro
        self.stacked_widget.addWidget(ENSPConfigWidget())

        # 13. System Monitor
        self.stacked_widget.addWidget(SystemMonitorWidget())

        # 14. Documentation
        self.stacked_widget.addWidget(DocsWidget())

        # Add to layout
        layout.addWidget(self.top_nav)
        layout.addWidget(self.stacked_widget)
        
        # Apply Styles
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f7fa;
            }
            #TopNav {
                background-color: #2b303b;
                border-bottom: 1px solid #1f232b;
            }
            #TopNav QPushButton {
                color: #a0aab5;
                background-color: transparent;
                border: none;
                border-radius: 6px;
                padding: 8px 12px;
                font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
                font-size: 13px;
                font-weight: 500;
            }
            #TopNav QPushButton:hover {
                color: #ffffff;
                background-color: #383f4d;
            }
            #TopNav QPushButton:checked {
                color: #ffffff;
                background-color: #007acc;
                font-weight: bold;
            }
            QComboBox {
                border: 1px solid #ccc;
                border-radius: 4px;
                padding: 4px;
                background-color: white;
                min-height: 25px;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 20px;
                border-left-width: 0px;
                border-top-right-radius: 3px;
                border-bottom-right-radius: 3px;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #ccc;
                selection-background-color: #e0e0e0;
                selection-color: #333333;
                background-color: white;
                color: #333333;
            }
        """)

    def init_menu(self):
        menubar = self.menuBar()
        
        # File Menu
        file_menu = menubar.addMenu("文件 (&F)")
        exit_action = QAction("退出 (&X)", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # View Menu
        view_menu = menubar.addMenu("视图 (&V)")
        toggle_nav_action = QAction("切换导航栏 (&N)", self)
        toggle_nav_action.setCheckable(True)
        toggle_nav_action.setChecked(True)
        toggle_nav_action.triggered.connect(self.toggle_nav)
        view_menu.addAction(toggle_nav_action)

        # Help Menu
        help_menu = menubar.addMenu("帮助 (&H)")
        about_action = QAction("关于 (&A)", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

    def init_status_bar(self):
        self.status_bar = self.statusBar()
        self.status_bar.setStyleSheet("QStatusBar { background-color: #2b303b; color: #a0aab5; border-top: 1px solid #1f232b; }")
        self.status_bar.showMessage("就绪")
        
        # Add permanent widget for system info or version
        version_label = QLabel("V2.0 ")
        version_label.setStyleSheet("color: #707b85; font-weight: bold;")
        self.status_bar.addPermanentWidget(version_label)

    def on_nav_click(self, button):
        idx = self.nav_buttons.id(button)
        self.stacked_widget.setCurrentIndex(idx)
        self.status_bar.showMessage(f"当前模块: {button.text()}")

    def toggle_nav(self, checked):
        self.top_nav.setVisible(checked)

    def show_about(self):
        QMessageBox.about(self, "关于 网络运维工具箱",
            """<h3>网络运维工具箱 V2.0</h3>
            <p><b>发布者:</b> 泰州瑾白信息科技有限公司</p>
            <p><b>版权信息:</b> Copyright © 2025 Jinbai Info Tech. All rights reserved.</p>
            <p>本软件致力于提供高效、智能的网络运维解决方案。</p>
            <hr>
            <p><b>技术支持:</b> jinbaitech@jinbaitech.cn</p>
            <p><b>官方网站:</b> www.jinbaitech.com</p>
            """
        )

if __name__ == '__main__':
    app = QApplication(sys.argv)
    
    # Set application style
    app.setStyle("Fusion")
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
