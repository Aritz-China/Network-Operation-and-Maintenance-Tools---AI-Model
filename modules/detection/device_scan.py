import sys
import socket
import ipaddress
import threading
import concurrent.futures
import subprocess
import requests
import re
import time
import json
import csv
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                             QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, 
                             QProgressBar, QGroupBox, QSpinBox, QMessageBox, QComboBox,
                             QCheckBox, QFileDialog)
from PyQt6.QtCore import QThread, pyqtSignal, Qt

# OUI Database (Simplified for target brands)
OUI_DB = {
    "Huawei": ["00:18:82", "00:E0:FC", "04:F9:38", "08:19:A6", "10:1B:54", "20:0B:C7", "28:6E:D4"],
    "H3C": ["00:0F:E2", "00:23:89", "38:22:D6", "5C:DD:70", "80:F6:2E"],
    "TP-Link": ["00:0A:EB", "00:14:78", "00:19:E0", "00:21:8D", "00:23:CD", "14:CF:92", "18:A6:F7"],
    "VMware": ["00:05:69", "00:0C:29", "00:1C:14", "00:50:56"],
    "Synology": ["00:11:32", "00:24:E4"],
    "QNAP": ["00:08:9C", "24:5E:BE"]
}

class DeviceScanWorker(QThread):
    result_signal = pyqtSignal(dict)
    progress_signal = pyqtSignal(int)
    finished_signal = pyqtSignal()
    log_signal = pyqtSignal(str)
    
    def __init__(self, networks, concurrency=50, target_types=None):
        super().__init__()
        self.networks = networks
        self.concurrency = concurrency
        self.target_types = target_types or [] # List of types to include
        self.is_running = True
        self.local_arp_table = {}

    def load_arp_table(self):
        """Parse local ARP table to map IP to MAC (only works for local subnet)"""
        try:
            self.local_arp_table = {}
            cmd = ['arp', '-a']
            if sys.platform == 'win32':
                output = subprocess.check_output(cmd, creationflags=subprocess.CREATE_NO_WINDOW).decode('gbk', errors='ignore')
            else:
                output = subprocess.check_output(cmd).decode('utf-8', errors='ignore')
            
            # Pattern for Windows: 192.168.1.1       00-11-22-33-44-55     dynamic
            # Pattern for Linux: ? (192.168.1.1) at 00:11:22:33:44:55 [ether] on eth0
            
            lines = output.split('\n')
            for line in lines:
                parts = line.split()
                if len(parts) >= 2:
                    ip = parts[0].strip()
                    mac = parts[1].strip().replace('-', ':').upper()
                    # Basic validation
                    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", ip) and len(mac) == 17:
                        self.local_arp_table[ip] = mac
        except Exception as e:
            self.log_signal.emit(f"Warning: Failed to load ARP table: {e}")

    def run(self):
        self.load_arp_table()
        hosts = []
        try:
            net_list = [n.strip() for n in self.networks.split(',') if n.strip()]
            for net_str in net_list:
                try:
                    net = ipaddress.ip_network(net_str, strict=False)
                    if net.num_addresses > 65536:
                        self.log_signal.emit(f"Skipping large network {net_str} (>65k hosts)")
                        continue
                    for ip in net.hosts():
                        if not self.is_running: break
                        hosts.append(str(ip))
                except ValueError:
                    self.log_signal.emit(f"Invalid network: {net_str}")
        except Exception as e:
            self.log_signal.emit(f"Error parsing networks: {e}")
            self.finished_signal.emit()
            return

        total = len(hosts)
        if total == 0:
            self.finished_signal.emit()
            return

        self.log_signal.emit(f"Scanning {total} hosts...")
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            future_to_ip = {executor.submit(self.identify_device, ip): ip for ip in hosts}
            completed = 0
            for future in concurrent.futures.as_completed(future_to_ip):
                if not self.is_running:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break
                
                try:
                    result = future.result()
                    if result:
                        # Filter logic here
                        if self.should_include(result):
                            self.result_signal.emit(result)
                except Exception as e:
                    pass
                
                completed += 1
                self.progress_signal.emit(int(completed / total * 100))
        
        self.finished_signal.emit()

    def should_include(self, result):
        # target_types keys: 'VMware', 'Linux', 'Huawei Switch', 'TP-Link Switch', 'H3C Switch', 'NAS'
        # result['type']
        if not self.target_types:
            return True # If no filter specified, show all (or default behavior)
        
        # Mapping result type to target category
        res_type = result['type']
        res_brand = result['brand']
        
        if 'VMware' in self.target_types and res_type == 'Virtualization' and 'VMware' in res_brand:
            return True
        if 'Linux' in self.target_types and res_type == 'Server/OS' and 'Linux' in res_brand:
            return True
        if 'Huawei Switch' in self.target_types and res_type == 'Switch' and 'Huawei' in res_brand:
            return True
        if 'Tp-link Switch' in self.target_types and res_type == 'Switch' and 'TP-Link' in res_brand:
            return True
        if 'H3C Switch' in self.target_types and res_type == 'Switch' and 'H3C' in res_brand:
            return True
        if 'NAS' in self.target_types and res_type == 'Storage (NAS)':
            return True
            
        return False

    def identify_device(self, ip):
        # 1. Ping Check (TTL)
        ttl = self.ping_host(ip)
        if ttl is None:
            return None # Offline

        # Initial Guess based on TTL
        # Linux/Unix/NAS/Switch (often Linux-based) ~ 64
        # Windows ~ 128
        # Cisco/Network ~ 255
        
        device_info = {
            "ip": ip,
            "mac": self.local_arp_table.get(ip, "Unknown"),
            "type": "Unknown",
            "brand": "Unknown",
            "model": "Unknown",
            "details": f"TTL={ttl}"
        }

        # 2. Check OUI (if MAC available)
        if device_info['mac'] != "Unknown":
            mac_prefix = device_info['mac'][:8]
            for brand, prefixes in OUI_DB.items():
                if any(p in mac_prefix for p in prefixes):
                    device_info['brand'] = brand
                    if brand == "VMware":
                        device_info['type'] = "Virtualization"
                    elif brand in ["Synology", "QNAP"]:
                        device_info['type'] = "Storage (NAS)"
                    elif brand in ["Huawei", "H3C", "TP-Link"]:
                        device_info['type'] = "Switch" # Tentative, could be router/AP
                    break

        # 3. Port Scan & Service Banner
        # Ports: 22(SSH), 23(Telnet), 80(HTTP), 443(HTTPS), 161(SNMP), 902(VMware), 5000(Syno), 8080(Web/Proxy)
        ports = [21, 22, 23, 80, 443, 902, 5000, 8080]
        open_ports = []
        for p in ports:
            if self.check_port(ip, p):
                open_ports.append(p)
        
        device_info['ports'] = str(open_ports)

        # 4. Deep Analysis
        
        # Check VMware
        if 902 in open_ports or (device_info['brand'] == 'VMware'):
            device_info['type'] = "Virtualization"
            device_info['brand'] = "VMware"
            if 443 in open_ports:
                title = self.get_http_title(ip, 443, https=True)
                if "ESXi" in title or "vSphere" in title:
                    device_info['model'] = "ESXi Host"
        
        # Check Web-managed devices (Switches, NAS)
        if device_info['type'] == "Unknown" or device_info['type'] == "Switch":
            web_ports = [p for p in open_ports if p in [80, 443, 8080, 5000]]
            for p in web_ports:
                scheme = "https" if p == 443 else "http"
                title = self.get_http_title(ip, p, https=(p==443))
                server = self.get_http_server(ip, p, https=(p==443))
                
                # Huawei
                if "Huawei" in title or "Huawei" in server:
                    device_info['type'] = "Switch"
                    device_info['brand'] = "Huawei"
                
                # H3C
                if "H3C" in title or "H3C" in server:
                    device_info['type'] = "Switch"
                    device_info['brand'] = "H3C"
                
                # TP-Link
                if "TP-Link" in title or "TP-LINK" in title:
                    device_info['type'] = "Switch"
                    device_info['brand'] = "TP-Link"

                # NAS
                if "Synology" in title or p == 5000:
                    device_info['type'] = "Storage (NAS)"
                    device_info['brand'] = "Synology"
                if "QNAP" in title:
                    device_info['type'] = "Storage (NAS)"
                    device_info['brand'] = "QNAP"
                if "NAS" in title:
                    device_info['type'] = "Storage (NAS)"
        
        # Check SSH/Telnet for Switch vs Linux
        if device_info['type'] == "Unknown" and (22 in open_ports or 23 in open_ports):
            banner = ""
            if 22 in open_ports:
                banner = self.get_ssh_banner(ip)
            
            if "Huawei" in banner or "VRP" in banner:
                device_info['type'] = "Switch"
                device_info['brand'] = "Huawei"
            elif "H3C" in banner:
                device_info['type'] = "Switch"
                device_info['brand'] = "H3C"
            elif "Ubuntu" in banner or "Debian" in banner or "CentOS" in banner:
                device_info['type'] = "Server/OS"
                device_info['brand'] = "Linux"
                device_info['model'] = banner.split(' ')[0] # Simplified
            elif ttl and ttl <= 64:
                 # High probability of Linux if TTL is close to 64 and SSH is open
                 device_info['type'] = "Server/OS"
                 device_info['brand'] = "Linux"
        
        # Final cleanup
        if device_info['type'] == "Unknown" and ttl and ttl <= 64 and 22 in open_ports:
             device_info['type'] = "Server/OS"
             device_info['brand'] = "Linux"

        return device_info

    def ping_host(self, ip):
        try:
            # We need TTL to help guess OS
            if sys.platform == 'win32':
                # Windows ping returns "TTL=xx"
                cmd = ['ping', '-n', '1', '-w', '200', ip]
                creationflags = subprocess.CREATE_NO_WINDOW
                output = subprocess.check_output(cmd, creationflags=creationflags).decode('gbk', errors='ignore')
                if "TTL=" in output:
                    match = re.search(r'TTL=(\d+)', output)
                    if match:
                        return int(match.group(1))
            else:
                # Linux ping
                cmd = ['ping', '-c', '1', '-W', '0.2', ip]
                output = subprocess.check_output(cmd).decode('utf-8', errors='ignore')
                if "ttl=" in output.lower():
                    match = re.search(r'ttl=(\d+)', output.lower())
                    if match:
                        return int(match.group(1))
            return None
        except:
            return None

    def check_port(self, ip, port):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.2)
            res = s.connect_ex((ip, port))
            s.close()
            return res == 0
        except:
            return False

    def get_http_title(self, ip, port, https=False):
        try:
            protocol = "https" if https else "http"
            url = f"{protocol}://{ip}:{port}"
            resp = requests.get(url, timeout=1, verify=False)
            if '<title>' in resp.text.lower():
                start = resp.text.lower().find('<title>') + 7
                end = resp.text.lower().find('</title>')
                return resp.text[start:end].strip()
            return ""
        except:
            return ""

    def get_http_server(self, ip, port, https=False):
        try:
            protocol = "https" if https else "http"
            url = f"{protocol}://{ip}:{port}"
            resp = requests.get(url, timeout=1, verify=False)
            return resp.headers.get('Server', '')
        except:
            return ""

    def get_ssh_banner(self, ip):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1)
            s.connect((ip, 22))
            banner = s.recv(1024).decode('utf-8', errors='ignore')
            s.close()
            return banner.strip()
        except:
            return ""

class DeviceScanWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.scan_results = []
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        # Config Area
        config_group = QGroupBox("扫描配置")
        config_layout = QVBoxLayout()
        
        # Row 1: Network & Concurrency
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("扫描网段:"))
        self.net_input = QLineEdit()
        self.net_input.setPlaceholderText("例如: 192.168.1.0/24")
        self.net_input.setText("192.168.1.0/24")
        row1.addWidget(self.net_input)
        
        row1.addWidget(QLabel("并发数:"))
        self.concurrency_spin = QSpinBox()
        self.concurrency_spin.setRange(1, 200)
        self.concurrency_spin.setValue(50)
        row1.addWidget(self.concurrency_spin)
        config_layout.addLayout(row1)
        
        # Row 2: Target Types Filter
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("目标设备类型:"))
        self.check_vmware = QCheckBox("VMware虚拟化")
        self.check_vmware.setChecked(True)
        self.check_linux = QCheckBox("Linux设备")
        self.check_linux.setChecked(True)
        self.check_huawei = QCheckBox("华为交换机")
        self.check_huawei.setChecked(True)
        self.check_tplink = QCheckBox("Tp-link交换机")
        self.check_tplink.setChecked(True)
        self.check_h3c = QCheckBox("华三交换机")
        self.check_h3c.setChecked(True)
        self.check_nas = QCheckBox("NAS存储")
        self.check_nas.setChecked(True)
        
        row2.addWidget(self.check_vmware)
        row2.addWidget(self.check_linux)
        row2.addWidget(self.check_huawei)
        row2.addWidget(self.check_tplink)
        row2.addWidget(self.check_h3c)
        row2.addWidget(self.check_nas)
        config_layout.addLayout(row2)
        
        # Start Button
        self.scan_btn = QPushButton("开始设备扫描")
        self.scan_btn.setStyleSheet("background-color: #28a745; color: white; font-weight: bold; padding: 5px;")
        self.scan_btn.clicked.connect(self.start_scan)
        config_layout.addWidget(self.scan_btn)
        
        config_group.setLayout(config_layout)
        layout.addWidget(config_group)
        
        # Progress & Status
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.status_label = QLabel("就绪")
        layout.addWidget(self.status_label)
        
        # Results Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["IP 地址", "MAC 地址", "设备类型", "品牌", "型号", "详细信息"])
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        
        # Export
        self.export_btn = QPushButton("导出扫描报告")
        self.export_btn.clicked.connect(self.export_data)
        layout.addWidget(self.export_btn)
        
        self.setLayout(layout)

    def start_scan(self):
        nets = self.net_input.text()
        if not nets:
            QMessageBox.warning(self, "错误", "请输入扫描网段")
            return
            
        # Collect Targets
        targets = []
        if self.check_vmware.isChecked(): targets.append("VMware")
        if self.check_linux.isChecked(): targets.append("Linux")
        if self.check_huawei.isChecked(): targets.append("Huawei Switch")
        if self.check_tplink.isChecked(): targets.append("Tp-link Switch")
        if self.check_h3c.isChecked(): targets.append("H3C Switch")
        if self.check_nas.isChecked(): targets.append("NAS")
        
        if not targets:
            QMessageBox.warning(self, "错误", "请至少选择一种目标设备类型")
            return

        self.table.setRowCount(0)
        self.scan_results = []
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("扫描中...")
        self.progress.setValue(0)
        
        self.worker = DeviceScanWorker(nets, self.concurrency_spin.value(), targets)
        self.worker.result_signal.connect(self.add_row)
        self.worker.progress_signal.connect(self.progress.setValue)
        self.worker.log_signal.connect(self.status_label.setText)
        self.worker.finished_signal.connect(self.on_finished)
        self.worker.start()

    def add_row(self, data):
        self.scan_results.append(data)
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(data['ip']))
        self.table.setItem(row, 1, QTableWidgetItem(data['mac']))
        self.table.setItem(row, 2, QTableWidgetItem(data['type']))
        self.table.setItem(row, 3, QTableWidgetItem(data['brand']))
        self.table.setItem(row, 4, QTableWidgetItem(data['model']))
        self.table.setItem(row, 5, QTableWidgetItem(data['details']))

    def on_finished(self):
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("开始设备扫描")
        self.status_label.setText(f"扫描完成，发现 {len(self.scan_results)} 个符合条件的设备")

    def export_data(self):
        if not self.scan_results:
            return
        fname, _ = QFileDialog.getSaveFileName(self, "导出报告", "device_scan_report.csv", "CSV Files (*.csv)")
        if fname:
            try:
                with open(fname, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f)
                    writer.writerow(["IP", "MAC", "Type", "Brand", "Model", "Details"])
                    for item in self.scan_results:
                        writer.writerow([item['ip'], item['mac'], item['type'], item['brand'], item['model'], item['details']])
                QMessageBox.information(self, "成功", "导出成功")
            except Exception as e:
                QMessageBox.critical(self, "错误", str(e))
