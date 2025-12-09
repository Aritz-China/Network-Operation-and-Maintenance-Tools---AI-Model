from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QTextEdit, QGroupBox, QFormLayout, QLineEdit, QFileDialog, QMessageBox)
from PyQt6.QtCore import QThread, pyqtSignal
import threading
import socket
import struct
import os

# Minimal TFTP Server Implementation (Read-Only/Write Support basic)
# RFC 1350
class TFTPServerWorker(QThread):
    log_signal = pyqtSignal(str)
    
    def __init__(self, root_dir, port=69):
        super().__init__()
        self.root_dir = root_dir
        self.port = port
        self.is_running = False
        self.sock = None

    def run(self):
        self.is_running = True
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.bind(('0.0.0.0', self.port))
            self.log_signal.emit(f"TFTP 服务已启动，监听端口 {self.port}，目录: {self.root_dir}")
            
            while self.is_running:
                try:
                    data, addr = self.sock.recvfrom(1024)
                    # Handle in new thread to allow multiple clients (simplified)
                    threading.Thread(target=self.handle_client, args=(data, addr)).start()
                except OSError:
                    break
        except Exception as e:
            self.log_signal.emit(f"启动失败: {str(e)}")
        finally:
            self.is_running = False

    def stop(self):
        self.is_running = False
        if self.sock:
            self.sock.close()
        self.log_signal.emit("TFTP 服务已停止")

    def handle_client(self, data, addr):
        # Parse RRQ/WRQ
        opcode = struct.unpack('!H', data[:2])[0]
        
        if opcode == 1: # RRQ (Read Request)
            filename = self.extract_filename(data)
            self.log_signal.emit(f"收到下载请求: {filename} 来自 {addr}")
            self.send_file(filename, addr)
        elif opcode == 2: # WRQ (Write Request)
            filename = self.extract_filename(data)
            self.log_signal.emit(f"收到上传请求: {filename} 来自 {addr}")
            self.receive_file(filename, addr)
        else:
            pass # Ignore others for now

    def extract_filename(self, data):
        parts = data[2:].split(b'\0')
        return parts[0].decode('utf-8')

    def send_file(self, filename, addr):
        path = os.path.join(self.root_dir, filename)
        if not os.path.exists(path):
            self.send_error(addr, 1, "File not found")
            return

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            with open(path, 'rb') as f:
                block = 1
                while True:
                    chunk = f.read(512)
                    # Data Packet: Opcode(3) + Block(2) + Data
                    packet = struct.pack('!HH', 3, block) + chunk
                    sock.sendto(packet, addr)
                    
                    # Wait for ACK
                    sock.settimeout(2)
                    try:
                        ack, _ = sock.recvfrom(1024)
                        ack_opcode, ack_block = struct.unpack('!HH', ack[:4])
                        if ack_opcode == 4 and ack_block == block:
                            block += 1
                        else:
                            pass # Retry logic omitted for brevity
                    except socket.timeout:
                        pass # Retry logic omitted
                        
                    if len(chunk) < 512:
                        break
            self.log_signal.emit(f"文件发送完成: {filename}")
        except Exception as e:
            self.log_signal.emit(f"发送出错: {str(e)}")
        finally:
            sock.close()

    def receive_file(self, filename, addr):
        # Basic WRQ Ack
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Send ACK 0
            sock.sendto(struct.pack('!HH', 4, 0), addr)
            
            path = os.path.join(self.root_dir, filename)
            with open(path, 'wb') as f:
                expected_block = 1
                while True:
                    data, server_addr = sock.recvfrom(1024)
                    opcode, block = struct.unpack('!HH', data[:4])
                    
                    if opcode == 3 and block == expected_block:
                        f.write(data[4:])
                        # Send ACK
                        sock.sendto(struct.pack('!HH', 4, block), addr)
                        expected_block += 1
                        
                        if len(data[4:]) < 512:
                            break
            self.log_signal.emit(f"文件接收完成: {filename}")
        except Exception as e:
            self.log_signal.emit(f"接收出错: {str(e)}")
        finally:
            sock.close()

    def send_error(self, addr, code, msg):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        packet = struct.pack('!HH', 5, code) + msg.encode('utf-8') + b'\0'
        sock.sendto(packet, addr)
        sock.close()

class TFTPWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.server_worker = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        # Config
        config_group = QGroupBox("TFTP 服务器配置")
        form = QFormLayout()
        
        path_layout = QHBoxLayout()
        self.root_path = QLineEdit(os.getcwd())
        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.clicked.connect(self.browse_dir)
        path_layout.addWidget(self.root_path)
        path_layout.addWidget(self.browse_btn)
        
        form.addRow("根目录:", path_layout)
        
        self.port_input = QLineEdit("69")
        form.addRow("端口:", self.port_input)
        
        self.start_btn = QPushButton("启动服务")
        self.start_btn.setCheckable(True)
        self.start_btn.clicked.connect(self.toggle_server)
        self.start_btn.setStyleSheet("background-color: #4CAF50; color: white; padding: 10px;")
        
        config_group.setLayout(form)
        layout.addWidget(config_group)
        layout.addWidget(self.start_btn)
        
        # Log
        layout.addWidget(QLabel("运行日志:"))
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        layout.addWidget(self.log_area)
        
        self.setLayout(layout)

    def browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择根目录")
        if d:
            self.root_path.setText(d)

    def toggle_server(self, checked):
        if checked:
            port = int(self.port_input.text())
            root = self.root_path.text()
            if not os.path.exists(root):
                os.makedirs(root)
                
            self.server_worker = TFTPServerWorker(root, port)
            self.server_worker.log_signal.connect(self.log_area.append)
            self.server_worker.start()
            self.start_btn.setText("停止服务")
            self.start_btn.setStyleSheet("background-color: #F44336; color: white; padding: 10px;")
        else:
            if self.server_worker:
                self.server_worker.stop()
                self.server_worker.wait()
            self.start_btn.setText("启动服务")
            self.start_btn.setStyleSheet("background-color: #4CAF50; color: white; padding: 10px;")
