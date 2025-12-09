from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QLineEdit, QPushButton, QTextEdit, QMessageBox)
from PyQt6.QtCore import QThread, pyqtSignal
import subprocess
import platform
import time

class PingThread(QThread):
    output_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()

    def __init__(self, ip):
        super().__init__()
        self.ip = ip
        self.is_running = True

    def run(self):
        # Determine command based on OS
        param = '-n' if platform.system().lower() == 'windows' else '-c'
        command = ['ping', param, '1', self.ip]

        self.output_signal.emit(f"正在 Ping {self.ip}...\n")

        while self.is_running:
            try:
                # Run the ping command
                # specific for Windows to hide console window
                startupinfo = None
                if platform.system().lower() == 'windows':
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
                stdout, stderr = process.communicate()
                
                if stdout:
                    self.output_signal.emit(stdout.strip())
                if stderr:
                    self.output_signal.emit(f"Error: {stderr.strip()}")
                
                time.sleep(1) # Wait 1 second before next ping
            except Exception as e:
                self.output_signal.emit(f"Exception: {str(e)}")
                break
        
        self.finished_signal.emit()

    def stop(self):
        self.is_running = False

class PingWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.ping_thread = None

    def init_ui(self):
        layout = QVBoxLayout()

        # Input area
        input_layout = QHBoxLayout()
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("请输入 IP 地址 (例如: 8.8.8.8)")
        self.start_btn = QPushButton("开始 Ping")
        self.stop_btn = QPushButton("停止 Ping")
        self.stop_btn.setEnabled(False)

        input_layout.addWidget(QLabel("目标 IP:"))
        input_layout.addWidget(self.ip_input)
        input_layout.addWidget(self.start_btn)
        input_layout.addWidget(self.stop_btn)

        # Result area
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)

        layout.addLayout(input_layout)
        layout.addWidget(self.result_text)
        self.setLayout(layout)

        # Connect signals
        self.start_btn.clicked.connect(self.start_ping)
        self.stop_btn.clicked.connect(self.stop_ping)

    def start_ping(self):
        ip = self.ip_input.text().strip()
        if not ip:
            QMessageBox.warning(self, "警告", "请输入有效的 IP 地址。")
            return

        self.result_text.clear()
        self.ping_thread = PingThread(ip)
        self.ping_thread.output_signal.connect(self.append_output)
        self.ping_thread.finished_signal.connect(self.ping_finished)
        self.ping_thread.start()

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)

    def stop_ping(self):
        if self.ping_thread and self.ping_thread.isRunning():
            self.ping_thread.stop()
            self.ping_thread.wait()

    def ping_finished(self):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.append_output("\nPing 已停止。")

    def append_output(self, text):
        self.result_text.append(text)
