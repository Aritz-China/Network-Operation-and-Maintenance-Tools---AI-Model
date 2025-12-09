from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QTableWidget, QTableWidgetItem, 
                             QLineEdit, QProgressBar, QMessageBox, QHeaderView, 
                             QComboBox, QMenu, QApplication)
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QAction, QColor, QBrush
import socket
import time
import requests
import subprocess
import os
import sys
import ipaddress
import concurrent.futures
import struct
import binascii

try:
    from scapy.all import (ARP, Ether, srp, conf, get_if_list, IP, ICMP, sr, 
                           IPv6, ICMPv6EchoRequest, ICMPv6ND_NS)
except ImportError:
    srp = None

# --- Worker for detailed host info (Name, Ports, NetBIOS) ---
class HostEnricher(QThread):
    update_signal = pyqtSignal(str, dict) # ip, info

    def __init__(self, ip):
        super().__init__()
        self.ip = ip

    def run(self):
        info = {}
        
        # 1. NetBIOS (Best for Windows/Samba cross-subnet MAC & Name)
        nb_name, nb_mac, nb_group = self.get_netbios_info(self.ip)
        if nb_mac:
            info['mac'] = nb_mac
            info['vendor'] = self.get_mac_vendor(nb_mac)
        if nb_name:
            info['name'] = nb_name
        if nb_group:
            info['extra'] = f"Workgroup: {nb_group}"

        # 2. Resolve Hostname (DNS) - if NetBIOS failed or want both?
        # DNS name might be different from NetBIOS name.
        try:
            # Set timeout for DNS resolution to avoid long hangs
            socket.setdefaulttimeout(0.5)
            hostname, _, _ = socket.gethostbyaddr(self.ip)
            if 'name' not in info:
                 info['name'] = hostname
            elif info['name'] != hostname:
                 # If we have both, keep NetBIOS as main name (usually simpler) and DNS as extra
                 if 'extra' in info:
                     info['extra'] += f" | DNS: {hostname}"
                 else:
                     info['extra'] = f"DNS: {hostname}"
        except:
            pass

        # 3. OS Fingerprinting (TTL based)
        info['os'] = self.guess_os_ttl(self.ip)

        # 4. Scan Common Ports & Web Info
        common_ports = {
            21: "FTP",
            22: "SSH", 
            23: "Telnet",
            25: "SMTP",
            53: "DNS",
            80: "HTTP",
            110: "POP3",
            135: "RPC",
            139: "NetBIOS",
            143: "IMAP",
            443: "HTTPS",
            445: "SMB",
            1433: "MSSQL",
            3306: "MySQL",
            3389: "RDP",
            5432: "PostgreSQL",
            8080: "HTTP-Alt"
        }
        
        open_services = []
        web_info = []
        
        # Use ThreadPool for parallel port scanning per host
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            future_to_port = {executor.submit(self.check_port, port, service): (port, service) for port, service in common_ports.items()}
            
            for future in concurrent.futures.as_completed(future_to_port):
                port, service = future_to_port[future]
                try:
                    result_service, result_web = future.result()
                    if result_service:
                        open_services.append(result_service)
                    if result_web:
                        web_info.append(result_web)
                except:
                    pass
        
        # Sort services for consistent display? maybe not needed
        info['services'] = ", ".join(sorted(open_services))
        if web_info:
            info['web_info'] = " | ".join(web_info)
            
        self.update_signal.emit(self.ip, info)

    def check_port(self, port, service):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.2) # Fast timeout
            result = s.connect_ex((self.ip, port))
            s.close()
            
            if result == 0:
                web_str = None
                # If HTTP/HTTPS, try to get Server header
                if port in [80, 443, 8080]:
                    scheme = "https" if port == 443 else "http"
                    server_header = self.get_web_info(scheme, port)
                    if server_header:
                        web_str = f"{service}: {server_header}"
                
                return service, web_str
        except:
            pass
        return None, None

    def guess_os_ttl(self, ip):
        # Use system ping to get TTL
        try:
            if sys.platform == 'win32':
                # Windows ping output: "Reply from x.x.x.x: bytes=32 time=10ms TTL=128"
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                output = subprocess.check_output(['ping', '-n', '1', '-w', '200', ip], 
                                                startupinfo=startupinfo, encoding='gbk', errors='ignore')
                if "TTL=" in output:
                    ttl = int(output.split("TTL=")[1].split()[0])
            else:
                # Linux ping output: "64 bytes from x.x.x.x: icmp_seq=1 ttl=64 time=0.04 ms"
                output = subprocess.check_output(['ping', '-c', '1', '-W', '1', ip], encoding='utf-8', errors='ignore')
                if "ttl=" in output:
                    ttl = int(output.split("ttl=")[1].split()[0])
                else:
                    return ""
            
            # Simple heuristic
            if ttl <= 64:
                return "Linux/Unix"
            elif ttl <= 128:
                return "Windows"
            elif ttl <= 255:
                return "Network Device (Cisco/Router)"
            else:
                return f"TTL={ttl}"
        except:
            pass
        return ""

    def get_web_info(self, scheme, port):
        try:
            url = f"{scheme}://{self.ip}:{port}"
            resp = requests.head(url, timeout=0.5, verify=False)
            server = resp.headers.get('Server', '')
            title = ""
            # If server is empty, maybe try GET to find title? (Might be slow)
            if not server:
                 # Fast GET
                 try:
                     resp = requests.get(url, timeout=0.5, verify=False)
                     if '<title>' in resp.text.lower():
                         start = resp.text.lower().find('<title>') + 7
                         end = resp.text.lower().find('</title>')
                         title = resp.text[start:end].strip()[:30] # Limit length
                 except:
                     pass
            
            if server and title:
                return f"{server} ({title})"
            elif server:
                return server
            elif title:
                return title
            return ""
        except:
            return ""

    def get_netbios_info(self, ip):
        try:
            # Construct NetBIOS Node Status Request (UDP 137)
            # Transaction ID: Random (2 bytes)
            # Flags: 0x0010 (Broadcast=0, Recursion desired=0) - actually query is 0x0000
            # Questions: 1
            # Answer RRs: 0
            # Authority RRs: 0
            # Additional RRs: 0
            # Query Name: * (CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA) for Node Status
            
            # Simplified packet construction
            tran_id = b'\x13\x37'
            flags = b'\x00\x00'
            qdcount = b'\x00\x01'
            ancount = b'\x00\x00'
            nscount = b'\x00\x00'
            arcount = b'\x00\x00'
            
            # Query Name: CK... (NetBIOS name for "*")
            # 32 bytes of 'A' (0x41) is typical for wildcard
            # But the encoded form of '*' (0x2A) is:
            # '*' -> 0x2A -> 0x43 0x4B ('CK')
            # Followed by 30 'A's (padding)
            query_name = b'\x20' + b'CK' + b'A' * 30 + b'\x00' 
            
            # Type: NBSTAT (0x0021)
            qtype = b'\x00\x21'
            # Class: IN (0x0001)
            qclass = b'\x00\x01'
            
            packet = tran_id + flags + qdcount + ancount + nscount + arcount + query_name + qtype + qclass
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.3)
            sock.sendto(packet, (ip, 137))
            
            data, addr = sock.recvfrom(1024)
            sock.close()
            
            # Parse Response
            if len(data) > 56:
                num_names = data[56]
                mac_offset = 56 + 1 + (num_names * 18)
                
                mac_fmt = None
                if len(data) >= mac_offset + 6:
                    mac_bytes = data[mac_offset:mac_offset+6]
                    mac_str = binascii.hexlify(mac_bytes).decode().upper()
                    mac_fmt = ":".join([mac_str[i:i+2] for i in range(0, 12, 2)])
                
                name_str = None
                group_str = None
                
                for i in range(num_names):
                    offset = 57 + (i * 18)
                    # Name is 15 bytes + 1 byte type + 2 bytes flags
                    raw_name = data[offset:offset+15].strip()
                    type_byte = data[offset+15]
                    flags = struct.unpack('>H', data[offset+16:offset+18])[0]
                    
                    try:
                        decoded_name = raw_name.decode('ascii', errors='ignore').strip()
                    except:
                        continue
                        
                    # Group Flag is 0x8000 (1000...)
                    is_group = (flags & 0x8000)
                    
                    if not is_group and type_byte == 0x00: # Workstation Service
                        name_str = decoded_name
                    elif not is_group and type_byte == 0x20: # File Server Service
                         if not name_str: name_str = decoded_name
                    elif is_group and type_byte == 0x00: # Domain/Workgroup
                        group_str = decoded_name
                            
                return name_str, mac_fmt, group_str

        except Exception as e:
            pass
            
        return None, None, None

    def get_mac_vendor(self, mac):
        if not mac or len(mac) < 8: return ""
        oui = mac.replace(":", "").replace("-", "").upper()[:6]
        common_vendors = {
            "000C29": "VMware", "005056": "VMware", "00155D": "Microsoft",
            "B827EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi", "E45F01": "Raspberry Pi",
            "D83ADD": "TP-Link", "F4F26D": "TP-Link", "147590": "TP-Link",
            "001A11": "Google", "F0D5BF": "Intel", "00E04C": "Realtek",
            "50EB71": "HP", "1831BF": "ASUS", "049226": "ASUS",
            "F07959": "Apple", "BC926B": "Apple", "88E9FE": "Apple",
            "A483E7": "Apple", "D850E6": "ASUS", "FC3497": "ASUS"
        }
        
        if oui in common_vendors:
            return common_vendors[oui]
            
        try:
            # Online lookup with very short timeout
            response = requests.get(f"https://api.macvendors.co/{mac}", timeout=1)
            if response.status_code == 200:
                return response.text.strip()
        except:
            pass
        return "未知 (Unknown)"

# --- Main Discovery Thread ---
class ScanThread(QThread):
    result_signal = pyqtSignal(dict)
    finished_signal = pyqtSignal()
    error_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(int)

    def __init__(self, target_ip, interface=None):
        super().__init__()
        self.target_ip = target_ip
        self.interface = interface
        self.is_running = True

    def run(self):
        if not srp:
            self.error_signal.emit("Scapy 未安装")
            return

        try:
            # Check if target is IPv6
            is_ipv6 = False
            try:
                ip_obj = ipaddress.ip_network(self.target_ip, strict=False)
                is_ipv6 = (ip_obj.version == 6)
            except ValueError:
                # If not a valid network/ip, try simple heuristic or let Scapy handle
                if ':' in self.target_ip:
                    is_ipv6 = True

            if is_ipv6:
                self.scan_ipv6()
            else:
                self.scan_ipv4()
            
        except Exception as e:
            self.error_signal.emit(str(e))
        
        self.finished_signal.emit()

    def scan_ipv4(self):
        # 1. ARP Scan (Layer 2) - Best for local network (Gets MAC)
        # 2. System Ping (Layer 3) - Best for reliability and cross-subnet
        
        discovered_hosts = {} # IP -> {mac, vendor}

        kwargs = {'timeout': 2, 'verbose': False, 'retry': 1}
        if self.interface:
            kwargs['iface'] = self.interface
        elif conf.iface:
             kwargs['iface'] = conf.iface

        # --- Step 1: ARP Scan (Try to get MACs for local devices) ---
        try:
            # Only perform ARP scan if target looks like a local network or specific IP
            # For broad cross-subnet scanning, ARP might be slow or useless, but we keep it for MAC info
            ans_arp, _ = srp(Ether(dst="ff:ff:ff:ff:ff:ff")/ARP(pdst=self.target_ip), **kwargs)
            for _, received in ans_arp:
                if not self.is_running: break
                ip = received.psrc
                mac = received.hwsrc
                discovered_hosts[ip] = {
                    "ip": ip,
                    "mac": mac,
                    "vendor": self.get_mac_vendor(mac)
                }
        except Exception as e:
            # ARP might fail on some non-ethernet interfaces or VPNs, ignore and try Ping
            pass

        if not self.is_running: return

        # --- Step 2: System Ping (Cross-Platform & Cross-Subnet) ---
        # Generate list of IPs to ping
        ips_to_scan = []
        try:
            # Handle CIDR or single IP
            net = ipaddress.ip_network(self.target_ip, strict=False)
            if net.num_addresses > 1024:
                # Limit to avoid too many threads/time
                self.error_signal.emit(f"网段太大 ({net.num_addresses} IPs). 仅支持 /22 及以下网段.")
                return
            
            for ip in net.hosts():
                ips_to_scan.append(str(ip))
            
            # Also include network address and broadcast if user really wants? No, hosts() is fine.
            if net.num_addresses == 1: # Single IP
                 ips_to_scan.append(str(net.network_address))

        except ValueError:
            # Maybe just a single IP string
            ips_to_scan.append(self.target_ip)

        # Remove already found IPs from ARP to save time? 
        # Actually, ARP found implies active. We might skip pinging them.
        # But if we want to confirm, we can ping. Let's skip to save time.
        ips_to_scan = [ip for ip in ips_to_scan if ip not in discovered_hosts]
        
        total_ips = len(ips_to_scan)
        if total_ips == 0:
            # Just emit ARP results
            self.emit_results(discovered_hosts)
            return

        # Use ThreadPool for fast parallel ping
        max_workers = min(200, total_ips + 1)
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_ip = {executor.submit(self.ping_host, ip): ip for ip in ips_to_scan}
            
            completed_count = 0
            for future in concurrent.futures.as_completed(future_to_ip):
                if not self.is_running:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break
                
                ip = future_to_ip[future]
                is_alive = future.result()
                
                if is_alive:
                     discovered_hosts[ip] = {
                        "ip": ip,
                        "mac": "N/A (跨网段/无法获取)",
                        "vendor": ""
                    }
                
                completed_count += 1
                # Progress calculation: ARP part counts for 20%, Ping part for 80%?
                # Simplified: just update progress based on ping completion
                self.progress_signal.emit(int(completed_count / total_ips * 100))

        # Emit all results
        self.emit_results(discovered_hosts)

    def ping_host(self, ip):
        # System ping
        # Windows: -n 1 -w 200 (200ms timeout)
        # Linux/Mac: -c 1 -W 0.2
        
        if not self.is_running: return False
        
        try:
            if sys.platform == 'win32':
                # Create startupinfo to hide console window
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                
                cmd = ['ping', '-n', '1', '-w', '200', ip]
                res = subprocess.call(cmd, startupinfo=startupinfo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                cmd = ['ping', '-c', '1', '-W', '0.2', ip]
                res = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            return res == 0
        except:
            return False

    def emit_results(self, discovered_hosts):
        # Sort by IP
        sorted_ips = sorted(discovered_hosts.keys(), key=lambda ip: ipaddress.IPv4Address(ip) if ip.count('.')==3 else ip)
        
        total = len(sorted_ips)
        for i, ip in enumerate(sorted_ips):
            if not self.is_running: break
            self.result_signal.emit(discovered_hosts[ip])
            # self.progress_signal.emit(100) # Done

    def scan_ipv6(self):
        kwargs = {'timeout': 2, 'verbose': False, 'retry': 1}
        if self.interface:
            kwargs['iface'] = self.interface

        # IPv6 Neighbor Discovery (Link-Local)
        # Use multicast to find local nodes
        # If target is a specific address/range, use Echo Request
        
        target_is_multicast = (self.target_ip.lower() == "ff02::1")
        
        # Prepare kwargs for sr() - remove 'iface' as it causes warnings in L3 scan
        kwargs_sr = kwargs.copy()
        if 'iface' in kwargs_sr:
            del kwargs_sr['iface']

        try:
            if target_is_multicast:
                # Neighbor Solicitation to all nodes
                # Note: Scapy IPv6 support might vary by OS
                ans, _ = srp(Ether(dst="33:33:00:00:00:01")/IPv6(dst="ff02::1")/ICMPv6ND_NS(tgt="ff02::1"), **kwargs)
                # This logic is tricky for generic "scan local". 
                # Simpler: Ping the all-nodes multicast address
                ans, _ = sr(IPv6(dst="ff02::1")/ICMPv6EchoRequest(), **kwargs_sr)
            else:
                # Unicast/Range Ping
                ans, _ = sr(IPv6(dst=self.target_ip)/ICMPv6EchoRequest(), **kwargs_sr)
                
            total = len(ans)
            for i, (_, received) in enumerate(ans):
                if not self.is_running: break
                ip = received.src
                # MAC is harder to get from L3 IPv6 response easily in cross-platform way via Scapy 'sr'
                # We'll focus on IP presence
                self.result_signal.emit({
                    "ip": ip,
                    "mac": "IPv6",
                    "vendor": ""
                })
                self.progress_signal.emit(int((i + 1) / total * 100))

        except Exception as e:
            self.error_signal.emit(f"IPv6 Error: {str(e)}")


    def stop(self):
        self.is_running = False

    def get_mac_vendor(self, mac):
        if not mac or len(mac) < 8: return ""
        oui = mac.replace(":", "").replace("-", "").upper()[:6]
        common_vendors = {
            "000C29": "VMware", "005056": "VMware", "00155D": "Microsoft",
            "B827EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi", "E45F01": "Raspberry Pi",
            "D83ADD": "TP-Link", "F4F26D": "TP-Link", "147590": "TP-Link",
            "001A11": "Google", "F0D5BF": "Intel", "00E04C": "Realtek",
            "50EB71": "HP", "1831BF": "ASUS", "049226": "ASUS",
            "F07959": "Apple", "BC926B": "Apple", "88E9FE": "Apple",
            "A483E7": "Apple", "D850E6": "ASUS", "FC3497": "ASUS"
        }
        
        if oui in common_vendors:
            return common_vendors[oui]
            
        try:
            # Online lookup with very short timeout to avoid delay
            response = requests.get(f"https://api.macvendors.co/{mac}", timeout=1)
            if response.status_code == 200:
                return response.text.strip()
        except:
            pass
        return "未知 (Unknown)"

# --- Main Widget ---
class ScanWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.scan_thread = None
        self.enrichers = []
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Top Controls
        control_layout = QHBoxLayout()
        
        self.iface_combo = QComboBox()
        self.refresh_interfaces()

        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("输入网段 (IPv4 CIDR) 或 IPv6 地址")
        local_ip = self.get_local_ip()
        if local_ip:
            base_ip = ".".join(local_ip.split(".")[:3]) + ".0/24"
            self.ip_input.setText(base_ip)

        self.scan_btn = QPushButton("扫描")
        self.scan_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        self.scan_btn.clicked.connect(self.start_scan)
        
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setStyleSheet("background-color: #f44336; color: white;")
        self.stop_btn.clicked.connect(self.stop_scan)
        self.stop_btn.setEnabled(False)
        
        self.ipv6_btn = QPushButton("扫描本地 IPv6")
        self.ipv6_btn.setToolTip("扫描本地链路上的所有 IPv6 节点 (ff02::1)")
        self.ipv6_btn.clicked.connect(self.scan_local_ipv6)

        control_layout.addWidget(QLabel("网卡:"))
        control_layout.addWidget(self.iface_combo)
        control_layout.addWidget(QLabel("目标:"))
        control_layout.addWidget(self.ip_input)
        control_layout.addWidget(self.scan_btn)
        control_layout.addWidget(self.ipv6_btn)
        control_layout.addWidget(self.stop_btn)

        # Table
        self.table = QTableWidget()
        # Columns: Status, Name, IP, MAC, Vendor, OS, Services, Web Info, Extra
        columns = ["状态", "名称", "IP", "MAC 地址", "制造商", "操作系统", "开放服务", "Web 信息", "备注"]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch) # Name
        self.table.setColumnWidth(0, 50)  # Status
        self.table.setColumnWidth(2, 120) # IP
        self.table.setColumnWidth(3, 130) # MAC
        self.table.setColumnWidth(4, 150) # Vendor
        self.table.setColumnWidth(5, 100) # OS
        self.table.setColumnWidth(6, 150) # Services
        self.table.setColumnWidth(7, 150) # Web Info
        
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)
        
        # Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)

        layout.addLayout(control_layout)
        layout.addWidget(self.table)
        layout.addWidget(self.progress_bar)
        
        self.setLayout(layout)

    def refresh_interfaces(self):
        self.iface_combo.clear()
        if srp:
            try:
                found = False
                for iface in conf.ifaces.values():
                    display_name = f"{iface.name} ({iface.description})"
                    if iface.ip:
                         display_name += f" [{iface.ip}]"
                    self.iface_combo.addItem(display_name, iface.name)
                    found = True
                if not found:
                    ifaces = get_if_list()
                    for iface in ifaces:
                        self.iface_combo.addItem(str(iface), str(iface))
            except:
                self.iface_combo.addItem("Default")
        else:
            self.iface_combo.addItem("Scapy Unavailable")

    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return None
            
    def scan_local_ipv6(self):
        self.ip_input.setText("ff02::1")
        self.start_scan()

    def start_scan(self):
        target = self.ip_input.text().strip()
        if not target:
            QMessageBox.warning(self, "警告", "请输入扫描目标")
            return
            
        iface = self.iface_combo.currentData()
        if not iface:
            iface = self.iface_combo.currentText()

        self.table.setRowCount(0)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.scan_btn.setEnabled(False)
        self.ipv6_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        
        # Clear old enrichers
        for e in self.enrichers:
            if e.isRunning():
                e.terminate()
        self.enrichers = []

        self.scan_thread = ScanThread(target, interface=iface)
        self.scan_thread.result_signal.connect(self.add_row)
        self.scan_thread.finished_signal.connect(self.scan_finished)
        self.scan_thread.error_signal.connect(lambda e: QMessageBox.critical(self, "错误", e))
        self.scan_thread.progress_signal.connect(self.progress_bar.setValue)
        self.scan_thread.start()

    def stop_scan(self):
        if self.scan_thread:
            self.scan_thread.stop()
        for e in self.enrichers:
            e.terminate()

    def scan_finished(self):
        self.scan_btn.setEnabled(True)
        self.ipv6_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress_bar.setVisible(False)
        if self.table.rowCount() == 0:
             QMessageBox.information(self, "提示", "未发现在线设备")

    def add_row(self, data):
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        # Status Icon
        status_item = QTableWidgetItem("🟢")
        status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        status_item.setForeground(QBrush(QColor("green")))
        
        self.table.setItem(row, 0, status_item)
        self.table.setItem(row, 1, QTableWidgetItem("扫描中..."))
        self.table.setItem(row, 2, QTableWidgetItem(data['ip']))
        self.table.setItem(row, 3, QTableWidgetItem(data['mac']))
        self.table.setItem(row, 4, QTableWidgetItem(data['vendor']))
        self.table.setItem(row, 5, QTableWidgetItem("...")) # OS
        self.table.setItem(row, 6, QTableWidgetItem("...")) # Services
        self.table.setItem(row, 7, QTableWidgetItem(""))    # Web Info
        self.table.setItem(row, 8, QTableWidgetItem(""))    # Extra

        # Start Enricher
        enricher = HostEnricher(data['ip'])
        enricher.update_signal.connect(self.update_host_info)
        self.enrichers.append(enricher)
        enricher.start()

    def update_host_info(self, ip, info):
        # Find row by IP
        for row in range(self.table.rowCount()):
            if self.table.item(row, 2).text() == ip:
                if 'name' in info and info['name']:
                    self.table.setItem(row, 1, QTableWidgetItem(info['name']))
                if 'mac' in info and info['mac']:
                     self.table.setItem(row, 3, QTableWidgetItem(info['mac']))
                if 'vendor' in info and info['vendor']:
                     self.table.setItem(row, 4, QTableWidgetItem(info['vendor']))
                if 'os' in info and info['os']:
                    self.table.setItem(row, 5, QTableWidgetItem(info['os']))
                if 'services' in info:
                    self.table.setItem(row, 6, QTableWidgetItem(info['services']))
                if 'web_info' in info and info['web_info']:
                    self.table.setItem(row, 7, QTableWidgetItem(info['web_info']))
                if 'extra' in info and info['extra']:
                    self.table.setItem(row, 8, QTableWidgetItem(info['extra']))
                break

    def show_context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        if row < 0:
            return
            
        ip = self.table.item(row, 2).text()
        mac = self.table.item(row, 3).text()
        
        menu = QMenu()
        
        # Copy
        copy_ip = QAction(f"复制 IP: {ip}", self)
        copy_ip.triggered.connect(lambda: QApplication.clipboard().setText(ip))
        menu.addAction(copy_ip)
        
        copy_mac = QAction(f"复制 MAC: {mac}", self)
        copy_mac.triggered.connect(lambda: QApplication.clipboard().setText(mac))
        menu.addAction(copy_mac)
        
        menu.addSeparator()
        
        # Services
        rdp_action = QAction("连接 RDP (远程桌面)", self)
        rdp_action.triggered.connect(lambda: self.launch_rdp(ip))
        menu.addAction(rdp_action)
        
        http_action = QAction("打开 HTTP (Web)", self)
        http_action.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(f"http://{ip}")))
        menu.addAction(http_action)
        
        https_action = QAction("打开 HTTPS (Web)", self)
        https_action.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(f"https://{ip}")))
        menu.addAction(https_action)
        
        ftp_action = QAction("打开 FTP", self)
        ftp_action.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(f"ftp://{ip}")))
        menu.addAction(ftp_action)

        smb_action = QAction("打开共享文件夹 (SMB)", self)
        smb_action.triggered.connect(lambda: self.open_smb(ip))
        menu.addAction(smb_action)
        
        menu.addSeparator()
        
        wol_action = QAction("Wake-On-LAN (唤醒)", self)
        wol_action.triggered.connect(lambda: self.send_wol(mac))
        menu.addAction(wol_action)
        
        menu.exec(self.table.mapToGlobal(pos))

    def launch_rdp(self, ip):
        try:
            subprocess.Popen(['mstsc', f'/v:{ip}'])
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法启动 RDP: {e}")

    def open_smb(self, ip):
        try:
            if sys.platform == 'win32':
                os.startfile(f"\\\\{ip}")
            else:
                QDesktopServices.openUrl(QUrl(f"smb://{ip}"))
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法打开共享: {e}")

    def send_wol(self, mac):
        try:
            # Simple WOL magic packet
            if len(mac) == 17:
                sep = mac[2]
                mac_clean = mac.replace(sep, '')
            else:
                mac_clean = mac
                
            data = bytes.fromhex('FF' * 6 + mac_clean * 16)
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(data, ('<broadcast>', 9))
            s.close()
            QMessageBox.information(self, "成功", f"已向 {mac} 发送唤醒包")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"WOL 发送失败: {e}")
