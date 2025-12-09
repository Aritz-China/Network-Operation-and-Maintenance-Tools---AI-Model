from scapy.all import Ether, IP, TCP, UDP, ICMP, DNS, Raw
from scapy.layers.http import HTTP, HTTPRequest, HTTPResponse
import datetime
import binascii

class PacketParser:
    """
    Helper class to parse Scapy packets into human-readable, educational structures.
    """
    
    # Educational descriptions for common fields
    FIELD_DESCRIPTIONS = {
        "Ethernet": {
            "src": "发送方 MAC 地址 (物理硬件地址)",
            "dst": "接收方 MAC 地址",
            "type": "包含的协议类型 (如 IPv4)"
        },
        "IP": {
            "version": "IP 版本 (通常是 4 或 6)",
            "ihl": "互联网头部长度",
            "tos": "服务类型 (QoS 参数)",
            "len": "数据包总长度",
            "id": "分片重组标识符",
            "flags": "控制标志 (不分片, 更多分片)",
            "frag": "分片偏移量",
            "ttl": "生存时间: 数据包丢弃前的最大跳数 (防止死循环)",
            "proto": "协议 (TCP=6, UDP=17, ICMP=1)",
            "chksum": "头部校验和 (用于错误检测)",
            "src": "源 IP 地址 (发送方)",
            "dst": "目标 IP 地址 (接收方)"
        },
        "TCP": {
            "sport": "源端口 (发送方应用程序标识)",
            "dport": "目标端口 (接收方应用程序标识)",
            "seq": "序列号 (跟踪数据顺序)",
            "ack": "确认号 (确认收到数据)",
            "dataofs": "数据偏移 (头部长度)",
            "flags": "控制标志 (SYN=建立连接, FIN=结束, ACK=确认 等)",
            "window": "窗口大小 (流量控制容量)",
            "chksum": "校验和 (可靠性检查)",
            "urgptr": "紧急指针"
        },
        "UDP": {
            "sport": "源端口",
            "dport": "目标端口",
            "len": "UDP 头部和数据长度",
            "chksum": "校验和"
        },
        "HTTP Request": {
            "Method": "请求动作 (GET=获取, POST=提交)",
            "Path": "服务器上的资源路径",
            "Http-Version": "HTTP 协议版本",
            "Host": "目标域名",
            "User-Agent": "客户端软件信息 (浏览器/操作系统)",
            "Accept": "客户端可处理的内容类型",
            "Accept-Encoding": "支持的压缩方法",
            "Connection": "连接控制 (保持连接 vs 关闭)"
        },
        "HTTP Response": {
            "Status-Code": "请求结果 (200=成功, 404=未找到, 500=错误)",
            "Reason-Phrase": "状态的可读描述",
            "Server": "服务器软件信息",
            "Content-Type": "返回的数据类型 (HTML, JSON, 图片)",
            "Content-Length": "响应体大小"
        }
    }

    PROTOCOL_MAP = {
        1: "ICMP",
        6: "TCP",
        17: "UDP",
        80: "HTTP",
        443: "HTTPS (加密)",
        53: "DNS",
        22: "SSH"
    }

    @staticmethod
    def get_protocol_name(packet):
        if packet.haslayer(TCP):
            if packet[TCP].dport == 443 or packet[TCP].sport == 443:
                return "HTTPS"
            if packet[TCP].dport == 80 or packet[TCP].sport == 80:
                return "HTTP"
            return "TCP"
        elif packet.haslayer(UDP):
            if packet[UDP].dport == 53 or packet[UDP].sport == 53:
                return "DNS"
            return "UDP"
        elif packet.haslayer(ICMP):
            return "ICMP"
        elif packet.haslayer(IP):
            return "IP"
        return "Ethernet"

    @staticmethod
    def get_hex_dump(packet):
        """Returns a standard hex dump of the packet."""
        return binascii.hexlify(bytes(packet)).decode('utf-8')

    @staticmethod
    def format_hex_dump(packet):
        """Returns a formatted hex dump with ASCII representation."""
        data = bytes(packet)
        output = []
        length = 16
        
        for i in range(0, len(data), length):
            chunk = data[i:i+length]
            hex_part = ' '.join(f'{b:02x}' for b in chunk)
            ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
            output.append(f"{i:04x}  {hex_part:<48}  |{ascii_part}|")
            
        return "\n".join(output)

    def parse_layers(self, packet):
        """
        Parses packet into a hierarchical structure matching OSI model layers.
        Returns a list of dictionaries:
        [
            {"name": "Layer 2 (Data Link)", "type": "Ethernet", "fields": [...]},
            {"name": "Layer 3 (Network)", "type": "IP", "fields": [...]},
            ...
        ]
        """
        layers_info = []

        # Layer 2: Ethernet
        if packet.haslayer(Ether):
            eth = packet[Ether]
            fields = []
            fields.append(self._create_field("Ethernet", "src", eth.src))
            fields.append(self._create_field("Ethernet", "dst", eth.dst))
            fields.append(self._create_field("Ethernet", "type", hex(eth.type)))
            layers_info.append({
                "layer": "第2层: 数据链路层 (Ethernet)",
                "fields": fields
            })

        # Layer 3: IP
        if packet.haslayer(IP):
            ip = packet[IP]
            fields = []
            fields.append(self._create_field("IP", "src", ip.src))
            fields.append(self._create_field("IP", "dst", ip.dst))
            fields.append(self._create_field("IP", "ttl", str(ip.ttl)))
            fields.append(self._create_field("IP", "proto", f"{ip.proto} ({self.PROTOCOL_MAP.get(ip.proto, 'Unknown')})"))
            fields.append(self._create_field("IP", "len", str(ip.len)))
            layers_info.append({
                "layer": "第3层: 网络层 (IP)",
                "fields": fields
            })

        # Layer 4: Transport (TCP/UDP/ICMP)
        if packet.haslayer(TCP):
            tcp = packet[TCP]
            fields = []
            fields.append(self._create_field("TCP", "sport", str(tcp.sport)))
            fields.append(self._create_field("TCP", "dport", str(tcp.dport)))
            fields.append(self._create_field("TCP", "flags", str(tcp.flags)))
            fields.append(self._create_field("TCP", "seq", str(tcp.seq)))
            fields.append(self._create_field("TCP", "ack", str(tcp.ack)))
            fields.append(self._create_field("TCP", "window", str(tcp.window)))
            
            layer_name = "第4层: 传输层 (TCP)"
            if tcp.dport == 443 or tcp.sport == 443:
                layer_name += " - [加密流量]"
            
            layers_info.append({
                "layer": layer_name,
                "fields": fields
            })
            
        elif packet.haslayer(UDP):
            udp = packet[UDP]
            fields = []
            fields.append(self._create_field("UDP", "sport", str(udp.sport)))
            fields.append(self._create_field("UDP", "dport", str(udp.dport)))
            fields.append(self._create_field("UDP", "len", str(udp.len)))
            layers_info.append({
                "layer": "第4层: 传输层 (UDP)",
                "fields": fields
            })
            
        elif packet.haslayer(ICMP):
            icmp = packet[ICMP]
            fields = []
            fields.append(self._create_field("ICMP", "type", str(icmp.type)))
            fields.append(self._create_field("ICMP", "code", str(icmp.code)))
            layers_info.append({
                "layer": "第4层: 网络控制 (ICMP)",
                "fields": fields
            })

        # Layer 7: Application (HTTP/DNS/etc)
        if packet.haslayer(HTTPRequest):
            http = packet[HTTPRequest]
            fields = []
            # Common HTTP fields (Scapy stores them as bytes usually)
            try:
                fields.append(self._create_field("HTTP Request", "Method", http.Method.decode() if http.Method else ""))
                fields.append(self._create_field("HTTP Request", "Path", http.Path.decode() if http.Path else ""))
                fields.append(self._create_field("HTTP Request", "Host", http.Host.decode() if http.Host else ""))
                if http.User_Agent:
                    fields.append(self._create_field("HTTP Request", "User-Agent", http.User_Agent.decode()))
            except:
                fields.append({"name": "解析错误", "value": "无法解码 HTTP 字段", "desc": "编码问题"})
            
            layers_info.append({
                "layer": "第7层: 应用层 (HTTP 请求)",
                "fields": fields
            })
            
        elif packet.haslayer(HTTPResponse):
            http = packet[HTTPResponse]
            fields = []
            try:
                fields.append(self._create_field("HTTP Response", "Status-Code", http.Status_Code.decode() if http.Status_Code else ""))
                fields.append(self._create_field("HTTP Response", "Reason-Phrase", http.Reason_Phrase.decode() if http.Reason_Phrase else ""))
                if http.Server:
                    fields.append(self._create_field("HTTP Response", "Server", http.Server.decode()))
                if http.Content_Type:
                    fields.append(self._create_field("HTTP Response", "Content-Type", http.Content_Type.decode()))
            except:
                pass
                
            layers_info.append({
                "layer": "第7层: 应用层 (HTTP 响应)",
                "fields": fields
            })
            
        elif packet.haslayer(DNS):
            dns = packet[DNS]
            fields = []
            fields.append({"name": "ID", "value": str(dns.id), "desc": "DNS 事务 ID"})
            fields.append({"name": "QR", "value": "响应" if dns.qr else "查询", "desc": "查询/响应 标志"})
            layers_info.append({
                "layer": "第7层: 应用层 (DNS)",
                "fields": fields
            })

        # Raw Data / Payload
        if packet.haslayer(Raw):
            load = packet[Raw].load
            desc = "原始二进制数据"
            if packet.haslayer(TCP) and (packet[TCP].sport == 443 or packet[TCP].dport == 443):
                desc = "加密的 SSL/TLS 数据"
            
            layers_info.append({
                "layer": "负载 / 数据",
                "fields": [{"name": "数据长度", "value": f"{len(load)} bytes", "desc": desc}]
            })

        return layers_info

    def _create_field(self, layer_type, field_name, value):
        desc = "暂无说明"
        if layer_type in self.FIELD_DESCRIPTIONS:
            # Try exact match
            if field_name in self.FIELD_DESCRIPTIONS[layer_type]:
                desc = self.FIELD_DESCRIPTIONS[layer_type][field_name]
            # Handle header fields which might be dynamic in map
            elif field_name.replace("-", "_") in self.FIELD_DESCRIPTIONS[layer_type]:
                 desc = self.FIELD_DESCRIPTIONS[layer_type][field_name.replace("-", "_")]
        
        return {
            "name": field_name,
            "value": str(value),
            "desc": desc
        }
