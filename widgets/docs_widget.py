import sys
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem, 
                             QTextBrowser, QLineEdit, QLabel, QSplitter, QPushButton, QFrame)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QFont

class DocsWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()
        self.load_data()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # Header
        header = QLabel("功能模块说明与帮助")
        header.setStyleSheet("font-size: 18px; font-weight: bold; color: #333; margin-bottom: 10px;")
        layout.addWidget(header)

        # Search Bar
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索功能或关键词...")
        self.search_input.textChanged.connect(self.search_docs)
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)

        # Main Content (Splitter)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Left: Tree
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("功能导航")
        self.tree.setMinimumWidth(250)
        self.tree.itemClicked.connect(self.on_item_clicked)
        splitter.addWidget(self.tree)

        # Right: Content
        self.content_viewer = QTextBrowser()
        self.content_viewer.setOpenExternalLinks(True)
        self.content_viewer.setStyleSheet("""
            QTextBrowser {
                background-color: #ffffff;
                padding: 15px;
                font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
                font-size: 14px;
                line-height: 1.6;
            }
        """)
        splitter.addWidget(self.content_viewer)
        
        splitter.setStretchFactor(1, 1) # Content takes more space
        layout.addWidget(splitter)

    def load_data(self):
        # Define common styles
        style = """
            <style>
                h1 { color: #2c3e50; font-size: 24px; border-bottom: 2px solid #eaeaea; padding-bottom: 10px; }
                h2 { color: #34495e; font-size: 20px; margin-top: 20px; }
                h3 { color: #007acc; font-size: 16px; margin-top: 15px; }
                p { color: #333; margin-bottom: 10px; }
                ul { margin-left: 20px; color: #333; }
                li { margin-bottom: 5px; }
                .note { background-color: #fff3cd; border-left: 5px solid #ffc107; padding: 10px; margin: 10px 0; color: #856404; }
                .tip { background-color: #d4edda; border-left: 5px solid #28a745; padding: 10px; margin: 10px 0; color: #155724; }
                .warning { background-color: #f8d7da; border-left: 5px solid #dc3545; padding: 10px; margin: 10px 0; color: #721c24; }
                code { background-color: #f8f9fa; padding: 2px 5px; border-radius: 3px; font-family: Consolas, monospace; color: #e83e8c; }
                .step { font-weight: bold; color: #007acc; }
            </style>
        """

        # Dictionary mapping item text to HTML content
        self.doc_content = {
            "root": f"""
                {style}
                <h1>欢迎使用网络运维工具箱 V2.0</h1>
                <p>本软件旨在为网络工程师提供一站式、智能化的运维解决方案，集成了远程管理、网络诊断、安全审计和AI辅助等核心功能。</p>
                <div class="tip">
                    <b>快速入门：</b> 请从左侧导航栏选择功能模块，查看详细的操作指南和最佳实践。
                </div>
                <h3>核心模块概览</h3>
                <ul>
                    <li><b>远程管理</b>：支持 SSH/Telnet 多协议远程连接与会话管理。</li>
                    <li><b>网络诊断</b>：提供 Ping、测速、全网健康体检等诊断工具。</li>
                    <li><b>实用工具</b>：包含抓包分析、IP扫描、子网计算等日常工具。</li>
                    <li><b>智能化 (AI)</b>：基于本地知识库的大模型助手，支持自然语言交互。</li>
                </ul>
            """,
            
            # --- 1. 远程管理 ---
            "SSH 终端": f"""
                {style}
                <h1>SSH 终端 (Secure Shell)</h1>
                <p>SSH 是一种加密的网络传输协议，用于在不安全的网络中提供安全的远程登录和其他安全网络服务。</p>
                
                <h3>功能特点</h3>
                <ul>
                    <li>支持 SSH v2 协议，默认端口 22。</li>
                    <li>多标签页管理，可同时连接多台设备。</li>
                    <li>支持断线重连与会话保持。</li>
                </ul>

                <h3>操作步骤</h3>
                <ol>
                    <li>在顶部输入栏填写目标设备 <span class="step">IP地址</span>。</li>
                    <li>确认端口号（默认为 22）。</li>
                    <li>输入登录 <span class="step">用户名</span> 和 <span class="step">密码</span>。</li>
                    <li>点击 <b>"连接"</b> 按钮发起会话。</li>
                </ol>

                <div class="note">
                    <b>提示：</b> 若连接失败，请检查目标设备是否开启 SSH 服务，以及防火墙策略是否放行 22 端口。
                </div>
            """,
            "Telnet": f"""
                {style}
                <h1>Telnet 终端</h1>
                <p>Telnet 协议是 TCP/IP 协议族中的一员，是 Internet 远程登录服务的标准协议。</p>
                
                <div class="warning">
                    <b>安全警告：</b> Telnet 采用明文传输数据（包括密码），极易被中间人截获。建议仅在安全的内网环境或带外管理网络（OOB）中使用，互联网环境请务必使用 SSH。
                </div>

                <h3>适用场景</h3>
                <ul>
                    <li>老旧网络设备的维护。</li>
                    <li>初次配置未开启 SSH 的设备。</li>
                    <li>调试特定 TCP 端口服务（如 HTTP 80 端口）。</li>
                </ul>
            """,
            
            # --- 2. 网络诊断 ---
            "Ping 测试": f"""
                {style}
                <h1>Ping 测试 (ICMP)</h1>
                <p>基于 ICMP 协议检测目标主机的连通性、丢包率和往返延迟（RTT）。</p>

                <h3>主要指标解读</h3>
                <ul>
                    <li><b>丢包率 (Loss)</b>：理想情况应为 0%。>1% 表示网络质量较差，可能存在拥塞或线路故障。</li>
                    <li><b>延迟 (Latency)</b>：
                        <ul>
                            <li>&lt; 10ms：局域网极佳状态。</li>
                            <li>10-50ms：光纤宽带正常范围。</li>
                            <li>&gt; 100ms：可能影响实时业务（如语音、视频）。</li>
                        </ul>
                    </li>
                </ul>

                <h3>批量测试</h3>
                <p>支持输入网段（如 <code>192.168.1.0/24</code>）或批量粘贴 IP 列表进行并发测试。</p>
            """,
            "网络测速": f"""
                {style}
                <h1>网络测速 (Speedtest)</h1>
                <p>通过连接最近的测速服务器，评估当前网络的上行/下行带宽。</p>
                
                <h3>测试流程</h3>
                <ol>
                    <li>自动寻找并连接延迟最低的最佳测速节点。</li>
                    <li><b>下载测试</b>：模拟大文件下载，计算平均吞吐量。</li>
                    <li><b>上传测试</b>：模拟数据发送，计算上行带宽。</li>
                </ol>

                <div class="tip">
                    <b>单位说明：</b> 测速结果通常以 <b>Mbps</b> (Megabits per second) 为单位。
                    <br>换算公式：<code>1 MB/s (下载速度) = 8 Mbps (带宽)</code>。
                    <br>例如：100Mbps 宽带的理论最高下载速度约为 12.5 MB/s。
                </div>
            """,
            "全网健康诊断": f"""
                {style}
                <h1>全网健康诊断</h1>
                <p>一键式自动化网络体检工具，适合快速定位网络故障点。</p>

                <h3>诊断项目详解</h3>
                <ul>
                    <li><b>内网连通性</b>：
                        <ul>
                            <li>自动获取本机 IP 和网关地址。</li>
                            <li>检测网关延迟，判断局域网（LAN）线路质量。</li>
                        </ul>
                    </li>
                    <li><b>外网连通性</b>：
                        <ul>
                            <li>Ping 公共 DNS (114.114.114.114)，判断互联网出口状态。</li>
                            <li>检测 DNS 解析功能 (UDP 53端口)。</li>
                            <li>检测 Web 访问能力 (TCP 80端口)。</li>
                        </ul>
                    </li>
                    <li><b>带宽测速</b>：集成 Speedtest 进行实际带宽吞吐测试。</li>
                </ul>

                <h3>故障排查建议</h3>
                <ul>
                    <li><b>网关不可达</b>：检查网线连接、交换机端口状态或本机 IP 配置。</li>
                    <li><b>外网丢包高</b>：检查光猫状态、路由器负载或运营商线路。</li>
                    <li><b>DNS 解析失败</b>：尝试手动设置 DNS 为 <code>8.8.8.8</code> 或 <code>114.114.114.114</code>。</li>
                </ul>
            """,
            
            # --- 3. 实用工具 ---
            "抓包分析": f"""
                {style}
                <h1>抓包分析 (Packet Capture)</h1>
                <p>基于 Scapy 库实现的轻量级网络抓包工具，用于协议分析和故障排查。</p>

                <h3>功能限制与权限</h3>
                <div class="warning">
                    <b>注意：</b> 抓包功能需要管理员（Administrator/Root）权限才能访问网卡底层驱动。
                </div>

                <h3>常用过滤器示例</h3>
                <ul>
                    <li><code>tcp port 80</code>：只捕获 HTTP 流量。</li>
                    <li><code>host 192.168.1.100</code>：只捕获特定主机的流量。</li>
                    <li><code>icmp</code>：只捕获 Ping 包。</li>
                </ul>
            """,
            "IP 扫描": f"""
                {style}
                <h1>IP 扫描 (Network Scan)</h1>
                <p>快速扫描指定网段内的存活主机，发现网络资产。</p>

                <h3>使用方法</h3>
                <ol>
                    <li>输入目标网段（例如 <code>192.168.1.0/24</code>）。</li>
                    <li>点击 <b>"开始扫描"</b>。</li>
                    <li>查看结果列表，包含 IP 地址、MAC 地址（仅限同网段）和响应时间。</li>
                </ol>
            """,
            "配置核查": f"""
                {style}
                <h1>配置核查 (Config Audit)</h1>
                <p>自动化检查网络设备配置文件，识别潜在的安全风险和合规性问题。</p>

                <h3>核查基线 (Baseline)</h3>
                <ul>
                    <li><b>弱口令检测</b>：检查是否使用了默认或简单密码。</li>
                    <li><b>服务安全</b>：检查是否开启了 Telnet、HTTP 等不安全服务。</li>
                    <li><b>访问控制</b>：检查是否配置了 ACL 限制远程访问。</li>
                    <li><b>日志审计</b>：检查是否开启了 Log 功能。</li>
                </ul>
            """,
            
            # --- 4. 智能化 ---
            "智能配置 (AI)": f"""
                {style}
                <h1>智能配置助手 (AI Assistant)</h1>
                <p>集成本地知识库的大语言模型助手，为您提供专业的网络运维建议。</p>

                <h3>核心功能</h3>
                <ul>
                    <li><b>自然语言问答</b>：直接提问，如“如何配置华为交换机的 VLAN？”。</li>
                    <li><b>知识库投喂</b>：
                        <ul>
                            <li>支持上传 <b>PDF, DOCX, TXT, PPTX</b> 格式的技术文档。</li>
                            <li>系统会自动提取文本、按厂商（华为/H3C/Cisco等）分类并建立索引。</li>
                            <li>支持上传设备配置文件 (*.cfg, *.conf) 进行辅助分析。</li>
                        </ul>
                    </li>
                    <li><b>上下文记忆</b>：支持连续对话，深入探讨技术细节。</li>
                </ul>

                <div class="note">
                    <b>数据隐私说明：</b> 您的知识库文件仅存储在本地 <code>knowledge_repo</code> 目录中，经过加密处理，不会上传至第三方云端，确保数据安全。
                </div>
            """,
            
            # --- FAQ ---
            "常见问题 (FAQ)": f"""
                {style}
                <h1>常见问题解答 (FAQ)</h1>
                
                <h3>Q1: 软件无法启动或闪退？</h3>
                <p>A: 请检查是否已安装 Python 运行环境，并确认所有依赖库（如 PyQt6, paramiko, speedtest-cli 等）已正确安装。建议使用管理员权限运行。</p>
                
                <h3>Q2: SSH 连接提示 "Authentication failed"？</h3>
                <p>A: 请确认用户名和密码正确。部分设备默认禁用 Root 远程登录，请尝试普通用户登录后 <code>su</code> 提权。同时检查 SSH 协议版本兼容性。</p>
                
                <h3>Q3: 网络测速结果为 0 或报错？</h3>
                <p>A: 测速依赖外部服务器连接。请确保：1. 本机已连接互联网；2. 防火墙未阻断非标准端口流量；3. 尝试稍后重试（测速服务器可能繁忙）。</p>
                
                <h3>Q4: AI 助手回答不准确？</h3>
                <p>A: AI 的回答依赖于知识库的内容。建议您上传更多针对性的技术文档（如特定型号的产品手册、配置案例），以提高回答的准确度。</p>

                <h3>Q5: 界面显示乱码或布局错乱？</h3>
                <p>A: 本软件适配 Windows 10/11 默认 DPI 设置。如遇显示问题，请尝试调整系统的缩放比例（推荐 100% 或 125%）。</p>
            """
        }

        # Build Tree
        self.tree.clear()
        root = self.tree.invisibleRootItem()
        
        # Categories
        cat_remote = QTreeWidgetItem(root, ["远程管理"])
        QTreeWidgetItem(cat_remote, ["SSH 终端"])
        QTreeWidgetItem(cat_remote, ["Telnet"])
        
        cat_diag = QTreeWidgetItem(root, ["网络诊断"])
        QTreeWidgetItem(cat_diag, ["Ping 测试"])
        QTreeWidgetItem(cat_diag, ["网络测速"])
        QTreeWidgetItem(cat_diag, ["全网健康诊断"])
        
        cat_tools = QTreeWidgetItem(root, ["实用工具"])
        QTreeWidgetItem(cat_tools, ["抓包分析"])
        QTreeWidgetItem(cat_tools, ["IP 扫描"])
        QTreeWidgetItem(cat_tools, ["配置核查"])
        
        cat_ai = QTreeWidgetItem(root, ["智能化"])
        QTreeWidgetItem(cat_ai, ["智能配置 (AI)"])

        cat_help = QTreeWidgetItem(root, ["帮助与支持"])
        QTreeWidgetItem(cat_help, ["常见问题 (FAQ)"])
        
        self.tree.expandAll()
        self.content_viewer.setHtml(self.doc_content["root"])

    def on_item_clicked(self, item, column):
        text = item.text(0)
        if text in self.doc_content:
            self.content_viewer.setHtml(self.doc_content[text])
        else:
            # Maybe it's a category
            # Find generic content if available, or just show category title
            style = """
                <style>
                    h1 { color: #2c3e50; font-size: 24px; }
                    p { color: #666; }
                </style>
            """
            self.content_viewer.setHtml(f"{style}<h1>{text}</h1><p>请点击下方子菜单查看具体功能说明。</p>")

    def search_docs(self, text):
        search_term = text.lower()
        
        # Helper to search recursively
        def search_item(item):
            found = False
            # Check self
            if search_term in item.text(0).lower():
                found = True
            
            # Check children
            for i in range(item.childCount()):
                child = item.child(i)
                if search_item(child):
                    found = True
            
            item.setHidden(not found)
            if found:
                item.setExpanded(True)
                # Ensure parents are visible
                parent = item.parent()
                while parent:
                    parent.setHidden(False)
                    parent.setExpanded(True)
                    parent = parent.parent()
            return found

        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()):
            search_item(root.child(i))
