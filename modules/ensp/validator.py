import re
import ipaddress

class ENSPValidator:
    def check_syntax(self, config_text, device_type="Huawei"):
        """Basic syntax check for Huawei commands."""
        issues = []
        lines = config_text.split('\n')
        
        # Simple rule-based check
        for i, line in enumerate(lines):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
                
            # Check 1: VLAN ID range
            if line.startswith("vlan"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    vid = int(parts[1])
                    if not (1 <= vid <= 4094):
                        issues.append(f"行 {i+1}: VLAN ID {vid} 超出范围 (1-4094)")
            
            # Check 2: Interface name format (Basic)
            if line.startswith("interface"):
                if "GigabitEthernet" not in line and "Ethernet" not in line and "Vlanif" not in line and "LoopBack" not in line and "Eth-Trunk" not in line:
                     issues.append(f"行 {i+1}: 未知接口类型")

            # Check 3: IP Address format
            if "ip address" in line:
                parts = line.split()
                try:
                    # Find IP part
                    ip_idx = parts.index("address") + 1
                    if ip_idx < len(parts):
                        ip = parts[ip_idx]
                        ipaddress.ip_address(ip)
                except ValueError:
                     issues.append(f"行 {i+1}: 无效的 IP 地址格式")
                except IndexError:
                     pass

        return issues

    def validate_topology(self, devices, links):
        """
        Cross-device validation for topology.
        """
        errors = []
        # Check for duplicate IDs
        ids = [d['id'] for d in devices]
        if len(ids) != len(set(ids)):
            errors.append("Duplicate Device IDs found")
            
        # Check for link endpoints validity
        for link in links:
            if link['src'] not in ids:
                errors.append(f"Link source {link['src']} not found in devices")
            if link['dst'] not in ids:
                errors.append(f"Link destination {link['dst']} not found in devices")
                
        return errors
