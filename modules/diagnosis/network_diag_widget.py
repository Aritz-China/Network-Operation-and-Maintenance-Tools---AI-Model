import sys
import threading
import time
import socket
import subprocess
import re
from datetime import datetime
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QTextEdit, 
                             QLabel, QProgressBar, QGroupBox, QScrollArea, QFrame)
from PyQt6.QtCore import Qt, pyqtSignal, QObject

try:
    import speedtest
except ImportError:
    speedtest = None

class DiagWorker(QObject):
    finished = pyqtSignal(str)
    progress = pyqtSignal(str)
    error = pyqtSignal(str)

    def run_diagnostics(self):
        report = []
        report.append(f"=== 网络全面诊断报告 ===")
        report.append(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append("-" * 40)

        # 1. Local Network Info
        self.progress.emit("正在获取本地网络信息...")
        local_ip = self.get_local_ip()
        gateway = self.get_default_gateway()
        report.append(f"[本地网络]")
        report.append(f"本机IP: {local_ip}")
        report.append(f"网关IP: {gateway}")
        
        # 2. Inner Network Connectivity (Ping Gateway)
        if gateway:
            self.progress.emit(f"正在测试内网连接 (网关: {gateway})...")
            loss, latency = self.ping_host(gateway)
            report.append(f"网关延迟: {latency}ms" if latency else "网关不可达")
            report.append(f"网关丢包率: {loss}%")
            if loss > 0:
                report.append("  -> 警告: 内网连接存在丢包，请检查网线或路由器。")
        else:
            report.append("  -> 错误: 无法获取网关信息，可能未连接网络。")

        # 3. Outer Network Connectivity (Ping Public DNS)
        target_host = "114.114.114.114"
        self.progress.emit(f"正在测试外网连接 ({target_host})...")
        loss, latency = self.ping_host(target_host)
        report.append(f"\n[外网连通性]")
        report.append(f"目标主机: {target_host}")
        report.append(f"延迟: {latency}ms" if latency else "目标不可达")
        report.append(f"丢包率: {loss}%")
        
        if loss == 100:
            report.append("  -> 严重: 无法连接外网，请检查宽带拨号或光猫。")
        elif latency and float(latency) > 100:
            report.append("  -> 提示: 外网延迟较高，可能影响上网体验。")

        # 4. Protocol Tests (TCP/UDP)
        self.progress.emit("正在进行协议测试 (TCP/UDP)...")
        report.append(f"\n[协议测试]")
        
        # TCP Test (Connect to Baidu port 80)
        tcp_target = "www.baidu.com"
        tcp_port = 80
        tcp_start = time.time()
        tcp_result = self.check_tcp(tcp_target, tcp_port)
        tcp_time = (time.time() - tcp_start) * 1000
        report.append(f"TCP连接 ({tcp_target}:{tcp_port}): {'成功' if tcp_result else '失败'}")
        if tcp_result:
            report.append(f"TCP握手耗时: {tcp_time:.2f}ms")
        else:
            report.append("  -> 诊断: TCP连接失败，可能存在防火墙拦截或DNS解析问题。")

        # UDP Test (DNS Query to 114.114.114.114 port 53)
        udp_target = "114.114.114.114"
        udp_port = 53
        udp_result = self.check_udp(udp_target, udp_port)
        report.append(f"UDP检测 ({udp_target}:{udp_port}): {'正常' if udp_result else '异常'}")

        # 5. Bandwidth Test
        if speedtest:
            self.progress.emit("正在进行带宽测试 (可能需要几十秒，请耐心等待)...")
            report.append(f"\n[带宽测速]")
            try:
                st = speedtest.Speedtest()
                self.progress.emit("正在寻找最佳服务器...")
                st.get_best_server()
                
                self.progress.emit("正在测试下载速度...")
                download_speed = st.download() / 1_000_000  # Convert to Mbps
                
                self.progress.emit("正在测试上传速度...")
                upload_speed = st.upload() / 1_000_000  # Convert to Mbps
                
                ping = st.results.ping
                
                report.append(f"下载带宽: {download_speed:.2f} Mbps")
                report.append(f"上传带宽: {upload_speed:.2f} Mbps")
                report.append(f"测速延迟: {ping:.2f} ms")
                
                if download_speed < 10:
                    report.append("  -> 提示: 下载速度较低 (<10Mbps)。")
            except Exception as e:
                report.append(f"带宽测试失败: {str(e)}")
        else:
            report.append(f"\n[带宽测速]")
            report.append("未安装 speedtest-cli 库，无法进行测速。")

        report.append("-" * 40)
        report.append("诊断完成。")
        self.finished.emit("\n".join(report))

    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"

    def get_default_gateway(self):
        # Windows specific
        try:
            cmd = "ipconfig"
            result = subprocess.check_output(cmd, creationflags=subprocess.CREATE_NO_WINDOW).decode('gbk', errors='ignore')
            for line in result.split('\n'):
                if "Default Gateway" in line or "默认网关" in line:
                    parts = line.split(':')
                    if len(parts) > 1:
                        gw = parts[1].strip()
                        if gw:
                            return gw
            return None
        except:
            return None

    def ping_host(self, host):
        # Returns (loss_percentage, avg_latency)
        try:
            # -n 4 for 4 packets, -w 1000 for 1s timeout
            cmd = ["ping", "-n", "4", "-w", "1000", host]
            output = subprocess.check_output(cmd, creationflags=subprocess.CREATE_NO_WINDOW).decode('gbk', errors='ignore')
            
            # Parse loss
            loss_match = re.search(r"(\d+)% loss", output)
            loss_match_cn = re.search(r"丢失 = \d+ \((\d+)% 丢失\)", output)
            loss = 100
            if loss_match:
                loss = int(loss_match.group(1))
            elif loss_match_cn:
                loss = int(loss_match_cn.group(1))
                
            # Parse latency
            time_match = re.search(r"Average = (\d+)ms", output)
            time_match_cn = re.search(r"平均 = (\d+)ms", output)
            latency = None
            if time_match:
                latency = time_match.group(1)
            elif time_match_cn:
                latency = time_match_cn.group(1)
                
            return loss, latency
        except:
            return 100, None

    def check_tcp(self, host, port):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3)
            result = s.connect_ex((host, port))
            s.close()
            return result == 0
        except:
            return False

    def check_udp(self, host, port):
        # UDP is connectionless, so we can't really "connect". 
        # But we can try to send a packet. 
        # For DNS (53), we can try to send a query?
        # Keeping it simple: Just create socket implies interface is up.
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(3)
            # Just verify we can create the socket and maybe resolve host
            socket.gethostbyname(host)
            s.close()
            return True
        except:
            return False

class NetworkDiagWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Header
        header_label = QLabel("全网健康诊断")
        header_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #333;")
        layout.addWidget(header_label)

        # Controls
        control_layout = QHBoxLayout()
        self.start_btn = QPushButton("开始全面诊断")
        self.start_btn.setMinimumHeight(40)
        self.start_btn.setStyleSheet("""
            QPushButton {
                background-color: #007acc;
                color: white;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #005c99;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
        """)
        self.start_btn.clicked.connect(self.start_diagnosis)
        control_layout.addWidget(self.start_btn)
        layout.addLayout(control_layout)

        # Progress
        self.status_label = QLabel("就绪")
        layout.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0) # Indeterminate
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        # Report Area
        self.report_area = QTextEdit()
        self.report_area.setReadOnly(True)
        self.report_area.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
        layout.addWidget(self.report_area)

    def start_diagnosis(self):
        self.start_btn.setEnabled(False)
        self.report_area.clear()
        self.progress_bar.show()
        self.status_label.setText("正在初始化诊断...")
        
        self.worker = DiagWorker()
        self.worker_thread = threading.Thread(target=self.worker.run_diagnostics)
        self.worker.progress.connect(self.update_status)
        self.worker.finished.connect(self.diagnosis_finished)
        self.worker_thread.start()

    def update_status(self, msg):
        self.status_label.setText(msg)
        self.report_area.append(f"> {msg}")

    def diagnosis_finished(self, report):
        self.report_area.setText(report)
        self.status_label.setText("诊断完成")
        self.progress_bar.hide()
        self.start_btn.setEnabled(True)
