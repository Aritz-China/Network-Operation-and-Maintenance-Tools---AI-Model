import ipaddress
import json
import os
import sys

class ENSPGenerator:
    def __init__(self):
        self.templates = self.load_templates()

    def load_templates(self):
        """Load templates from a JSON file."""
        if getattr(sys, 'frozen', False):
            # PyInstaller mode
            if hasattr(sys, '_MEIPASS'):
                # One-file mode or properly bundled one-dir
                base_path = sys._MEIPASS
                self.template_path = os.path.join(base_path, 'modules', 'ensp', 'templates.json')
            else:
                # Fallback for some environments
                base_path = os.path.dirname(sys.executable)
                self.template_path = os.path.join(base_path, 'modules', 'ensp', 'templates.json')
                
            # If not found in _MEIPASS, try _internal (one-dir default in newer PyInstaller)
            if not os.path.exists(self.template_path):
                 base_path = os.path.dirname(sys.executable)
                 self.template_path = os.path.join(base_path, '_internal', 'modules', 'ensp', 'templates.json')
        else:
            # Dev mode
            self.template_path = os.path.join(os.path.dirname(__file__), 'templates.json')

        if os.path.exists(self.template_path):
            try:
                with open(self.template_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError:
                return self.get_default_templates()
        return self.get_default_templates()

    def save_templates(self):
        """Save current templates to the JSON file."""
        try:
            with open(self.template_path, 'w', encoding='utf-8') as f:
                json.dump(self.templates, f, indent=4, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"Error saving templates: {e}")
            return False

    def add_template(self, name, description, params, content):
        """Add or update a template."""
        self.templates[name] = {
            "description": description,
            "params": params,
            "template": content
        }
        return self.save_templates()

    def delete_template(self, name):
        """Delete a template."""
        if name in self.templates:
            del self.templates[name]
            return self.save_templates()
        return False

    def get_default_templates(self):
        """Return default templates if file not found."""
        return {
            "二层 - VLAN": {
                "description": "创建 VLAN 并分配端口",
                "params": ["vlan_id", "vlan_name", "interface_list"],
                "template": "vlan {vlan_id}\n description {vlan_name}\nquit\n\ninterface range {interface_list}\n port link-type access\n port default vlan {vlan_id}\nquit"
            },
            "三层 - OSPF": {
                "description": "OSPF 进程配置",
                "params": ["process_id", "router_id", "area_id", "network", "mask"],
                "template": "ospf {process_id} router-id {router_id}\n area {area_id}\n  network {network} {mask}\n quit\nquit"
            },
            "安全 - ACL 标准": {
                "description": "标准 ACL (2000-2999)",
                "params": ["acl_number", "rule_id", "source_ip", "wildcard"],
                "template": "acl number {acl_number}\n rule {rule_id} permit source {source_ip} {wildcard}\nquit"
            }
        }

    def generate_config(self, template_name, params):
        """Generate configuration based on template and parameters."""
        if template_name not in self.templates:
            return "错误: 找不到模板。"
        
        template = self.templates[template_name]['template']
        try:
            return template.format(**params)
        except KeyError as e:
            return f"错误: 缺少参数 {e}"

    def calculate_subnets(self, network_cidr, num_subnets):
        """Calculate subnets from a CIDR block."""
        try:
            network = ipaddress.ip_network(network_cidr)
            prefix_diff = 0
            while (2 ** prefix_diff) < num_subnets:
                prefix_diff += 1
            
            new_prefix = network.prefixlen + prefix_diff
            if new_prefix > 32:
                return ["错误: 无法划分为请求数量的子网"]
            
            subnets = list(network.subnets(new_prefix=new_prefix))
            return [str(s) for s in subnets[:num_subnets]]
        except ValueError as e:
            return [f"错误: {e}"]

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
                        issues.append(f"Line {i+1}: VLAN ID {vid} out of range (1-4094)")
            
            # Check 2: Interface name format (Basic)
            if line.startswith("interface"):
                if "GigabitEthernet" not in line and "Ethernet" not in line and "Vlanif" not in line and "LoopBack" not in line:
                     issues.append(f"Line {i+1}: Unknown interface type")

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
                     issues.append(f"Line {i+1}: Invalid IP address format")
                except IndexError:
                     pass

        return issues
