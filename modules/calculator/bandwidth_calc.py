from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
                             QPushButton, QGridLayout, QGroupBox, QComboBox)

class BandwidthCalcWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        
        # Group 1: Download Time Calculator
        time_group = QGroupBox("下载时间计算")
        time_layout = QGridLayout()
        
        time_layout.addWidget(QLabel("文件大小:"), 0, 0)
        self.file_size_input = QLineEdit()
        time_layout.addWidget(self.file_size_input, 0, 1)
        
        self.size_unit = QComboBox()
        self.size_unit.addItems(["MB", "GB", "TB", "KB"])
        time_layout.addWidget(self.size_unit, 0, 2)
        
        time_layout.addWidget(QLabel("宽带速率:"), 1, 0)
        self.speed_input = QLineEdit()
        time_layout.addWidget(self.speed_input, 1, 1)
        
        self.speed_unit = QComboBox()
        self.speed_unit.addItems(["Mbps", "Gbps", "Kbps", "MB/s"])
        time_layout.addWidget(self.speed_unit, 1, 2)
        
        self.calc_time_btn = QPushButton("计算时间")
        self.calc_time_btn.clicked.connect(self.calculate_time)
        time_layout.addWidget(self.calc_time_btn, 2, 0, 1, 3)
        
        time_layout.addWidget(QLabel("理论下载时间:"), 3, 0)
        self.result_time = QLineEdit()
        self.result_time.setReadOnly(True)
        time_layout.addWidget(self.result_time, 3, 1, 1, 2)
        
        time_group.setLayout(time_layout)
        layout.addWidget(time_group)
        
        # Group 2: Unit Converter
        conv_group = QGroupBox("带宽单位换算")
        conv_layout = QGridLayout()
        
        conv_layout.addWidget(QLabel("输入值:"), 0, 0)
        self.conv_input = QLineEdit()
        conv_layout.addWidget(self.conv_input, 0, 1)
        
        self.conv_unit = QComboBox()
        self.conv_unit.addItems(["Mbps", "MB/s", "Gbps", "Kbps"])
        conv_layout.addWidget(self.conv_unit, 0, 2)
        
        self.calc_conv_btn = QPushButton("换算")
        self.calc_conv_btn.clicked.connect(self.convert_unit)
        conv_layout.addWidget(self.calc_conv_btn, 1, 0, 1, 3)
        
        conv_layout.addWidget(QLabel("换算结果:"), 2, 0)
        self.result_conv = QLineEdit()
        self.result_conv.setReadOnly(True)
        conv_layout.addWidget(self.result_conv, 2, 1, 1, 2)
        
        conv_group.setLayout(conv_layout)
        layout.addWidget(conv_group)
        
        layout.addStretch()
        self.setLayout(layout)

    def calculate_time(self):
        try:
            size = float(self.file_size_input.text())
            speed = float(self.speed_input.text())
            if speed <= 0: return
            
            # Convert size to bits
            size_unit = self.size_unit.currentText()
            if size_unit == "KB": bits = size * 8 * 1024
            elif size_unit == "MB": bits = size * 8 * 1024 * 1024
            elif size_unit == "GB": bits = size * 8 * 1024 * 1024 * 1024
            elif size_unit == "TB": bits = size * 8 * 1024 * 1024 * 1024 * 1024
            
            # Convert speed to bps
            speed_unit = self.speed_unit.currentText()
            if speed_unit == "Kbps": bps = speed * 1000
            elif speed_unit == "Mbps": bps = speed * 1000 * 1000
            elif speed_unit == "Gbps": bps = speed * 1000 * 1000 * 1000
            elif speed_unit == "MB/s": bps = speed * 8 * 1024 * 1024
            
            seconds = bits / bps
            
            # Format time
            m, s = divmod(seconds, 60)
            h, m = divmod(m, 60)
            
            res_str = ""
            if h > 0: res_str += f"{int(h)}小时 "
            if m > 0: res_str += f"{int(m)}分 "
            res_str += f"{s:.2f}秒"
            
            self.result_time.setText(res_str)
            
        except ValueError:
            self.result_time.setText("输入错误")

    def convert_unit(self):
        try:
            val = float(self.conv_input.text())
            unit = self.conv_unit.currentText()
            
            # Convert to Mbps as base
            if unit == "Kbps": mbps = val / 1000
            elif unit == "Mbps": mbps = val
            elif unit == "Gbps": mbps = val * 1000
            elif unit == "MB/s": mbps = val * 8
            
            # Display others
            res = f"{mbps:.2f} Mbps = {mbps/8:.2f} MB/s = {mbps*1000:.0f} Kbps"
            self.result_conv.setText(res)
            
        except ValueError:
            self.result_conv.setText("输入错误")