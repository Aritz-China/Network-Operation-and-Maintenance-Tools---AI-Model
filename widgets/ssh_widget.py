from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, 
                             QPushButton, QTextEdit, QFormLayout, QGroupBox, QMessageBox)
from PyQt6.QtCore import QThread, pyqtSignal
import paramiko
import time

class SSHReceiveThread(QThread):
    output_signal = pyqtSignal(str)

    def __init__(self, channel):
        super().__init__()
        self.channel = channel
        self.is_running = True

    def run(self):
        while self.is_running:
            try:
                if self.channel.recv_ready():
                    data = self.channel.recv(1024).decode('utf-8', errors='ignore')
                    if data:
                        self.output_signal.emit(data)
                time.sleep(0.1)
                if self.channel.exit_status_ready():
                    break
            except Exception:
                break

    def stop(self):
        self.is_running = False

class SSHWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.client = None
        self.channel = None
        self.recv_thread = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Connection details
        conn_group = QGroupBox("连接信息")
        form_layout = QFormLayout()
        
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("127.0.0.1")
        self.port_input = QLineEdit("22")
        self.user_input = QLineEdit()
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.EchoMode.Password)

        form_layout.addRow("主机:", self.host_input)
        form_layout.addRow("端口:", self.port_input)
        form_layout.addRow("用户名:", self.user_input)
        form_layout.addRow("密码:", self.pass_input)
        
        conn_group.setLayout(form_layout)

        # Buttons
        btn_layout = QHBoxLayout()
        self.connect_btn = QPushButton("连接")
        self.disconnect_btn = QPushButton("断开")
        self.disconnect_btn.setEnabled(False)
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.disconnect_btn)

        # Terminal Display
        self.terminal_output = QTextEdit()
        self.terminal_output.setReadOnly(True)
        self.terminal_output.setStyleSheet("background-color: black; color: #00FF00; font-family: Consolas, Monospace;")

        # Command Input
        self.cmd_input = QLineEdit()
        self.cmd_input.setPlaceholderText("在此输入命令...")
        self.cmd_input.returnPressed.connect(self.send_command)
        self.cmd_input.setEnabled(False)

        layout.addWidget(conn_group)
        layout.addLayout(btn_layout)
        layout.addWidget(self.terminal_output)
        layout.addWidget(self.cmd_input)

        self.setLayout(layout)

        self.connect_btn.clicked.connect(self.connect_ssh)
        self.disconnect_btn.clicked.connect(self.disconnect_ssh)

    def connect_ssh(self):
        host = self.host_input.text().strip()
        port = self.port_input.text().strip()
        user = self.user_input.text().strip()
        password = self.pass_input.text()

        if not all([host, port, user, password]):
            QMessageBox.warning(self, "错误", "请填写所有字段")
            return

        try:
            self.client = paramiko.SSHClient()
            self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            self.client.connect(hostname=host, port=int(port), username=user, password=password, timeout=10)
            
            self.channel = self.client.invoke_shell()
            
            self.recv_thread = SSHReceiveThread(self.channel)
            self.recv_thread.output_signal.connect(self.append_output)
            self.recv_thread.start()

            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            self.cmd_input.setEnabled(True)
            self.terminal_output.append(f"已连接到 {user}@{host}:{port}\n")
            self.cmd_input.setFocus()

        except Exception as e:
            QMessageBox.critical(self, "连接失败", str(e))

    def disconnect_ssh(self):
        if self.recv_thread:
            self.recv_thread.stop()
            self.recv_thread.wait()
        
        if self.client:
            self.client.close()
        
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.cmd_input.setEnabled(False)
        self.terminal_output.append("\n已断开连接。\n")

    def send_command(self):
        cmd = self.cmd_input.text()
        if self.channel and self.channel.active:
            self.channel.send(cmd + '\n')
            self.cmd_input.clear()

    def append_output(self, text):
        # Move cursor to end
        cursor = self.terminal_output.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.terminal_output.setTextCursor(cursor)
        self.terminal_output.insertPlainText(text)
        self.terminal_output.ensureCursorVisible()
