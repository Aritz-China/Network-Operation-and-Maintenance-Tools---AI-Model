from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QTextEdit, QLineEdit)
from PyQt6.QtCore import QThread, pyqtSignal
import subprocess
import sys

class TracerouteWorker(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()
    
    def __init__(self, target):
        super().__init__()
        self.target = target
        self.is_running = True

    def run(self):
        try:
            if sys.platform == 'win32':
                cmd = ['tracert', '-d', self.target]
            else:
                cmd = ['traceroute', '-n', self.target]
                
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, 
                                     text=True, encoding='gbk' if sys.platform=='win32' else 'utf-8')
            
            while self.is_running:
                line = process.stdout.readline()
                if not line and process.poll() is not None:
                    break
                if line:
                    self.log_signal.emit(line.strip())
            
            if self.is_running:
                process.terminate()
                
        except Exception as e:
            self.log_signal.emit(f"Error: {str(e)}")
        finally:
            self.finished_signal.emit()

    def stop(self):
        self.is_running = False

class TracerouteWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        ctrl = QHBoxLayout()
        self.target_input = QLineEdit()
        self.target_input.setPlaceholderText("目标 IP 或 域名")
        self.start_btn = QPushButton("开始追踪")
        self.start_btn.clicked.connect(self.start_trace)
        
        ctrl.addWidget(QLabel("目标:"))
        ctrl.addWidget(self.target_input)
        ctrl.addWidget(self.start_btn)
        
        layout.addLayout(ctrl)
        
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        layout.addWidget(self.log_area)
        
        self.setLayout(layout)

    def start_trace(self):
        target = self.target_input.text()
        if not target: return
        
        self.log_area.clear()
        self.start_btn.setEnabled(False)
        self.start_btn.setText("追踪中...")
        
        self.worker = TracerouteWorker(target)
        self.worker.log_signal.connect(self.log_area.append)
        self.worker.finished_signal.connect(self.on_finish)
        self.worker.start()

    def on_finish(self):
        self.start_btn.setEnabled(True)
        self.start_btn.setText("开始追踪")