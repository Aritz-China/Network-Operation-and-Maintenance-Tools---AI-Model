import sys
import unittest
from PyQt6.QtWidgets import QApplication

# Ensure QApplication exists
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

class TestIntegration(unittest.TestCase):
    def test_all_modules_instantiation(self):
        # Import all widgets
        from modules.calculator.subnet_calc import SubnetCalcWidget
        from modules.calculator.bandwidth_calc import BandwidthCalcWidget
        from modules.transmission.tftp_server import TFTPWidget
        from modules.transmission.port_scan import PortScanWidget
        from modules.diagnosis.dns_query import DNSQueryWidget
        from modules.diagnosis.traceroute import TracerouteWidget
        from modules.detection.camera_detect import CameraDetectWidget

        # Instantiate them to ensure no runtime errors during init
        widgets = [
            SubnetCalcWidget(),
            BandwidthCalcWidget(),
            TFTPWidget(),
            PortScanWidget(),
            DNSQueryWidget(),
            TracerouteWidget(),
            CameraDetectWidget()
        ]
        
        for w in widgets:
            self.assertIsNotNone(w)

if __name__ == '__main__':
    unittest.main()
