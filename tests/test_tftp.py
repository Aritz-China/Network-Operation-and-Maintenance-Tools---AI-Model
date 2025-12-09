import unittest
from unittest.mock import MagicMock, patch, mock_open
import sys
from PyQt6.QtWidgets import QApplication

# Ensure QApplication exists
app = QApplication.instance()
if not app:
    app = QApplication(sys.argv)

from modules.transmission.tftp_server import TFTPServerWorker

class TestTFTPServer(unittest.TestCase):
    def setUp(self):
        self.worker = TFTPServerWorker("/tmp/tftp_root", 6969)

    def test_extract_filename(self):
        # Opcode(2) + filename + 0 + mode + 0
        data = b'\x00\x01test_file.txt\x00octet\x00'
        filename = self.worker.extract_filename(data)
        self.assertEqual(filename, "test_file.txt")

    @patch('socket.socket')
    @patch('os.path.exists')
    @patch('builtins.open', new_callable=mock_open, read_data=b'hello world')
    def test_send_file(self, mock_file, mock_exists, mock_socket_cls):
        mock_exists.return_value = True
        
        mock_sock = MagicMock()
        mock_socket_cls.return_value = mock_sock
        
        # Mock ACK response for block 1
        # Opcode 4 (ACK), Block 1
        import struct
        ack_packet = struct.pack('!HH', 4, 1)
        mock_sock.recvfrom.return_value = (ack_packet, ('127.0.0.1', 12345))
        
        self.worker.send_file("test.txt", ('127.0.0.1', 12345))
        
        # Check if file was opened
        mock_file.assert_called_with(r'/tmp/tftp_root\test.txt' if sys.platform == 'win32' else '/tmp/tftp_root/test.txt', 'rb')
        
        # Check if data was sent
        # Expect Opcode 3 (DATA), Block 1, "hello world"
        expected_header = struct.pack('!HH', 3, 1)
        expected_packet = expected_header + b'hello world'
        mock_sock.sendto.assert_called()
        args = mock_sock.sendto.call_args[0]
        self.assertEqual(args[0], expected_packet)

if __name__ == '__main__':
    unittest.main()
