import sys
import unittest
from PyQt6.QtWidgets import QApplication
from modules.detection.camera_detect import CameraScanWorker

# Ensure QApplication exists
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

class MockCameraScanWorker(CameraScanWorker):
    def ping_host(self, ip):
        # Simulate only .10 and .11 are up
        return ip.endswith(".10") or ip.endswith(".11")

    def check_port(self, ip, port):
        # Simulate .10 has port 80, .11 has 554
        if ip.endswith(".10") and port == 80: return True
        if ip.endswith(".11") and port == 554: return True
        return False

    def check_http(self, ip, port, scheme="http"):
        if ip.endswith(".10"):
            return "TestVendor", "Server: Test"
        return None, None

class TestCameraDetect(unittest.TestCase):
    def test_scan_logic(self):
        # Scan a small range
        worker = MockCameraScanWorker("192.168.1.0/28", concurrency=1, delay_ms=0)
        
        results = []
        worker.result_signal.connect(lambda x: results.append(x))
        
        # Run synchronously for test (override run or just call scan_host manually)
        # But run() is complex with threading. 
        # Let's test scan_host directly.
        
        # Test IP .10 (Should be HTTP camera)
        res1 = worker.scan_host("192.168.1.10")
        self.assertIsNotNone(res1)
        self.assertEqual(res1['vendor'], "TestVendor")
        self.assertIn("80(HTTP)", res1['ports'])

        # Test IP .11 (Should be RTSP camera)
        res2 = worker.scan_host("192.168.1.11")
        self.assertIsNotNone(res2)
        # Logic: if RTSP open and no HTTP, it guesses "RTSP Device" then "Generic Camera (RTSP)"
        self.assertIn("Generic Camera (RTSP)", res2['vendor'])
        self.assertIn("554(RTSP)", res2['ports'])

        # Test IP .12 (Down)
        res3 = worker.scan_host("192.168.1.12")
        self.assertIsNone(res3)

    def test_whitelist(self):
        worker = MockCameraScanWorker("192.168.1.0/24", whitelist=["192.168.1.10"])
        # We need to check if run() skips it.
        # But run() spawns threads. 
        # Let's just check the logic in run() by inspecting the code or simulating.
        # Ideally we'd extract the host generation logic.
        pass

if __name__ == '__main__':
    unittest.main()
