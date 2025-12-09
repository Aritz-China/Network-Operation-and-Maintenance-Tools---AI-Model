from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QTextEdit, QGroupBox, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QProgressBar)
from PyQt6.QtCore import QThread, pyqtSignal
import socket
import concurrent.futures

class PortScanWorker(QThread):
    result_signal = pyqtSignal(int, str, bool) # port, service, is_open
    finished_signal = pyqtSignal()
    progress_signal = pyqtSignal(int)
    
    def __init__(self, ip, start_port, end_port, concurrency=100):
        super().__init__()
        self.ip = ip
        self.start_port = start_port
        self.end_port = end_port
        self.concurrency = concurrency
        self.is_running = True

    def run(self):
        ports = range(self.start_port, self.end_port + 1)
        total = len(ports)
        if total == 0:
            self.finished_signal.emit()
            return
            
        completed = 0
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            future_to_port = {executor.submit(self.scan_port, port): port for port in ports}
            
            for future in concurrent.futures.as_completed(future_to_port):
                if not self.is_running:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break
                    
                port = future_to_port[future]
                try:
                    result = future.result()
                    if result:
                        self.result_signal.emit(*result)
                except:
                    pass
                
                completed += 1
                self.progress_signal.emit(int(completed / total * 100))
                
        self.finished_signal.emit()

    def scan_port(self, port):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.5)
            res = s.connect_ex((self.ip, port))
            s.close()
            
            if res == 0:
                try:
                    service = socket.getservbyport(port)
                except:
                    service = "unknown"
                return (port, service, True)
        except:
            pass
        return None

    def stop(self):
        self.is_running = False

class PortScanWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        # Controls
        ctrl_layout = QHBoxLayout()
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("IP 地址")
        
        self.port_range = QLineEdit("1-1024")
        self.port_range.setPlaceholderText("端口范围 (如 1-1024)")
        
        self.scan_btn = QPushButton("开始扫描")
        self.scan_btn.clicked.connect(self.start_scan)
        
        ctrl_layout.addWidget(QLabel("IP:"))
        ctrl_layout.addWidget(self.ip_input)
        ctrl_layout.addWidget(QLabel("范围:"))
        ctrl_layout.addWidget(self.port_range)
        ctrl_layout.addWidget(self.scan_btn)
        
        layout.addLayout(ctrl_layout)
        
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        
        # Results
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["端口", "服务", "状态"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        
        self.setLayout(layout)

    def start_scan(self):
        ip = self.ip_input.text()
        ports = self.port_range.text().split('-')
        if len(ports) != 2: return
        
        start = int(ports[0])
        end = int(ports[1])
        
        self.table.setRowCount(0)
        self.scan_btn.setEnabled(False)
        self.progress.setValue(0)
        
        self.worker = PortScanWorker(ip, start, end)
        self.worker.result_signal.connect(self.add_result)
        self.worker.progress_signal.connect(self.progress.setValue)
        self.worker.finished_signal.connect(lambda: self.scan_btn.setEnabled(True))
        self.worker.start()

    def add_result(self, port, service, is_open):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(str(port)))
        self.table.setItem(row, 1, QTableWidgetItem(service))
        self.table.setItem(row, 2, QTableWidgetItem("Open" if is_open else "Closed"))
