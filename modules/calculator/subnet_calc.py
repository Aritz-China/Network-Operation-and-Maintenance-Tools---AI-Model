from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
                             QPushButton, QGridLayout, QGroupBox)
from PyQt6.QtCore import Qt
import ipaddress

class SubnetCalcWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Input Group
        input_group = QGroupBox("子网计算输入")
        input_layout = QGridLayout()
        
        input_layout.addWidget(QLabel("IP 地址:"), 0, 0)
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("192.168.1.1")
        input_layout.addWidget(self.ip_input, 0, 1)
        
        input_layout.addWidget(QLabel("掩码位 (CIDR) 或 掩码:"), 1, 0)
        self.mask_input = QLineEdit()
        self.mask_input.setPlaceholderText("24 或 255.255.255.0")
        input_layout.addWidget(self.mask_input, 1, 1)
        
        self.calc_btn = QPushButton("计算")
        self.calc_btn.clicked.connect(self.calculate)
        self.calc_btn.setStyleSheet("background-color: #007acc; color: white; padding: 5px;")
        input_layout.addWidget(self.calc_btn, 2, 0, 1, 2)
        
        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # Result Group
        result_group = QGroupBox("计算结果")
        result_layout = QGridLayout()
        
        labels = ["网络地址:", "广播地址:", "掩码:", "可用 IP 数量:", "第一可用 IP:", "最后可用 IP:", "IP 类型:"]
        self.results = {}
        
        for i, label in enumerate(labels):
            result_layout.addWidget(QLabel(label), i, 0)
            val = QLineEdit()
            val.setReadOnly(True)
            result_layout.addWidget(val, i, 1)
            self.results[label] = val
            
        result_group.setLayout(result_layout)
        layout.addWidget(result_group)
        
        layout.addStretch()
        self.setLayout(layout)

    def calculate(self):
        ip_str = self.ip_input.text().strip()
        mask_str = self.mask_input.text().strip()
        
        if not ip_str or not mask_str:
            return

        try:
            # Handle mask input (CIDR or Dotted Decimal)
            if '.' in mask_str:
                network_str = f"{ip_str}/{mask_str}"
            else:
                network_str = f"{ip_str}/{mask_str}"
                
            network = ipaddress.ip_network(network_str, strict=False)
            
            self.results["网络地址:"].setText(str(network.network_address))
            self.results["广播地址:"].setText(str(network.broadcast_address))
            self.results["掩码:"].setText(str(network.netmask))
            self.results["可用 IP 数量:"].setText(str(network.num_addresses - 2) if network.num_addresses > 2 else "0")
            
            if network.num_addresses > 2:
                self.results["第一可用 IP:"].setText(str(network.network_address + 1))
                self.results["最后可用 IP:"].setText(str(network.broadcast_address - 1))
            else:
                self.results["第一可用 IP:"].setText("N/A")
                self.results["最后可用 IP:"].setText("N/A")
                
            ip_obj = ipaddress.ip_address(ip_str)
            if ip_obj.is_private:
                self.results["IP 类型:"].setText("私有 IP")
            elif ip_obj.is_loopback:
                self.results["IP 类型:"].setText("回环 IP")
            elif ip_obj.is_multicast:
                self.results["IP 类型:"].setText("组播 IP")
            else:
                self.results["IP 类型:"].setText("公网 IP")
                
        except ValueError as e:
            self.results["网络地址:"].setText(f"错误: {str(e)}")
            for k in self.results:
                if k != "网络地址:": self.results[k].clear()
