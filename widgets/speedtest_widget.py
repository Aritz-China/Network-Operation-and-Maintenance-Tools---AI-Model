from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QTableWidget, QTableWidgetItem, 
                             QComboBox, QLineEdit, QTabWidget, QMessageBox, 
                             QHeaderView, QGroupBox, QSpinBox, QFormLayout, 
                             QTextEdit, QFileDialog, QCheckBox, QProgressBar)
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QTimer
import socket
import time
import threading
import statistics
import csv
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from widgets.database import DatabaseManager

try:
    import speedtest
except ImportError:
    speedtest = None

# --- External Speed Test ---
class ServerListThread(QThread):
    servers_signal = pyqtSignal(list)
    error_signal = pyqtSignal(str)

    def run(self):
        if not speedtest:
            self.error_signal.emit("speedtest-cli 未安装")
            return
        try:
            st = speedtest.Speedtest()
            st.get_servers()
            # Get top 10 closest servers
            servers = []
            for _, s_list in st.servers.items():
                for s in s_list:
                    servers.append(s)
            
            # Sort by distance
            servers.sort(key=lambda x: x['d'])
            self.servers_signal.emit(servers[:20])
        except Exception as e:
            self.error_signal.emit(str(e))

class ExternalSpeedTestThread(QThread):
    progress_signal = pyqtSignal(str)
    result_signal = pyqtSignal(dict)
    finished_signal = pyqtSignal()
    # New signals for real-time visualization
    stage_signal = pyqtSignal(str) # current stage: init, ping, download, upload
    speed_signal = pyqtSignal(float) # current speed in Mbps

    def __init__(self, server_id=None):
        super().__init__()
        self.server_id = server_id

    def run(self):
        if not speedtest:
            self.progress_signal.emit("错误: 未安装 speedtest-cli 库")
            self.finished_signal.emit()
            return

        try:
            self.stage_signal.emit("init")
            self.progress_signal.emit("正在初始化 Speedtest...")
            st = speedtest.Speedtest()
            
            if self.server_id:
                self.progress_signal.emit(f"正在连接指定服务器 (ID: {self.server_id})...")
                st.get_servers([int(self.server_id)])
            else:
                self.progress_signal.emit("正在寻找最佳服务器...")
                st.get_best_server()
            
            server = st.best
            self.progress_signal.emit(f"已选择服务器: {server['sponsor']} ({server['name']}, {server['country']})")

            # Custom Ping for Jitter/Loss calculation
            self.stage_signal.emit("ping")
            self.progress_signal.emit("正在测算延迟、抖动和丢包率...")
            pings = []
            lost = 0
            total_pings = 10
            host = server['host'].split(':')[0]
            
            for _ in range(total_pings):
                try:
                    t1 = time.time()
                    sock = socket.create_connection((host, 80), timeout=2)
                    t2 = time.time()
                    sock.close()
                    pings.append((t2 - t1) * 1000)
                except:
                    lost += 1
                time.sleep(0.1)
            
            avg_ping = statistics.mean(pings) if pings else 0
            jitter = statistics.stdev(pings) if len(pings) > 1 else 0
            packet_loss = (lost / total_pings) * 100
            
            self.stage_signal.emit("download")
            self.progress_signal.emit("正在测试下载速度...")
            
            # Callback wrapper to emit speed updates
            def download_callback(threads, sizes, start_time):
                total_bytes = sum(sizes)
                duration = time.time() - start_time
                if duration > 0:
                    speed = (total_bytes * 8) / duration / 1_000_000
                    self.speed_signal.emit(speed)
                    
            download = st.download(callback=download_callback) / 1_000_000 # Mbps
            
            self.stage_signal.emit("upload")
            self.progress_signal.emit("正在测试上传速度...")
            
            def upload_callback(threads, sizes, start_time):
                total_bytes = sum(sizes)
                duration = time.time() - start_time
                if duration > 0:
                    speed = (total_bytes * 8) / duration / 1_000_000
                    self.speed_signal.emit(speed)
                    
            upload = st.upload(callback=upload_callback) / 1_000_000 # Mbps
            
            result = {
                "server": f"{server['sponsor']} ({server['name']})",
                "ping": avg_ping,
                "download": download,
                "upload": upload,
                "jitter": jitter,
                "packet_loss": packet_loss
            }
            
            self.stage_signal.emit("done")
            self.result_signal.emit(result)
            self.progress_signal.emit("测试完成。")
            
        except Exception as e:
            self.progress_signal.emit(f"测试失败: {str(e)}")
        finally:
            self.finished_signal.emit()

# --- Internal Speed Test (Kept as is but imported into new structure) ---
class InternalServerThread(QThread):
    log_signal = pyqtSignal(str)

    def __init__(self, port, protocol):
        super().__init__()
        self.port = port
        self.protocol = protocol
        self.is_running = True
        self.server_socket = None

    def run(self):
        try:
            if self.protocol == "TCP":
                self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            else:
                self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            
            self.server_socket.bind(('0.0.0.0', self.port))
            
            if self.protocol == "TCP":
                self.server_socket.listen(1)
                self.log_signal.emit(f"TCP 服务器监听端口 {self.port}...")
                
                while self.is_running:
                    try:
                        self.server_socket.settimeout(1.0)
                        client, addr = self.server_socket.accept()
                        self.log_signal.emit(f"客户端 {addr} 已连接")
                        
                        total_bytes = 0
                        start_time = time.time()
                        
                        while self.is_running:
                            data = client.recv(1024*1024)
                            if not data:
                                break
                            total_bytes += len(data)
                            
                            if time.time() - start_time >= 1:
                                speed = (total_bytes * 8) / (time.time() - start_time) / 1_000_000
                                self.log_signal.emit(f"接收速度: {speed:.2f} Mbps")
                                total_bytes = 0
                                start_time = time.time()
                        
                        client.close()
                    except socket.timeout:
                        continue
                    except Exception as e:
                        self.log_signal.emit(f"连接错误: {e}")
            
            else: # UDP
                self.log_signal.emit(f"UDP 服务器监听端口 {self.port}...")
                while self.is_running:
                    try:
                        self.server_socket.settimeout(1.0)
                        data, addr = self.server_socket.recvfrom(65535)
                    except socket.timeout:
                        continue
                        
        except Exception as e:
            self.log_signal.emit(f"服务器错误: {e}")
        finally:
            if self.server_socket:
                self.server_socket.close()

    def stop(self):
        self.is_running = False

class InternalClientThread(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()

    def __init__(self, host, port, protocol, duration):
        super().__init__()
        self.host = host
        self.port = port
        self.protocol = protocol
        self.duration = duration
        self.is_running = True

    def run(self):
        try:
            sock = None
            if self.protocol == "TCP":
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.connect((self.host, self.port))
            else:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

            data = b'0' * 1024 * 1024 # 1MB chunk
            start_time = time.time()
            total_bytes = 0
            
            self.log_signal.emit(f"开始向 {self.host}:{self.port} 发送数据 ({self.duration}秒)...")

            while self.is_running and (time.time() - start_time < self.duration):
                if self.protocol == "TCP":
                    sock.sendall(data)
                else:
                    sock.sendto(data[:1400], (self.host, self.port))
                
                total_bytes += len(data) if self.protocol == "TCP" else 1400
                
            end_time = time.time()
            duration = end_time - start_time
            speed = (total_bytes * 8) / duration / 1_000_000
            
            self.log_signal.emit(f"测试完成。平均发送速度: {speed:.2f} Mbps")
            if sock:
                sock.close()
                
        except Exception as e:
            self.log_signal.emit(f"客户端错误: {e}")
        finally:
            self.finished_signal.emit()

    def stop(self):
        self.is_running = False

# --- Main Widget ---
class SpeedTestWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.db = DatabaseManager()
        self.init_ui()
        self.load_history()
        self.load_servers()
        
        self.auto_timer = QTimer()
        self.auto_timer.timeout.connect(self.start_external_test)

    def init_ui(self):
        layout = QVBoxLayout()
        tabs = QTabWidget()

        # External Tab
        ext_widget = QWidget()
        ext_layout = QVBoxLayout()
        
        # Settings Row
        settings_layout = QHBoxLayout()
        self.server_combo = QComboBox()
        self.server_combo.addItem("自动选择最佳服务器", None)
        self.refresh_servers_btn = QPushButton("刷新列表")
        self.refresh_servers_btn.clicked.connect(self.load_servers)
        
        self.auto_check = QCheckBox("定时测速 (分钟):")
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(5, 1440)
        self.interval_spin.setValue(60)
        self.auto_check.stateChanged.connect(self.toggle_auto_test)

        settings_layout.addWidget(QLabel("服务器:"))
        settings_layout.addWidget(self.server_combo, 1)
        settings_layout.addWidget(self.refresh_servers_btn)
        settings_layout.addWidget(self.auto_check)
        settings_layout.addWidget(self.interval_spin)

        # Status & Result
        self.ext_status = QLabel("准备就绪")
        self.ext_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ext_status.setStyleSheet("font-size: 16px; font-weight: bold; margin-bottom: 10px;")
        
        # Visualization: Progress & Gauges
        viz_layout = QVBoxLayout()
        
        # Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #bbb;
                border-radius: 5px;
                text-align: center;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #007acc;
                width: 20px;
            }
        """)
        
        # Real-time Speed Display
        self.rt_speed_label = QLabel("实时速度: 0.00 Mbps")
        self.rt_speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rt_speed_label.setStyleSheet("font-size: 24px; color: #007acc; font-weight: bold; margin: 10px;")

        viz_layout.addWidget(self.progress_bar)
        viz_layout.addWidget(self.rt_speed_label)

        res_layout = QHBoxLayout()
        self.ping_label = QLabel("Ping: -- ms")
        self.jitter_label = QLabel("抖动: -- ms")
        self.loss_label = QLabel("丢包: -- %")
        self.down_label = QLabel("下载: -- Mbps")
        self.up_label = QLabel("上传: -- Mbps")
        
        for lbl in [self.ping_label, self.jitter_label, self.loss_label, self.down_label, self.up_label]:
            lbl.setStyleSheet("font-size: 14px; padding: 10px; background: #333; color: white; border-radius: 5px;")
            res_layout.addWidget(lbl)
        
        self.start_ext_btn = QPushButton("开始外网测速")
        self.start_ext_btn.setStyleSheet("font-size: 16px; padding: 10px; background-color: #007acc; color: white;")
        self.start_ext_btn.clicked.connect(self.start_external_test)
        
        ext_layout.addLayout(settings_layout)
        ext_layout.addWidget(self.ext_status)
        ext_layout.addLayout(viz_layout) # Added viz layout
        ext_layout.addLayout(res_layout)
        ext_layout.addWidget(self.start_ext_btn)
        ext_layout.addStretch()
        ext_widget.setLayout(ext_layout)

        # History Tab
        hist_widget = QWidget()
        hist_layout = QVBoxLayout()
        
        btn_row = QHBoxLayout()
        self.export_csv_btn = QPushButton("导出 CSV")
        self.export_pdf_btn = QPushButton("导出 PDF")
        self.export_csv_btn.clicked.connect(self.export_csv)
        self.export_pdf_btn.clicked.connect(self.export_pdf)
        btn_row.addWidget(self.export_csv_btn)
        btn_row.addWidget(self.export_pdf_btn)
        btn_row.addStretch()

        self.hist_table = QTableWidget()
        self.hist_table.setColumnCount(7)
        self.hist_table.setHorizontalHeaderLabels(["时间", "服务器", "Ping (ms)", "下载 (Mbps)", "上传 (Mbps)", "抖动 (ms)", "丢包 (%)"])
        self.hist_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        
        hist_layout.addLayout(btn_row)
        hist_layout.addWidget(self.hist_table)
        hist_widget.setLayout(hist_layout)

        # Internal Tab
        int_widget = QWidget()
        int_layout = QVBoxLayout()
        
        # Server Control
        server_group = QGroupBox("服务端模式 (在本机启动)")
        server_layout = QHBoxLayout()
        self.server_port = QSpinBox()
        self.server_port.setRange(1024, 65535)
        self.server_port.setValue(5001)
        self.server_proto = QComboBox()
        self.server_proto.addItems(["TCP", "UDP"])
        self.start_server_btn = QPushButton("启动服务器")
        self.start_server_btn.clicked.connect(self.toggle_server)
        
        server_layout.addWidget(QLabel("端口:"))
        server_layout.addWidget(self.server_port)
        server_layout.addWidget(self.server_proto)
        server_layout.addWidget(self.start_server_btn)
        server_group.setLayout(server_layout)
        
        # Client Control
        client_group = QGroupBox("客户端模式 (连接远程)")
        client_layout = QFormLayout()
        self.target_ip = QLineEdit()
        self.target_ip.setPlaceholderText("服务端 IP")
        self.client_port = QSpinBox()
        self.client_port.setRange(1024, 65535)
        self.client_port.setValue(5001)
        self.client_proto = QComboBox()
        self.client_proto.addItems(["TCP", "UDP"])
        self.duration_spin = QSpinBox()
        self.duration_spin.setValue(10)
        self.duration_spin.setSuffix(" 秒")
        
        self.start_client_btn = QPushButton("开始测速")
        self.start_client_btn.clicked.connect(self.start_internal_test)
        
        client_layout.addRow("目标 IP:", self.target_ip)
        client_layout.addRow("目标端口:", self.client_port)
        client_layout.addRow("协议:", self.client_proto)
        client_layout.addRow("持续时间:", self.duration_spin)
        client_layout.addRow(self.start_client_btn)
        client_group.setLayout(client_layout)
        
        self.int_log = QTextEdit()
        self.int_log.setReadOnly(True)
        
        int_layout.addWidget(server_group)
        int_layout.addWidget(client_group)
        int_layout.addWidget(self.int_log)
        int_widget.setLayout(int_layout)

        tabs.addTab(ext_widget, "外网测速")
        tabs.addTab(hist_widget, "历史记录")
        tabs.addTab(int_widget, "内网测速")
        layout.addWidget(tabs)
        self.setLayout(layout)

        self.server_thread = None
        self.client_thread = None
        self.ext_thread = None
        self.list_thread = None

    # --- External Logic ---
    def load_servers(self):
        self.refresh_servers_btn.setEnabled(False)
        self.refresh_servers_btn.setText("加载中...")
        self.list_thread = ServerListThread()
        self.list_thread.servers_signal.connect(self.update_server_list)
        self.list_thread.error_signal.connect(lambda e: QMessageBox.warning(self, "错误", e))
        self.list_thread.finished.connect(lambda: self.refresh_servers_btn.setEnabled(True))
        self.list_thread.finished.connect(lambda: self.refresh_servers_btn.setText("刷新列表"))
        self.list_thread.start()

    def update_server_list(self, servers):
        self.server_combo.clear()
        self.server_combo.addItem("自动选择最佳服务器", None)
        for s in servers:
            name = f"{s['sponsor']} ({s['name']}, {s['country']}) - {s['d']:.2f}km"
            self.server_combo.addItem(name, s['id'])

    def toggle_auto_test(self, state):
        if state == Qt.CheckState.Checked.value:
            interval = self.interval_spin.value() * 60 * 1000
            self.auto_timer.start(interval)
        else:
            self.auto_timer.stop()

    def start_external_test(self):
        self.start_ext_btn.setEnabled(False)
        self.ext_status.setText("正在初始化...")
        self.progress_bar.setValue(0)
        self.rt_speed_label.setText("实时速度: 0.00 Mbps")
        
        server_id = self.server_combo.currentData()
        self.ext_thread = ExternalSpeedTestThread(server_id)
        self.ext_thread.progress_signal.connect(self.ext_status.setText)
        self.ext_thread.result_signal.connect(self.save_ext_result)
        self.ext_thread.finished_signal.connect(lambda: self.start_ext_btn.setEnabled(True))
        self.ext_thread.stage_signal.connect(self.update_stage)
        self.ext_thread.speed_signal.connect(self.update_speed)
        self.ext_thread.start()

    def update_stage(self, stage):
        if stage == "init":
            self.progress_bar.setValue(5)
            self.ext_status.setText("正在连接服务器...")
        elif stage == "ping":
            self.progress_bar.setValue(20)
            self.ext_status.setText("测算延迟与抖动...")
        elif stage == "download":
            self.progress_bar.setValue(50)
            self.ext_status.setText("正在进行下载测试...")
        elif stage == "upload":
            self.progress_bar.setValue(80)
            self.ext_status.setText("正在进行上传测试...")
        elif stage == "done":
            self.progress_bar.setValue(100)
            self.ext_status.setText("测试完成")

    def update_speed(self, speed):
        self.rt_speed_label.setText(f"实时速度: {speed:.2f} Mbps")

    def save_ext_result(self, res):
        self.ping_label.setText(f"Ping: {res['ping']:.1f} ms")
        self.jitter_label.setText(f"抖动: {res['jitter']:.1f} ms")
        self.loss_label.setText(f"丢包: {res['packet_loss']:.1f} %")
        self.down_label.setText(f"下载: {res['download']:.2f} Mbps")
        self.up_label.setText(f"上传: {res['upload']:.2f} Mbps")
        
        # Save to DB
        self.db.add_speedtest_result(res['server'], res['ping'], res['download'], res['upload'], res['jitter'], res['packet_loss'])
        self.load_history()

    def load_history(self):
        rows = self.db.get_speedtest_history()
        self.hist_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            # id, time, server, ping, down, up, jitter, loss
            self.hist_table.setItem(i, 0, QTableWidgetItem(str(row[1])))
            self.hist_table.setItem(i, 1, QTableWidgetItem(str(row[2])))
            self.hist_table.setItem(i, 2, QTableWidgetItem(f"{row[3]:.1f}"))
            self.hist_table.setItem(i, 3, QTableWidgetItem(f"{row[4]:.2f}"))
            self.hist_table.setItem(i, 4, QTableWidgetItem(f"{row[5]:.2f}"))
            self.hist_table.setItem(i, 5, QTableWidgetItem(f"{row[6]:.1f}"))
            self.hist_table.setItem(i, 6, QTableWidgetItem(f"{row[7]:.1f}"))

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出 CSV", "speedtest_history.csv", "CSV Files (*.csv)")
        if path:
            rows = self.db.get_speedtest_history()
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["ID", "时间", "服务器", "Ping(ms)", "下载(Mbps)", "上传(Mbps)", "抖动(ms)", "丢包(%)"])
                writer.writerows(rows)
            QMessageBox.information(self, "成功", "导出成功！")

    def export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出 PDF", "speedtest_report.pdf", "PDF Files (*.pdf)")
        if path:
            c = canvas.Canvas(path, pagesize=letter)
            c.setFont("Helvetica", 12)
            c.drawString(50, 750, "Speedtest Report")
            
            rows = self.db.get_speedtest_history()
            y = 700
            c.setFont("Helvetica", 10)
            headers = ["Time", "Server", "Ping", "Down", "Up", "Jitter", "Loss"]
            x_offsets = [50, 180, 300, 350, 400, 450, 500]
            
            for i, h in enumerate(headers):
                c.drawString(x_offsets[i], y, h)
            
            y -= 20
            for row in rows[:30]: # Limit to first 30 for simplicity in this basic implementation
                if y < 50:
                    c.showPage()
                    y = 750
                
                c.drawString(x_offsets[0], y, str(row[1]))
                c.drawString(x_offsets[1], y, str(row[2])[:20])
                c.drawString(x_offsets[2], y, f"{row[3]:.1f}")
                c.drawString(x_offsets[3], y, f"{row[4]:.1f}")
                c.drawString(x_offsets[4], y, f"{row[5]:.1f}")
                c.drawString(x_offsets[5], y, f"{row[6]:.1f}")
                c.drawString(x_offsets[6], y, f"{row[7]:.1f}")
                y -= 15
                
            c.save()
            QMessageBox.information(self, "成功", "导出成功！")

    # --- Internal Logic ---
    def toggle_server(self):
        if self.server_thread and self.server_thread.isRunning():
            self.server_thread.stop()
            self.server_thread.wait()
            self.start_server_btn.setText("启动服务器")
            self.int_log.append("服务器已停止。")
        else:
            port = self.server_port.value()
            proto = self.server_proto.currentText()
            self.server_thread = InternalServerThread(port, proto)
            self.server_thread.log_signal.connect(self.int_log.append)
            self.server_thread.start()
            self.start_server_btn.setText("停止服务器")

    def start_internal_test(self):
        host = self.target_ip.text().strip()
        if not host:
            QMessageBox.warning(self, "错误", "请输入目标 IP")
            return
            
        port = self.client_port.value()
        proto = self.client_proto.currentText()
        duration = self.duration_spin.value()
        
        self.client_thread = InternalClientThread(host, port, proto, duration)
        self.client_thread.log_signal.connect(self.int_log.append)
        self.client_thread.finished_signal.connect(lambda: self.start_client_btn.setEnabled(True))
        self.start_client_btn.setEnabled(False)
        self.client_thread.start()
