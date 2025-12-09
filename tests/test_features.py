import unittest
from unittest.mock import MagicMock, patch
import sys
from PyQt6.QtWidgets import QApplication

# Ensure QApplication exists
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

from modules.calculator.bandwidth_calc import BandwidthCalcWidget
from modules.transmission.port_scan import PortScanWorker
from modules.diagnosis.dns_query import DNSWorker
from modules.diagnosis.traceroute import TracerouteWorker

class TestBandwidthCalc(unittest.TestCase):
    def setUp(self):
        self.widget = BandwidthCalcWidget()

    def test_calculate_time(self):
        # 100MB file, 10MB/s speed
        self.widget.file_size_input.setText("100")
        self.widget.size_unit.setCurrentText("MB")
        self.widget.speed_input.setText("10")
        self.widget.speed_unit.setCurrentText("MB/s")
        
        self.widget.calculate_time()
        # 100MB / 10MB/s = 10 seconds
        self.assertIn("10.00秒", self.widget.result_time.text())

    def test_convert_unit(self):
        # 8 Mbps -> 1 MB/s
        self.widget.conv_input.setText("8")
        self.widget.conv_unit.setCurrentText("Mbps")
        
        self.widget.convert_unit()
        self.assertIn("1.00 MB/s", self.widget.result_conv.text())

class TestPortScan(unittest.TestCase):
    @patch('socket.socket')
    def test_scan_open_port(self, mock_socket_cls):
        # Setup mock
        mock_socket = MagicMock()
        mock_socket_cls.return_value = mock_socket
        mock_socket.connect_ex.return_value = 0 # Open
        
        worker = PortScanWorker("127.0.0.1", 80, 80)
        
        results = []
        worker.result_signal.connect(lambda p, s, o: results.append((p, s, o)))
        
        # Run synchronous part of logic (bypass thread run if possible, or just call run since it's simple)
        worker.run()
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][0], 80)
        self.assertTrue(results[0][2])

class TestDNSQuery(unittest.TestCase):
    @patch('dns.resolver.Resolver')
    def test_resolve_success(self, mock_resolver_cls):
        mock_resolver = MagicMock()
        mock_resolver_cls.return_value = mock_resolver
        
        # Mock Answer
        mock_answer = MagicMock()
        mock_answer.__str__.return_value = "1.2.3.4"
        mock_resolver.resolve.return_value = [mock_answer]
        
        worker = DNSWorker("example.com", "A")
        
        results = []
        worker.result_signal.connect(lambda s: results.append(s))
        
        worker.run()
        
        self.assertTrue(len(results) > 0)
        self.assertIn("1.2.3.4", results[0])

class TestTraceroute(unittest.TestCase):
    @patch('subprocess.Popen')
    def test_traceroute_run(self, mock_popen):
        # Mock process
        mock_process = MagicMock()
        mock_process.stdout.readline.side_effect = ["1  192.168.1.1  1 ms", ""]
        mock_process.poll.return_value = 0
        mock_popen.return_value = mock_process
        
        worker = TracerouteWorker("8.8.8.8")
        
        logs = []
        worker.log_signal.connect(lambda s: logs.append(s))
        
        worker.run()
        
        self.assertIn("1  192.168.1.1  1 ms", logs)

if __name__ == '__main__':
    unittest.main()
