import unittest
import sys
import os

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from modules.ensp.topology import TopologyParser
from modules.ensp.validator import ENSPValidator
from modules.ensp.generator import ENSPGenerator

class TestENSPModule(unittest.TestCase):
    def setUp(self):
        self.parser = TopologyParser()
        self.validator = ENSPValidator()
        self.generator = ENSPGenerator()

    def test_topology_loading(self):
        json_data = '''{
            "devices": [{"id": "R1", "type": "AR2220"}],
            "links": []
        }'''
        res = self.parser.load_topology(json_data)
        self.assertTrue(res["success"])
        self.assertIn("R1", self.parser.devices)

    def test_ospf_config_generation(self):
        json_data = '''{
            "devices": [
                {
                    "id": "R1", 
                    "type": "AR2220", 
                    "protocols": {
                        "ospf": {
                            "process_id": 1, 
                            "areas": [{"id": 0, "networks": [{"ip": "192.168.1.0", "wildcard": "0.0.0.255"}]}]
                        }
                    }
                }
            ],
            "links": []
        }'''
        self.parser.load_topology(json_data)
        configs = self.parser.generate_topology_config()
        self.assertIn("ospf 1", configs["R1"])
        self.assertIn("network 192.168.1.0 0.0.0.255", configs["R1"])

    def test_validator_ip_check(self):
        config = """
        interface G0/0/1
         ip address 192.168.1.1 24
        interface G0/0/2
         ip address 192.168.1.1 24
        """
        warnings = self.validator.check_syntax(config)
        found_dup = any("Duplicate IP" in w for w in warnings)
        self.assertTrue(found_dup, "Should detect duplicate IP")

    def test_validator_syntax(self):
        config = "interfce G0/0/0"
        warnings = self.validator.check_syntax(config)
        found_typo = any("Possible typo" in w for w in warnings)
        self.assertTrue(found_typo, "Should detect typo")

if __name__ == '__main__':
    unittest.main()
