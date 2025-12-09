from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, QProgressBar,
                             QGroupBox, QFormLayout, QSpinBox, QFileDialog, QMessageBox)
from PyQt6.QtCore import QThread, pyqtSignal, Qt
import socket
import ipaddress
import requests
import concurrent.futures
import subprocess
import sys
import json
import csv
import time
import traceback

class CameraScanWorker(QThread):
    result_signal = pyqtSignal(dict)
    progress_signal = pyqtSignal(int)
    finished_signal = pyqtSignal()
    log_signal = pyqtSignal(str)
    
    def __init__(self, networks, concurrency=50, whitelist=None, delay_ms=0):
        super().__init__()
        self.networks = networks
        self.concurrency = concurrency
        self.whitelist = whitelist or []
        self.delay_ms = delay_ms
        self.is_running = True

    def run(self):
        print("DEBUG: Worker thread started")
        hosts = []
        try:
            # Parse multiple networks
            net_list = [n.strip() for n in self.networks.split(',') if n.strip()]
            for net_str in net_list:
                try:
                    print(f"DEBUG: Parsing network {net_str}")
                    self.log_signal.emit(f"Parsing network {net_str}...")
                    net = ipaddress.ip_network(net_str, strict=False)
                    
                    # Safety check for large networks
                    if net.num_addresses > 65536:
                         self.log_signal.emit(f"Warning: Network {net_str} is too large ({net.num_addresses} hosts). Skipping to prevent memory overflow.")
                         continue

                    for ip in net.hosts():
                        if not self.is_running: break
                        if str(ip) not in self.whitelist:
                            hosts.append(str(ip))
                except ValueError:
                    self.log_signal.emit(f"Invalid network format: {net_str}")
        except Exception as e:
            error_msg = f"Error parsing networks: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            self.log_signal.emit(f"Error parsing networks: {str(e)}")
            self.finished_signal.emit()
            return

        total = len(hosts)
        print(f"DEBUG: Total hosts to scan: {total}")
        if total == 0:
            self.log_signal.emit("No hosts to scan.")
            self.finished_signal.emit()
            return
            
        self.log_signal.emit(f"Starting scan for {total} hosts with {self.concurrency} threads...")
        
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.concurrency) as executor:
                # First pass: Ping/Port check
                future_to_ip = {executor.submit(self.scan_host, ip): ip for ip in hosts}
                
                completed = 0
                for future in concurrent.futures.as_completed(future_to_ip):
                    if not self.is_running:
                        executor.shutdown(wait=False, cancel_futures=True)
                        break
                        
                    ip = future_to_ip[future]
                    try:
                        result = future.result()
                        if result:
                            self.result_signal.emit(result)
                    except Exception as e:
                        print(f"DEBUG: Error scanning {ip}: {e}")
                    
                    completed += 1
                    self.progress_signal.emit(int(completed / total * 100))
        except Exception as e:
            print(f"DEBUG: ThreadPoolExecutor error: {e}")
            self.log_signal.emit(f"Critical scan error: {str(e)}")
                
        self.finished_signal.emit()
        print("DEBUG: Worker thread finished")

    def scan_host(self, ip):
        try:
            if self.delay_ms > 0:
                time.sleep(self.delay_ms / 1000.0)

            # Step 1: ICMP Ping (L3 check)
            if not self.ping_host(ip):
                return None
            
            # Step 2: Check common camera ports
            # 554 (RTSP), 80 (HTTP), 8080 (HTTP-Alt), 8000 (Hikvision), 37777 (Dahua), 443 (HTTPS)
            open_ports = []
            vendor_guesses = []
            
            ports_to_check = [
                (554, "RTSP"), 
                (80, "HTTP"), 
                (443, "HTTPS"), 
                (8000, "Hikvision-SDK"), 
                (37777, "Dahua-RPC"),
                (8080, "HTTP-Alt")
            ]
            
            for port, label in ports_to_check:
                if self.check_port(ip, port):
                    open_ports.append(f"{port}({label})")
                    if port == 8000: vendor_guesses.append("Hikvision")
                    if port == 37777: vendor_guesses.append("Dahua")
                    if port == 554: vendor_guesses.append("RTSP Device")

            if not open_ports:
                return None # Not a camera or relevant device
            
            # Step 3: Deep Identify (HTTP/RTSP)
            info_details = []
            final_vendor = "Unknown"
            
            # Priority 1: Check HTTP for headers/title
            if 80 in [p[0] for p in ports_to_check if self.check_port(ip, p[0])]:
                v, i = self.check_http(ip, 80)
                if v: 
                    final_vendor = v
                    info_details.append(i)
            
            # Priority 2: Check HTTPS
            if final_vendor == "Unknown" and 443 in [p[0] for p in ports_to_check if self.check_port(ip, p[0])]:
                 v, i = self.check_http(ip, 443, scheme="https")
                 if v:
                     final_vendor = v
                     info_details.append(i)
            
            # Priority 3: RTSP only
            if final_vendor == "Unknown" and "RTSP Device" in vendor_guesses:
                final_vendor = "Generic Camera (RTSP)"
            
            # Merge Guesses
            if final_vendor == "Unknown" and vendor_guesses:
                final_vendor = f"Possible {vendor_guesses[0]}"
            
            return {
                "ip": ip,
                "vendor": final_vendor,
                "ports": ", ".join(open_ports),
                "details": " | ".join(info_details) if info_details else "Port Match"
            }
        except Exception as e:
            print(f"DEBUG: Exception in scan_host for {ip}: {e}")
            return None

    def ping_host(self, ip):
        try:
            if sys.platform == 'win32':
                # -n 1 -w 200 (200ms)
                cmd = ['ping', '-n', '1', '-w', '200', ip]
                creationflags = subprocess.CREATE_NO_WINDOW
                res = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
            else:
                cmd = ['ping', '-c', '1', '-W', '0.2', ip]
                res = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return res == 0
        except Exception as e:
            print(f"DEBUG: Ping failed for {ip}: {e}")
            return False

    def check_port(self, ip, port):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.5) # 500ms timeout
            res = s.connect_ex((ip, port))
            s.close()
            return res == 0
        except:
            return False

    def check_http(self, ip, port, scheme="http"):
        try:
            url = f"{scheme}://{ip}:{port}"
            # Short timeout for headers
            resp = requests.get(url, timeout=1.5, verify=False)
            server = resp.headers.get('Server', '').lower()
            text = resp.text.lower()
            
            # Signatures
            sigs = {
                "hikvision": ["hikvision", "webs", "dvrdvs"],
                "dahua": ["dahua", "nvr", "ipc", "dh-"],
                "uniview": ["uniview"],
                "axis": ["axis"],
                "tp-link": ["tp-link"],
                "onvif": ["onvif"]
            }
            
            detected_vendor = None
            
            # Check Server Header
            for vendor, keywords in sigs.items():
                for kw in keywords:
                    if kw in server:
                        detected_vendor = vendor.capitalize()
                        break
                if detected_vendor: break
            
            # Check Title
            title = ""
            if '<title>' in text:
                start = text.find('<title>') + 7
                end = text.find('</title>')
                title = resp.text[start:end].strip()[:50]
                
                if not detected_vendor:
                    for vendor, keywords in sigs.items():
                        for kw in keywords:
                            if kw in title.lower():
                                detected_vendor = vendor.capitalize()
                                break
            
            # Check ONVIF path if generic
            if not detected_vendor:
                try:
                    # Quick ONVIF service check
                    onvif_url = f"{scheme}://{ip}:{port}/onvif/device_service"
                    r = requests.post(onvif_url, timeout=1)
                    if r.status_code in [200, 401, 500]: # 401 means auth required (service exists)
                        detected_vendor = "ONVIF Device"
                except:
                    pass

            return detected_vendor, f"{scheme.upper()} Server: {server or 'N/A'}, Title: {title}"
            
        except:
            return None, None

    def stop(self):
        self.is_running = False

class CameraDetectWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.scan_results = []
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        # Config Group
        config_group = QGroupBox("扫描配置")
        config_layout = QHBoxLayout()
        
        config_layout.addWidget(QLabel("扫描网段:"))
        self.net_input = QLineEdit()
        self.net_input.setPlaceholderText("例如: 192.168.1.0/24, 10.0.0.0/24")
        self.net_input.setToolTip("支持多个网段，用逗号分隔")
        config_layout.addWidget(self.net_input)
        
        config_layout.addWidget(QLabel("并发数:"))
        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 200)
        self.concurrency_spin.setValue(50)
        config_layout.addWidget(self.concurrency_spin)
        
        config_layout.addWidget(QLabel("间隔(ms):"))
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 5000)
        self.delay_spin.setValue(0)
        self.delay_spin.setToolTip("每个扫描任务之间的延迟，用于限流")
        config_layout.addWidget(self.delay_spin)

        self.scan_btn = QPushButton("开始扫描")
        self.scan_btn.clicked.connect(self.start_scan)
        self.scan_btn.setStyleSheet("background-color: #007acc; color: white; font-weight: bold;")
        config_layout.addWidget(self.scan_btn)
        
        config_group.setLayout(config_layout)
        layout.addWidget(config_group)
        
        # Advanced/Filter
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("白名单 (跳过IP):"))
        self.whitelist_input = QLineEdit()
        self.whitelist_input.setPlaceholderText("例如: 192.168.1.1, 192.168.1.254")
        filter_layout.addWidget(self.whitelist_input)
        
        self.export_btn = QPushButton("导出结果")
        self.export_btn.clicked.connect(self.export_data)
        filter_layout.addWidget(self.export_btn)
        
        layout.addLayout(filter_layout)
        
        # Progress
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        
        # Status Label
        self.status_label = QLabel("准备就绪")
        layout.addWidget(self.status_label)
        
        # Results Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["IP 地址", "设备类型/厂商", "开放端口", "详细信息"])
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        
        self.setLayout(layout)

    def start_scan(self):
        print("DEBUG: Start scan button clicked")
        nets = self.net_input.text()
        if not nets:
            QMessageBox.warning(self, "提示", "请输入扫描网段")
            return
        
        concurrency = self.concurrency_spin.value()
        delay_ms = self.delay_spin.value()
        whitelist = [ip.strip() for ip in self.whitelist_input.text().split(',') if ip.strip()]
        
        self.table.setRowCount(0)
        self.scan_results = []
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("扫描中...")
        self.progress.setValue(0)
        self.status_label.setText("正在初始化扫描任务...")
        
        print(f"DEBUG: Initializing worker with nets={nets}, concurrency={concurrency}")
        self.worker = CameraScanWorker(nets, concurrency, whitelist, delay_ms)
        self.worker.result_signal.connect(self.add_row)
        self.worker.progress_signal.connect(self.progress.setValue)
        self.worker.log_signal.connect(self.status_label.setText)
        self.worker.finished_signal.connect(self.on_finished)
        self.worker.start()
        print("DEBUG: Worker started")

    def add_row(self, data):
        self.scan_results.append(data)
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(data['ip']))
        self.table.setItem(row, 1, QTableWidgetItem(data['vendor']))
        self.table.setItem(row, 2, QTableWidgetItem(data['ports']))
        self.table.setItem(row, 3, QTableWidgetItem(data['details']))

    def on_finished(self):
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("开始扫描")
        self.status_label.setText(f"扫描完成，共发现 {len(self.scan_results)} 个设备")

    def export_data(self):
        if not self.scan_results:
            QMessageBox.information(self, "提示", "没有数据可导出")
            return
            
        file_name, _ = QFileDialog.getSaveFileName(self, "导出结果", "camera_scan_results.csv", "CSV Files (*.csv);;JSON Files (*.json)")
        if not file_name:
            return
            
        try:
            if file_name.endswith('.json'):
                with open(file_name, 'w', encoding='utf-8') as f:
                    json.dump(self.scan_results, f, indent=4, ensure_ascii=False)
            else:
                with open(file_name, 'w', encoding='utf-8', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(["IP", "Vendor", "Ports", "Details"])
                    for item in self.scan_results:
                        writer.writerow([item['ip'], item['vendor'], item['ports'], item['details']])
            
            QMessageBox.information(self, "成功", f"数据已导出至 {file_name}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")