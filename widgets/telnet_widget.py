from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, 
                             QPushButton, QTextEdit, QFormLayout, QGroupBox, 
                             QSpinBox, QMessageBox, QLabel)
from PyQt6.QtCore import QThread, pyqtSignal, Qt
import socket
import time
import select

class TelnetThread(QThread):
    output_signal = pyqtSignal(str)
    connection_signal = pyqtSignal(bool, str)

    def __init__(self, host, port, timeout):
        super().__init__()
        self.host = host
        self.port = port
        self.timeout = timeout
        self.socket = None
        self.is_running = True

    def run(self):
        try:
            self.output_signal.emit(f"正在连接到 {self.host}:{self.port}...\n")
            self.socket = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self.socket.setblocking(0) # Non-blocking for select
            self.connection_signal.emit(True, "连接成功")
            self.output_signal.emit("连接成功。\n")

            while self.is_running:
                ready = select.select([self.socket], [], [], 0.1)
                if ready[0]:
                    data = self.socket.recv(4096)
                    if not data:
                        break
                    # Try decoding with common encodings
                    text = ""
                    try:
                        text = data.decode('utf-8')
                    except UnicodeDecodeError:
                        try:
                            text = data.decode('gbk')
                        except:
                            text = str(data)
                    self.output_signal.emit(text)
                
                time.sleep(0.01)

        except Exception as e:
            self.output_signal.emit(f"\n错误: {str(e)}\n")
            self.connection_signal.emit(False, str(e))
        finally:
            self.close_socket()

    def send_data(self, data):
        if self.socket:
            try:
                self.socket.sendall(data.encode('utf-8'))
            except Exception as e:
                self.output_signal.emit(f"\n发送失败: {str(e)}\n")

    def close_socket(self):
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None

    def stop(self):
        self.is_running = False
        self.close_socket()

class TelnetWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.telnet_thread = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Connection Settings
        settings_group = QGroupBox("Telnet 设置")
        settings_layout = QHBoxLayout()
        
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("IP 地址")
        
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(23)
        
        self.timeout_input = QSpinBox()
        self.timeout_input.setRange(1, 300)
        self.timeout_input.setValue(30)
        self.timeout_input.setSuffix(" 秒")

        settings_layout.addWidget(QLabel("主机:"))
        settings_layout.addWidget(self.host_input)
        settings_layout.addWidget(QLabel("端口:"))
        settings_layout.addWidget(self.port_input)
        settings_layout.addWidget(QLabel("超时:"))
        settings_layout.addWidget(self.timeout_input)
        
        self.connect_btn = QPushButton("连接")
        self.disconnect_btn = QPushButton("断开")
        self.disconnect_btn.setEnabled(False)
        
        settings_layout.addWidget(self.connect_btn)
        settings_layout.addWidget(self.disconnect_btn)
        
        settings_group.setLayout(settings_layout)

        # Terminal Area
        self.terminal_output = QTextEdit()
        self.terminal_output.setReadOnly(True)
        self.terminal_output.setStyleSheet("background-color: #1e1e1e; color: #00ff00; font-family: Consolas;")

        self.cmd_input = QLineEdit()
        self.cmd_input.setPlaceholderText("在此输入命令...")
        self.cmd_input.returnPressed.connect(self.send_command)
        self.cmd_input.setEnabled(False)

        layout.addWidget(settings_group)
        layout.addWidget(self.terminal_output)
        layout.addWidget(self.cmd_input)

        self.setLayout(layout)

        self.connect_btn.clicked.connect(self.start_connection)
        self.disconnect_btn.clicked.connect(self.stop_connection)

    def start_connection(self):
        host = self.host_input.text().strip()
        port = self.port_input.value()
        timeout = self.timeout_input.value()

        if not host:
            QMessageBox.warning(self, "错误", "请输入主机地址")
            return

        self.terminal_output.clear()
        self.telnet_thread = TelnetThread(host, port, timeout)
        self.telnet_thread.output_signal.connect(self.append_output)
        self.telnet_thread.connection_signal.connect(self.on_connection_status)
        self.telnet_thread.start()

        self.connect_btn.setEnabled(False)
        self.disconnect_btn.setEnabled(True)
        self.cmd_input.setEnabled(True)
        self.cmd_input.setFocus()

    def stop_connection(self):
        if self.telnet_thread:
            self.telnet_thread.stop()
            self.telnet_thread.wait()
        
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.cmd_input.setEnabled(False)
        self.terminal_output.append("\n连接已关闭。\n")

    def on_connection_status(self, success, message):
        if not success:
            self.stop_connection()

    def send_command(self):
        cmd = self.cmd_input.text()
        if self.telnet_thread and self.telnet_thread.isRunning():
            self.telnet_thread.send_data(cmd + "\n")
            self.terminal_output.append(f"> {cmd}\n")
            self.cmd_input.clear()

    def append_output(self, text):
        cursor = self.terminal_output.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.terminal_output.setTextCursor(cursor)
        self.terminal_output.insertPlainText(text)
        self.terminal_output.ensureCursorVisible()
