import sys
import unittest
from PyQt6.QtWidgets import QApplication
from modules.calculator.subnet_calc import SubnetCalcWidget

# Ensure QApplication exists only once
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

class TestSubnetCalc(unittest.TestCase):
    def setUp(self):
        self.widget = SubnetCalcWidget()

    def test_calculate_valid_cidr(self):
        self.widget.ip_input.setText("192.168.1.10")
        self.widget.mask_input.setText("24")
        self.widget.calculate()
        
        self.assertEqual(self.widget.results["网络地址:"].text(), "192.168.1.0")
        self.assertEqual(self.widget.results["掩码:"].text(), "255.255.255.0")
        self.assertEqual(self.widget.results["可用 IP 数量:"].text(), "254")

    def test_calculate_valid_netmask(self):
        self.widget.ip_input.setText("10.0.0.5")
        self.widget.mask_input.setText("255.0.0.0")
        self.widget.calculate()
        
        self.assertEqual(self.widget.results["网络地址:"].text(), "10.0.0.0")
        self.assertEqual(self.widget.results["IP 类型:"].text(), "私有 IP")

    def test_calculate_invalid(self):
        self.widget.ip_input.setText("999.999.999.999")
        self.widget.mask_input.setText("24")
        self.widget.calculate()
        
        self.assertTrue(self.widget.results["网络地址:"].text().startswith("错误"))

if __name__ == '__main__':
    unittest.main()
