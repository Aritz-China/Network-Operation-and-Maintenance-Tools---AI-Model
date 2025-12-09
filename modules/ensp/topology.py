import json
import ipaddress

class TopologyParser:
    def __init__(self):
        self.supported_devices = ["S3700", "S5700", "CE6800", "AR2220", "NE40E", "USG6000"]
        self.devices = {}
        self.links = []
        self.subnets = []

    def load_topology(self, json_data):
        """
        Load and validate topology data from a JSON string or dict.
        """
        if isinstance(json_data, str):
            try:
                data = json.loads(json_data)
            except json.JSONDecodeError as e:
                return {"success": False, "error": f"无效的 JSON: {e}"}
        else:
            data = json_data

        # Validate structure
        if "devices" not in data or "links" not in data:
            return {"success": False, "error": "缺少 'devices' 或 'links' 键"}

        # Parse Devices
        self.devices = {}
        for dev in data["devices"]:
            if "id" not in dev or "type" not in dev:
                return {"success": False, "error": "设备缺少 'id' 或 'type'"}
            
            # Check device type support
            # For now we just warn or accept, but strictly we could filter
            # if dev["type"] not in self.supported_devices:
            #     pass 
            
            if dev["id"] in self.devices:
                return {"success": False, "error": f"重复的设备 ID: {dev['id']}"}
            
            self.devices[dev["id"]] = dev

        # Parse Links
        self.links = data["links"]
        for link in self.links:
            if not all(k in link for k in ("src", "src_port", "dst", "dst_port")):
                return {"success": False, "error": "无效的链路定义"}
            
            if link["src"] not in self.devices or link["dst"] not in self.devices:
                return {"success": False, "error": f"链路引用了未知设备: {link}"}

        # Parse IP Allocation (Optional)
        if "ip_allocation" in data:
            self.subnets = data["ip_allocation"]

        return {"success": True, "message": f"已加载 {len(self.devices)} 个设备和 {len(self.links)} 条链路。"}

    def allocate_ips(self):
        """
        Auto-allocate IP addresses for links with 'auto_ip' set to True.
        Requires a pool definition in the topology.
        """
        allocations = []
        # Simple allocator: Just assigns /30 subnets from a master CIDR for P2P links
        # This is a basic implementation for the requirement.
        
        # Find a master pool
        master_pool = None
        for subnet in self.subnets:
             if subnet.get("usage") == "p2p_pool":
                 master_pool = subnet.get("cidr")
                 break
        
        if not master_pool:
            return ["未定义用于自动分配的 P2P IP 地址池"]

        try:
            network = ipaddress.ip_network(master_pool)
            subnets = network.subnets(new_prefix=30)
            
            for link in self.links:
                if link.get("auto_ip"):
                    try:
                        subnet = next(subnets)
                        hosts = list(subnet.hosts())
                        link["src_ip"] = f"{hosts[0]}/{subnet.prefixlen}"
                        link["dst_ip"] = f"{hosts[1]}/{subnet.prefixlen}"
                        allocations.append(f"链路 {link['src']}-{link['dst']}: 已分配 {subnet}")
                    except StopIteration:
                        return allocations + ["错误: IP 地址池已耗尽"]
                        
            return allocations
        except ValueError as e:
            return [f"IP 分配错误: {e}"]

    def generate_topology_config(self):
        """
        Generate basic configuration for all devices in the topology.
        Returns a dict of {device_id: config_text}
        """
        configs = {}
        for dev_id, dev_data in self.devices.items():
            lines = []
            lines.append("sysname " + dev_id)
            
            # Loopback Interfaces
            if "loopbacks" in dev_data:
                for lb in dev_data["loopbacks"]:
                    lines.append(f"interface LoopBack{lb['id']}")
                    if "ip" in lb:
                        ip, mask = lb["ip"].split('/')
                        lines.append(f" ip address {ip} {mask}")
                    lines.append("quit")

            configs[dev_id] = lines

        # Process Links to generate Interface configs
        for link in self.links:
            src = link["src"]
            dst = link["dst"]
            
            # Src Config
            configs[src].append(f"interface {link['src_port']}")
            configs[src].append(f" description Connect to {dst} {link['dst_port']}")
            if "src_ip" in link:
                ip, mask = link["src_ip"].split('/')
                configs[src].append(f" ip address {ip} {mask}")
            elif "vlan" in link:
                configs[src].append(f" port link-type {link.get('link_type', 'access')}")
                configs[src].append(f" port default vlan {link['vlan']}")
            configs[src].append("quit")

            # Dst Config
            configs[dst].append(f"interface {link['dst_port']}")
            configs[dst].append(f" description Connect to {src} {link['src_port']}")
            if "dst_ip" in link:
                ip, mask = link["dst_ip"].split('/')
                configs[dst].append(f" ip address {ip} {mask}")
            elif "vlan" in link:
                configs[dst].append(f" port link-type {link.get('link_type', 'access')}")
                configs[dst].append(f" port default vlan {link['vlan']}")
            configs[dst].append("quit")

        # Process Protocols (OSPF, BGP)
        for dev_id, dev_data in self.devices.items():
            if "protocols" in dev_data:
                # OSPF
                if "ospf" in dev_data["protocols"]:
                    ospf = dev_data["protocols"]["ospf"]
                    configs[dev_id].append(f"ospf {ospf.get('process_id', 1)} router-id {ospf.get('router_id', '1.1.1.1')}")
                    for area in ospf.get("areas", []):
                        configs[dev_id].append(f" area {area['id']}")
                        for net in area.get("networks", []):
                            configs[dev_id].append(f"  network {net['ip']} {net['wildcard']}")
                        configs[dev_id].append(" quit")
                    configs[dev_id].append("quit")
                
                # BGP
                if "bgp" in dev_data["protocols"]:
                    bgp = dev_data["protocols"]["bgp"]
                    configs[dev_id].append(f"bgp {bgp['as_number']}")
                    if "router_id" in bgp:
                        configs[dev_id].append(f" router-id {bgp['router_id']}")
                    for peer in bgp.get("peers", []):
                        configs[dev_id].append(f" peer {peer['ip']} as-number {peer['as_number']}")
                        if "connect_interface" in peer:
                            configs[dev_id].append(f" peer {peer['ip']} connect-interface {peer['connect_interface']}")
                    configs[dev_id].append("quit")

        # Join configs
        final_configs = {}
        for dev_id, lines in configs.items():
            final_configs[dev_id] = "\n".join(lines)
            
        return final_configs
