import sys
import psutil
import platform
import subprocess
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QProgressBar, QGroupBox, QGridLayout, QScrollArea)
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QFont, QColor, QPalette

class SystemMonitorWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.init_static_info()
        
        # Timer for dynamic updates
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_stats)
        self.timer.start(1000) # Update every second

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        
        # Scroll Area to handle small screens if needed
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        
        content_widget = QWidget()
        self.layout = QVBoxLayout(content_widget)
        self.layout.setSpacing(20)
        
        # --- CPU Section ---
        cpu_group = QGroupBox("CPU 处理器")
        cpu_layout = QGridLayout()
        
        self.cpu_model_label = QLabel("正在获取型号...")
        self.cpu_model_label.setFont(QFont("Microsoft YaHei", 10, QFont.Weight.Bold))
        self.cpu_cores_label = QLabel("核心数: -")
        
        self.cpu_usage_bar = QProgressBar()
        self.cpu_usage_bar.setRange(0, 100)
        self.cpu_usage_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #bbb;
                border-radius: 5px;
                text-align: center;
                height: 25px;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                width: 20px;
            }
        """)
        self.cpu_usage_label = QLabel("使用率: 0%")
        
        cpu_layout.addWidget(QLabel("型号:"), 0, 0)
        cpu_layout.addWidget(self.cpu_model_label, 0, 1)
        cpu_layout.addWidget(QLabel("核心:"), 1, 0)
        cpu_layout.addWidget(self.cpu_cores_label, 1, 1)
        cpu_layout.addWidget(QLabel("负载:"), 2, 0)
        cpu_layout.addWidget(self.cpu_usage_bar, 2, 1)
        cpu_layout.addWidget(self.cpu_usage_label, 2, 2)
        
        cpu_group.setLayout(cpu_layout)
        self.layout.addWidget(cpu_group)
        
        # --- Memory Section ---
        mem_group = QGroupBox("内存 (Memory)")
        mem_layout = QGridLayout()
        
        self.mem_total_label = QLabel("总内存: - GB")
        self.mem_used_label = QLabel("已用: - GB")
        self.mem_free_label = QLabel("可用: - GB")
        
        self.mem_usage_bar = QProgressBar()
        self.mem_usage_bar.setRange(0, 100)
        self.mem_usage_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #bbb;
                border-radius: 5px;
                text-align: center;
                height: 25px;
            }
            QProgressBar::chunk {
                background-color: #2196F3;
                width: 20px;
            }
        """)
        self.mem_usage_text_label = QLabel("使用率: 0%")
        
        mem_layout.addWidget(self.mem_total_label, 0, 0)
        mem_layout.addWidget(self.mem_used_label, 0, 1)
        mem_layout.addWidget(self.mem_free_label, 0, 2)
        mem_layout.addWidget(QLabel("使用率:"), 1, 0)
        mem_layout.addWidget(self.mem_usage_bar, 1, 1, 1, 2)
        mem_layout.addWidget(self.mem_usage_text_label, 1, 3)
        
        mem_group.setLayout(mem_layout)
        self.layout.addWidget(mem_group)
        
        # --- GPU Section ---
        gpu_group = QGroupBox("显卡 (GPU)")
        self.gpu_layout = QVBoxLayout()
        self.gpu_info_label = QLabel("正在检测显卡...")
        self.gpu_layout.addWidget(self.gpu_info_label)
        gpu_group.setLayout(self.gpu_layout)
        self.layout.addWidget(gpu_group)

        self.layout.addStretch()
        
        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)

    def init_static_info(self):
        # CPU Cores
        physical_cores = psutil.cpu_count(logical=False)
        logical_cores = psutil.cpu_count(logical=True)
        self.cpu_cores_label.setText(f"物理核心: {physical_cores} / 逻辑核心: {logical_cores}")
        
        # CPU Model (Run in background or just once)
        self.get_cpu_model()
        
        # GPU Info
        self.get_gpu_info()

    def get_cpu_model(self):
        try:
            if platform.system() == "Windows":
                command = "wmic cpu get name"
                output = subprocess.check_output(command, shell=True).decode().strip()
                # Output format is usually "Name\nIntel(R) Core(TM)..."
                lines = output.split('\n')
                if len(lines) > 1:
                    model = lines[1].strip()
                    self.cpu_model_label.setText(model)
                else:
                    self.cpu_model_label.setText(platform.processor())
            else:
                self.cpu_model_label.setText(platform.processor())
        except Exception as e:
            self.cpu_model_label.setText(f"获取失败: {e}")

    def get_gpu_info(self):
        try:
            if platform.system() == "Windows":
                # Get Name and AdapterRAM
                # adapterRAM might be negative or bytes, wmic output needs parsing
                command = "wmic path win32_videocontroller get name"
                output = subprocess.check_output(command, shell=True).decode().strip()
                lines = [line.strip() for line in output.split('\n') if line.strip() and "Name" not in line]
                
                if lines:
                    gpu_text = ""
                    for i, gpu in enumerate(lines):
                        gpu_text += f"GPU {i+1}: {gpu}\n"
                    self.gpu_info_label.setText(gpu_text.strip())
                else:
                    self.gpu_info_label.setText("未检测到独立显卡或驱动未安装")
            else:
                self.gpu_info_label.setText("仅支持 Windows 系统显卡检测")
        except Exception as e:
            self.gpu_info_label.setText(f"检测失败: {e}")

    def update_stats(self):
        # CPU
        cpu_percent = psutil.cpu_percent()
        self.cpu_usage_bar.setValue(int(cpu_percent))
        self.cpu_usage_label.setText(f"{cpu_percent:.1f}%")
        
        # Color change based on load
        if cpu_percent > 80:
            self.cpu_usage_bar.setStyleSheet(self.cpu_usage_bar.styleSheet().replace("#4CAF50", "#F44336")) # Red
        elif cpu_percent > 50:
            self.cpu_usage_bar.setStyleSheet(self.cpu_usage_bar.styleSheet().replace("#4CAF50", "#FFC107")) # Orange
        else:
            self.cpu_usage_bar.setStyleSheet(self.cpu_usage_bar.styleSheet().replace("#F44336", "#4CAF50").replace("#FFC107", "#4CAF50"))

        # Memory
        mem = psutil.virtual_memory()
        self.mem_usage_bar.setValue(int(mem.percent))
        self.mem_usage_text_label.setText(f"{mem.percent:.1f}%")
        self.mem_total_label.setText(f"总内存: {mem.total / (1024**3):.2f} GB")
        self.mem_used_label.setText(f"已用: {mem.used / (1024**3):.2f} GB")
        self.mem_free_label.setText(f"可用: {mem.available / (1024**3):.2f} GB")
