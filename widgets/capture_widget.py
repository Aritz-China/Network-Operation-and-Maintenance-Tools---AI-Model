from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QTableWidget, QTableWidgetItem, 
                             QComboBox, QLineEdit, QTabWidget, QMessageBox, 
                             QHeaderView, QSplitter, QTextEdit, QFileDialog,
                             QGroupBox, QFormLayout, QTreeWidget, QTreeWidgetItem)
from PyQt6.QtGui import QFont, QColor, QBrush
from PyQt6.QtCore import QThread, pyqtSignal, QTimer, Qt
import time
import collections
import os
from .packet_parser import PacketParser

try:
    from scapy.all import sniff, wrpcap, rdpcap, get_if_list, IP, TCP, UDP, ICMP, DNS, Raw, Ether, conf
    from scapy.layers.http import HTTP, HTTPRequest, HTTPResponse
except ImportError:
    sniff = None

try:
    import pyqtgraph as pg
except ImportError:
    pg = None

# --- Analysis Helper ---
class PacketAnalyzer:
    def __init__(self):
        self.reset()

    def reset(self):
        self.protocol_counts = collections.defaultdict(int)
        # conversations: key=(src, dst) sorted tuple
        # value={
        #   'packets': total packets,
        #   'bytes': total bytes,
        #   'start_time': timestamp,
        #   'last_time': timestamp,
        #   'protocols': set(),
        #   'src_bytes': 0, # Bytes from key[0] to key[1]
        #   'dst_bytes': 0  # Bytes from key[1] to key[0]
        # }
        self.conversations = collections.defaultdict(lambda: {
            'packets': 0, 
            'bytes': 0, 
            'start_time': 0, 
            'last_time': 0,
            'protocols': set(),
            'src_bytes': 0,
            'dst_bytes': 0
        })
        self.start_time = time.time()
        self.total_bytes = 0
        self.total_packets = 0
        self.traffic_history = collections.deque(maxlen=60) # Last 60 seconds
        self.alerts = []
        self.syn_counts = collections.defaultdict(int)

    def analyze(self, packet):
        size = len(packet)
        self.total_packets += 1
        self.total_bytes += size
        current_time = time.time()

        # Protocol Analysis
        proto = "Other"
        if IP in packet:
            if TCP in packet:
                proto = "TCP"
                # SYN Flood Detection (Simple)
                if packet[TCP].flags == 'S':
                    src = packet[IP].src
                    self.syn_counts[src] += 1
                    if self.syn_counts[src] > 100: # Threshold
                        self.add_alert(f"Potential SYN Flood from {src}", "High")
                        self.syn_counts[src] = 0 # Reset to avoid spam
            elif UDP in packet:
                proto = "UDP"
                if DNS in packet:
                    proto = "DNS"
            elif ICMP in packet:
                proto = "ICMP"
            
            if packet.haslayer(HTTP) or packet.haslayer(HTTPRequest) or packet.haslayer(HTTPResponse):
                proto = "HTTP"
        
        self.protocol_counts[proto] += 1

        # Conversation Analysis
        if IP in packet:
            src = packet[IP].src
            dst = packet[IP].dst
            key = tuple(sorted((src, dst)))
            conv = self.conversations[key]
            
            conv['packets'] += 1
            conv['bytes'] += size
            conv['protocols'].add(proto)
            
            if conv['start_time'] == 0:
                conv['start_time'] = current_time
            conv['last_time'] = current_time
            
            # Directional Bytes
            if src == key[0]:
                conv['src_bytes'] += size
            else:
                conv['dst_bytes'] += size

        # Traffic Rate (handled by periodic timer in widget usually, but we can track bytes here)
        return proto

    def add_alert(self, msg, level):
        timestamp = time.strftime("%H:%M:%S")
        self.alerts.append({"time": timestamp, "msg": msg, "level": level})

# --- Capture Thread ---
class CaptureThread(QThread):
    packet_signal = pyqtSignal(object) # Sends Scapy packet object
    error_signal = pyqtSignal(str)

    def __init__(self, interface, filter_str):
        super().__init__()
        self.interface = interface
        self.filter_str = filter_str
        self.is_running = True

    def run(self):
        if not sniff:
            self.error_signal.emit("Scapy 未安装或无法导入。请安装 'scapy' 和 'npcap'。")
            return

        try:
            # prn is called for every packet. We emit it to be processed in main thread (or separate worker)
            # store=0 to avoid keeping all packets in memory indefinitely
            sniff(iface=self.interface, filter=self.filter_str, prn=self.process_packet, 
                  stop_filter=lambda x: not self.is_running, store=0)
        except Exception as e:
            self.error_signal.emit(f"抓包出错: {str(e)}\n请确保已安装 Npcap 且以管理员身份运行。")

    def process_packet(self, packet):
        if self.is_running:
            self.packet_signal.emit(packet)

    def stop(self):
        self.is_running = False

# --- Main Widget ---
class CaptureWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.analyzer = PacketAnalyzer()
        self.capture_thread = None
        self.packets_buffer = [] # For display
        self.raw_packets = [] # Keep some raw packets for saving
        self.max_packets = 10000 # Limit memory usage
        
        self.init_ui()
        
        # Timers
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_ui_batch)
        self.update_timer.start(1000) # 1 second refresh for stats
        
        self.packet_process_timer = QTimer()
        self.packet_process_timer.timeout.connect(self.process_packet_queue)
        self.packet_process_timer.start(100) # Process queue frequently

        self.packet_queue = collections.deque()
        self.temp_byte_count = 0

    def init_ui(self):
        layout = QVBoxLayout()
        
        # --- Top Controls ---
        control_layout = QHBoxLayout()
        self.iface_combo = QComboBox()
        self.refresh_interfaces()
        
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("过滤器 (如: tcp port 80)")
        
        self.start_btn = QPushButton("开始抓包")
        self.start_btn.setStyleSheet("background-color: #4CAF50; color: white;")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setStyleSheet("background-color: #f44336; color: white;")
        self.stop_btn.setEnabled(False)
        
        self.save_btn = QPushButton("保存 PCAP")
        self.load_btn = QPushButton("加载 PCAP")
        self.export_btn = QPushButton("导出报告")
        self.clear_btn = QPushButton("清空")
        self.guide_btn = QPushButton("新手指南")
        self.guide_btn.setStyleSheet("background-color: #2196F3; color: white;")
        
        control_layout.addWidget(QLabel("网卡:"))
        control_layout.addWidget(self.iface_combo)
        control_layout.addWidget(QLabel("过滤:"))
        control_layout.addWidget(self.filter_input)
        control_layout.addWidget(self.start_btn)
        control_layout.addWidget(self.stop_btn)
        control_layout.addWidget(self.save_btn)
        control_layout.addWidget(self.load_btn)
        control_layout.addWidget(self.export_btn)
        control_layout.addWidget(self.clear_btn)
        control_layout.addWidget(self.guide_btn)
        
        # --- Tabs ---
        self.tabs = QTabWidget()
        
        # Tab 1: Packet List (Real-time)
        self.list_tab = QWidget()
        list_layout = QVBoxLayout()
        self.packet_table = QTableWidget()
        self.packet_table.setColumnCount(7)
        self.packet_table.setHorizontalHeaderLabels(["No.", "时间", "源 IP", "目标 IP", "协议", "长度", "信息"])
        self.packet_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.packet_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.packet_table.cellClicked.connect(self.show_packet_details)
        
        # Detail View (Tabs for Parsed/Hex)
        self.detail_tabs = QTabWidget()
        self.detail_tabs.setMaximumHeight(300)
        
        # Tab 1: Parsed Tree
        self.tree_view = QTreeWidget()
        self.tree_view.setHeaderLabels(["字段", "值", "说明"])
        self.tree_view.setColumnWidth(0, 250)
        self.tree_view.setColumnWidth(1, 300)
        self.tree_view.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        
        # Tab 2: Hex Dump
        self.hex_view = QTextEdit()
        self.hex_view.setReadOnly(True)
        self.hex_view.setFont(QFont("Courier New", 10))
        
        self.detail_tabs.addTab(self.tree_view, "协议解析")
        self.detail_tabs.addTab(self.hex_view, "十六进制")
        
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.packet_table)
        splitter.addWidget(self.detail_tabs)
        
        list_layout.addWidget(splitter)
        self.list_tab.setLayout(list_layout)
        
        # Tab 2: Dashboard (Charts)
        self.stats_tab = QWidget()
        stats_layout = QVBoxLayout()
        if pg:
            # Protocol Pie Chart (Simulated with BarChart for simplicity as Pie is complex in basic pyqtgraph)
            self.proto_plot = pg.PlotWidget(title="协议分布 (Top 5)")
            self.proto_plot.setBackground('w')
            
            # Traffic Rate
            self.rate_plot = pg.PlotWidget(title="实时流量 (KB/s)")
            self.rate_plot.setBackground('w')
            self.rate_plot.setLabel('left', 'KB/s')
            self.rate_plot.setLabel('bottom', 'Time (s)')
            self.rate_curve = self.rate_plot.plot(pen='b')
            
            stats_layout.addWidget(self.proto_plot)
            stats_layout.addWidget(self.rate_plot)
        else:
            stats_layout.addWidget(QLabel("请安装 pyqtgraph 以查看图表"))
        self.stats_tab.setLayout(stats_layout)
        
        # Tab 3: Sessions
        self.session_tab = QWidget()
        session_layout = QVBoxLayout()
        self.session_table = QTableWidget()
        self.session_table.setColumnCount(8)
        self.session_table.setHorizontalHeaderLabels(["会话 (Source <-> Dest)", "协议", "包数量", "总流量", "A->B 流量", "B->A 流量", "平均速率", "持续时间"])
        self.session_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.session_table.setSortingEnabled(True)
        session_layout.addWidget(self.session_table)
        self.session_tab.setLayout(session_layout)
        
        # Tab 4: Alerts
        self.alert_tab = QWidget()
        alert_layout = QVBoxLayout()
        self.alert_table = QTableWidget()
        self.alert_table.setColumnCount(3)
        self.alert_table.setHorizontalHeaderLabels(["时间", "级别", "消息"])
        self.alert_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        alert_layout.addWidget(self.alert_table)
        self.alert_tab.setLayout(alert_layout)
        
        self.tabs.addTab(self.list_tab, "数据包列表")
        self.tabs.addTab(self.stats_tab, "流量仪表盘")
        self.tabs.addTab(self.session_tab, "会话分析")
        self.tabs.addTab(self.alert_tab, "异常告警")
        
        layout.addLayout(control_layout)
        layout.addWidget(self.tabs)
        self.setLayout(layout)
        
        # Connections
        self.start_btn.clicked.connect(self.start_capture)
        self.stop_btn.clicked.connect(self.stop_capture)
        self.clear_btn.clicked.connect(self.clear_data)
        self.save_btn.clicked.connect(self.save_pcap)
        self.load_btn.clicked.connect(self.load_pcap)
        self.export_btn.clicked.connect(self.export_report)
        self.guide_btn.clicked.connect(self.show_guide)

    def refresh_interfaces(self):
        self.iface_combo.clear()
        if sniff:
            try:
                # Use conf.ifaces for better Windows support
                found = False
                for iface in conf.ifaces.values():
                    # Filter out some dummy interfaces if needed, but keeping all is safer
                    display_name = f"{iface.name} ({iface.description})"
                    if iface.ip:
                         display_name += f" [{iface.ip}]"
                    
                    # Store iface.name as user data for sniff()
                    self.iface_combo.addItem(display_name, iface.name)
                    found = True
                
                if not found:
                    raise Exception("No interfaces found in conf.ifaces")

            except Exception:
                try:
                    ifaces = get_if_list()
                    for iface in ifaces:
                        self.iface_combo.addItem(str(iface), str(iface))
                except Exception:
                    self.iface_combo.addItem("Default")
        else:
            self.iface_combo.addItem("Scapy Unavailable")

    def start_capture(self):
        iface = self.iface_combo.currentData()
        if not iface:
            iface = self.iface_combo.currentText()
            
        filter_str = self.filter_input.text()
        
        self.capture_thread = CaptureThread(iface, filter_str)
        self.capture_thread.packet_signal.connect(self.queue_packet)
        self.capture_thread.error_signal.connect(lambda e: QMessageBox.warning(self, "错误", e))
        self.capture_thread.start()
        
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.save_btn.setEnabled(False)
        self.load_btn.setEnabled(False)
        
        self.analyzer.reset()
        self.rate_data = []

    def stop_capture(self):
        if self.capture_thread:
            self.capture_thread.stop()
            self.capture_thread.wait()
        
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.save_btn.setEnabled(True)
        self.load_btn.setEnabled(True)

    def queue_packet(self, packet):
        self.packet_queue.append(packet)

    def process_packet_queue(self):
        while self.packet_queue:
            packet = self.packet_queue.popleft()
            self.raw_packets.append(packet)
            if len(self.raw_packets) > self.max_packets:
                self.raw_packets.pop(0)
            
            # Analyze
            proto = self.analyzer.analyze(packet)
            self.temp_byte_count += len(packet)
            
            # Update Table (Limit update frequency if needed, but here we just add)
            if self.tabs.currentIndex() == 0: # Only update if visible to save resources
                self.add_packet_to_table(packet, proto)

    def add_packet_to_table(self, packet, proto):
        row = self.packet_table.rowCount()
        if row > 1000: # Keep table size manageable
            self.packet_table.removeRow(0)
            row -= 1
            
        self.packet_table.insertRow(row)
        
        ts = time.strftime("%H:%M:%S", time.localtime(packet.time))
        src = packet[IP].src if IP in packet else "N/A"
        dst = packet[IP].dst if IP in packet else "N/A"
        length = str(len(packet))
        info = packet.summary()
        
        self.packet_table.setItem(row, 0, QTableWidgetItem(str(len(self.raw_packets))))
        self.packet_table.setItem(row, 1, QTableWidgetItem(ts))
        self.packet_table.setItem(row, 2, QTableWidgetItem(src))
        self.packet_table.setItem(row, 3, QTableWidgetItem(dst))
        self.packet_table.setItem(row, 4, QTableWidgetItem(proto))
        self.packet_table.setItem(row, 5, QTableWidgetItem(length))
        self.packet_table.setItem(row, 6, QTableWidgetItem(info))

    def update_ui_batch(self):
        # 1. Update Charts
        if pg and self.tabs.currentIndex() == 1:
            # Traffic Rate
            rate_kb = self.temp_byte_count / 1024 # KB/s (since timer is 1s)
            self.temp_byte_count = 0
            
            self.rate_data.append(rate_kb)
            if len(self.rate_data) > 60:
                self.rate_data.pop(0)
            self.rate_curve.setData(self.rate_data)
            
            # Protocol Stats (Top 5)
            self.proto_plot.clear()
            sorted_protos = sorted(self.analyzer.protocol_counts.items(), key=lambda x: x[1], reverse=True)[:5]
            x = range(len(sorted_protos))
            y = [v for k, v in sorted_protos]
            bg = pg.BarGraphItem(x=x, height=y, width=0.6, brush='b')
            self.proto_plot.addItem(bg)
            # Note: Axis labels for BarGraph are tricky in pyqtgraph without customization, keeping simple
        
        # 2. Update Sessions
        if self.tabs.currentIndex() == 2:
            self.session_table.setSortingEnabled(False) # Disable sorting while updating
            self.session_table.setRowCount(0)
            sorted_conv = sorted(self.analyzer.conversations.items(), key=lambda x: x[1]['bytes'], reverse=True)[:50]
            for (src, dst), data in sorted_conv:
                row = self.session_table.rowCount()
                self.session_table.insertRow(row)
                
                # Helpers
                duration = data['last_time'] - data['start_time']
                if duration < 0.1: duration = 0.1 # Avoid div by zero
                rate = data['bytes'] / duration / 1024 # KB/s
                protocols = ", ".join(list(data['protocols'])[:3]) # Top 3 protocols
                
                self.session_table.setItem(row, 0, QTableWidgetItem(f"{src} <-> {dst}"))
                self.session_table.setItem(row, 1, QTableWidgetItem(protocols))
                
                # Sortable Numeric Items (using custom setData if strictly needed, but string sort is ok for basic)
                # For proper numeric sorting, we should subclass QTableWidgetItem, but here we format strings
                
                item_pkts = QTableWidgetItem()
                item_pkts.setData(Qt.ItemDataRole.DisplayRole, data['packets'])
                self.session_table.setItem(row, 2, item_pkts)
                
                self.session_table.setItem(row, 3, QTableWidgetItem(f"{data['bytes']/1024:.2f} KB"))
                self.session_table.setItem(row, 4, QTableWidgetItem(f"{data['src_bytes']/1024:.2f} KB"))
                self.session_table.setItem(row, 5, QTableWidgetItem(f"{data['dst_bytes']/1024:.2f} KB"))
                
                item_rate = QTableWidgetItem()
                item_rate.setData(Qt.ItemDataRole.DisplayRole, round(rate, 2))
                self.session_table.setItem(row, 6, item_rate) # KB/s
                
                self.session_table.setItem(row, 7, QTableWidgetItem(f"{duration:.1f} s"))
            
            self.session_table.setSortingEnabled(True) # Re-enable sorting

        # 3. Update Alerts
        if self.tabs.currentIndex() == 3:
            self.alert_table.setRowCount(0)
            for alert in self.analyzer.alerts:
                row = self.alert_table.rowCount()
                self.alert_table.insertRow(row)
                self.alert_table.setItem(row, 0, QTableWidgetItem(alert['time']))
                item = QTableWidgetItem(alert['level'])
                if alert['level'] == "High":
                    item.setForeground(Qt.GlobalColor.red)
                self.alert_table.setItem(row, 1, item)
                self.alert_table.setItem(row, 2, QTableWidgetItem(alert['msg']))

    def show_packet_details(self, row, col):
        try:
            # Calculate index in raw_packets
            # Table shows the latest N packets. raw_packets stores latest M packets (M >= N).
            # row 0 is the oldest in the table.
            # The offset from the end is (table_count - row).
            offset = self.packet_table.rowCount() - row
            if offset > len(self.raw_packets):
                 return # Should not happen
                 
            packet = self.raw_packets[-offset]
            
            # 1. Parse Layers
            self.tree_view.clear()
            parser = PacketParser()
            layers = parser.parse_layers(packet)
            
            for layer in layers:
                root_item = QTreeWidgetItem(self.tree_view)
                root_item.setText(0, layer['layer'])
                root_item.setExpanded(True)
                
                # Style for different layers
                bg_color = None
                if "Ethernet" in layer['layer']:
                    bg_color = QColor("#f5f5f5")
                elif "IP" in layer['layer']:
                    bg_color = QColor("#e3f2fd")
                elif "TCP" in layer['layer']:
                    bg_color = QColor("#e8f5e9")
                elif "UDP" in layer['layer']:
                    bg_color = QColor("#fff3e0")
                elif "HTTP" in layer['layer']:
                    bg_color = QColor("#fff8e1")
                elif "ICMP" in layer['layer']:
                    bg_color = QColor("#fce4ec")
                    
                if bg_color:
                    for i in range(3):
                         root_item.setBackground(i, QBrush(bg_color))
                
                for field in layer['fields']:
                    child = QTreeWidgetItem(root_item)
                    child.setText(0, field['name'])
                    child.setText(1, field['value'])
                    child.setText(2, field['desc'])
                    child.setToolTip(2, field['desc']) # Tooltip for description
            
            # 2. Hex Dump
            hex_dump = parser.format_hex_dump(packet)
            self.hex_view.setText(hex_dump)
            
        except Exception as e:
            self.tree_view.clear()
            item = QTreeWidgetItem(self.tree_view)
            item.setText(0, "解析数据包出错")
            item.setText(1, str(e))

    def show_guide(self):
        msg = """
        <h3>网络分析新手指南</h3>
        <p><b>1. 常见协议：</b></p>
        <ul>
        <li><b>TCP:</b> 可靠传输，用于网页(HTTP)、文件传输等。需要建立连接(三次握手)。</li>
        <li><b>UDP:</b> 快速但不可靠，用于视频、DNS查询。</li>
        <li><b>HTTP/HTTPS:</b> 上网浏览网页的协议。HTTPS是加密的。</li>
        <li><b>ICMP:</b> 网络探测协议，Ping命令就使用它。</li>
        </ul>
        <p><b>2. 典型场景：</b></p>
        <ul>
        <li><b>网页打不开:</b> 检查是否有DNS包(域名解析)，然后看TCP握手是否成功(SYN包)。</li>
        <li><b>下载慢:</b> 看TCP流量图中是否有大量重传(Retransmission)或丢包。</li>
        </ul>
        <p><b>3. 常见状态码：</b></p>
        <ul>
        <li><b>200 OK:</b> 成功。</li>
        <li><b>404 Not Found:</b> 找不到资源。</li>
        <li><b>500 Server Error:</b> 服务器内部错误。</li>
        </ul>
        <p><b>4. 如何看包：</b></p>
        <p>点击列表中的数据包，下方"协议解析"标签页会按层级展示详细信息。每一层(如IP、TCP)都有不同的背景色。字段说明列会解释每个参数的含义。</p>
        """
        QMessageBox.information(self, "新手指南", msg)

    def clear_data(self):
        self.packet_table.setRowCount(0)
        self.session_table.setRowCount(0)
        self.alert_table.setRowCount(0)
        self.raw_packets = []
        self.packet_queue.clear()
        self.analyzer.reset()
        self.rate_data = []

    def save_pcap(self):
        if not self.raw_packets:
            QMessageBox.warning(self, "警告", "没有数据可保存")
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存 PCAP", "capture.pcap", "PCAP Files (*.pcap)")
        if path:
            try:
                wrpcap(path, self.raw_packets)
                QMessageBox.information(self, "成功", f"已保存 {len(self.raw_packets)} 个数据包")
            except Exception as e:
                QMessageBox.critical(self, "错误", str(e))

    def load_pcap(self):
        path, _ = QFileDialog.getOpenFileName(self, "加载 PCAP", "", "PCAP Files (*.pcap *.cap)")
        if path:
            try:
                self.clear_data()
                packets = rdpcap(path)
                for pkt in packets:
                    self.queue_packet(pkt)
                QMessageBox.information(self, "成功", f"已加载 {len(packets)} 个数据包")
            except Exception as e:
                QMessageBox.critical(self, "错误", str(e))

    def export_report(self):
        if not self.raw_packets:
            QMessageBox.warning(self, "警告", "没有数据可导出")
            return
            
        path, _ = QFileDialog.getSaveFileName(self, "导出报告", "report.html", "HTML Files (*.html)")
        if not path:
            return
            
        try:
            # Generate HTML
            html = """
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body { font-family: 'Segoe UI', Arial, sans-serif; margin: 40px; background-color: #f9f9f9; }
                    h1 { color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }
                    h2 { color: #34495e; margin-top: 30px; }
                    table { border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
                    th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
                    th { background-color: #f2f6f8; color: #333; }
                    tr:nth-child(even) { background-color: #fdfdfd; }
                    tr:hover { background-color: #f1f1f1; }
                    .high { color: #e74c3c; font-weight: bold; }
                    .summary-box { background: white; padding: 20px; border-radius: 5px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); display: flex; gap: 40px; }
                    .stat-item { text-align: center; }
                    .stat-value { font-size: 24px; font-weight: bold; color: #2980b9; }
                    .stat-label { color: #7f8c8d; font-size: 14px; }
                </style>
            </head>
            <body>
                <h1>网络流量分析报告</h1>
                
                <div class="summary-box">
                    <div class="stat-item">
                        <div class="stat-value">%s</div>
                        <div class="stat-label">生成时间</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">%d</div>
                        <div class="stat-label">总数据包</div>
                    </div>
                    <div class="stat-item">
                        <div class="stat-value">%.2f MB</div>
                        <div class="stat-label">总流量</div>
                    </div>
                </div>
                
                <h2>1. 协议分布 (Protocol Distribution)</h2>
                <table>
                    <tr><th>协议 (Protocol)</th><th>数量 (Count)</th><th>占比 (Percentage)</th></tr>
                    %s
                </table>
                
                <h2>2. 活跃会话 (Top Conversations)</h2>
                <table>
                    <tr><th>源地址 &harr; 目标地址</th><th>包数量</th><th>流量</th></tr>
                    %s
                </table>
                
                <h2>3. 异常告警 (Alerts)</h2>
                <table>
                    <tr><th>时间</th><th>级别</th><th>消息</th></tr>
                    %s
                </table>
            </body>
            </html>
            """
            
            # Protocol Rows
            proto_rows = ""
            total = self.analyzer.total_packets if self.analyzer.total_packets > 0 else 1
            for proto, count in sorted(self.analyzer.protocol_counts.items(), key=lambda x: x[1], reverse=True):
                percent = (count / total) * 100
                proto_rows += f"<tr><td>{proto}</td><td>{count}</td><td>{percent:.1f}%%</td></tr>"
                
            # Session Rows
            session_rows = ""
            sorted_conv = sorted(self.analyzer.conversations.items(), key=lambda x: x[1]['bytes'], reverse=True)[:10]
            for (src, dst), data in sorted_conv:
                size_str = f"{data['bytes']/1024/1024:.2f} MB" if data['bytes'] > 1024*1024 else f"{data['bytes']/1024:.2f} KB"
                session_rows += f"<tr><td>{src} &harr; {dst}</td><td>{data['packets']}</td><td>{size_str}</td></tr>"
                
            # Alert Rows
            alert_rows = ""
            if not self.analyzer.alerts:
                alert_rows = "<tr><td colspan='3' style='text-align:center; color:#7f8c8d;'>无异常告警 (No Alerts Detected)</td></tr>"
            else:
                for alert in self.analyzer.alerts:
                    cls = 'high' if alert['level'] == 'High' else ''
                    alert_rows += f"<tr class='{cls}'><td>{alert['time']}</td><td>{alert['level']}</td><td>{alert['msg']}</td></tr>"
            
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
            total_mb = self.analyzer.total_bytes / (1024 * 1024)
            
            final_html = html % (timestamp, self.analyzer.total_packets, total_mb, proto_rows, session_rows, alert_rows)
            
            with open(path, "w", encoding="utf-8") as f:
                f.write(final_html)
                
            QMessageBox.information(self, "成功", "分析报告已导出！")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")
