from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QTextEdit, QLineEdit, QComboBox)
from PyQt6.QtCore import QThread, pyqtSignal
import socket
import dns.resolver # Need dnspython, if not fallback to basic

class DNSWorker(QThread):
    result_signal = pyqtSignal(str)
    
    def __init__(self, domain, record_type, server=None):
        super().__init__()
        self.domain = domain
        self.record_type = record_type
        self.server = server

    def run(self):
        try:
            resolver = dns.resolver.Resolver()
            if self.server:
                resolver.nameservers = [self.server]
                
            answers = resolver.resolve(self.domain, self.record_type)
            
            res_str = f"Query: {self.domain} ({self.record_type})\n"
            if self.server: res_str += f"Server: {self.server}\n"
            res_str += "-" * 30 + "\n"
            
            for rdata in answers:
                res_str += f"{rdata}\n"
                
            self.result_signal.emit(res_str)
            
        except ImportError:
            # Fallback to socket if dnspython missing
            try:
                if self.record_type == 'A':
                    ip = socket.gethostbyname(self.domain)
                    self.result_signal.emit(f"{self.domain} -> {ip}")
                else:
                    self.result_signal.emit("错误: 仅安装了基础库，只支持 A 记录查询 (socket). 请 pip install dnspython 支持更多类型。")
            except Exception as e:
                self.result_signal.emit(f"查询失败: {str(e)}")
        except Exception as e:
            self.result_signal.emit(f"查询失败: {str(e)}")

class DNSQueryWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        form = QHBoxLayout()
        self.domain_input = QLineEdit()
        self.domain_input.setPlaceholderText("域名 (如 google.com)")
        
        self.type_combo = QComboBox()
        self.type_combo.addItems(["A", "AAAA", "MX", "NS", "TXT", "CNAME"])
        
        self.server_input = QLineEdit()
        self.server_input.setPlaceholderText("DNS 服务器 (可选, 如 8.8.8.8)")
        
        self.query_btn = QPushButton("查询")
        self.query_btn.clicked.connect(self.query)
        
        form.addWidget(self.domain_input)
        form.addWidget(self.type_combo)
        form.addWidget(self.server_input)
        form.addWidget(self.query_btn)
        
        layout.addLayout(form)
        
        self.result_area = QTextEdit()
        self.result_area.setReadOnly(True)
        layout.addWidget(self.result_area)
        
        self.setLayout(layout)

    def query(self):
        domain = self.domain_input.text()
        rtype = self.type_combo.currentText()
        server = self.server_input.text() if self.server_input.text() else None
        
        self.result_area.clear()
        self.result_area.setText("查询中...")
        
        self.worker = DNSWorker(domain, rtype, server)
        self.worker.result_signal.connect(self.result_area.setText)
        self.worker.start()