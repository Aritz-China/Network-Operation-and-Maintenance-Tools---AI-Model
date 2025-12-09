import re
import json
import urllib.request
import urllib.error

class LLMClient:
    def __init__(self, api_key, api_url, model):
        self.api_key = api_key
        self.api_url = api_url
        self.model = model
        self.knowledge_base_data = [] # Store as list of dicts

    def set_knowledge_base(self, data):
        """
        Set knowledge base data.
        :param data: List of dicts or string (legacy)
        """
        if isinstance(data, list):
            self.knowledge_base_data = data
        else:
            # Fallback for string input
            self.knowledge_base_data = [{"content": str(data), "source": "Legacy", "tags": ""}]

    def _get_relevant_context(self, query):
        """
        Retrieve relevant context from knowledge base based on query keywords.
        Limit output to avoid exceeding context window.
        """
        if not self.knowledge_base_data:
            return ""
        
        # 1. Simple Keyword Matching Strategy
        try:
            query_words = set(re.findall(r'\w+', query.lower()))
            if not query_words:
                return ""

            scored_items = []
            for item in self.knowledge_base_data:
                content = item.get('content', '')
                tags = item.get('tags', '') or ''
                source = item.get('source', '')
                
                # Calculate score
                score = 0
                content_lower = content.lower()
                tags_lower = tags.lower()
                
                for word in query_words:
                    if word in content_lower:
                        score += 1
                    if word in tags_lower:
                        score += 3 # Higher weight for tags
                
                if score > 0:
                    scored_items.append((score, item))
            
            # 2. Sort by score descending
            scored_items.sort(key=lambda x: x[0], reverse=True)
            
            # 3. Select top items within token limit (approx 15000 chars ~ 3-5k tokens)
            MAX_CHARS = 15000
            selected_context = ""
            current_chars = 0
            
            # Always include top 3 items if they exist, then check size
            for i, (score, item) in enumerate(scored_items):
                text = f"\n--- Source: {item.get('source', 'Unknown')} (Tags: {item.get('tags','')}) ---\n{item.get('content', '')}\n"
                
                if current_chars + len(text) > MAX_CHARS and i >= 3:
                    break
                    
                selected_context += text
                current_chars += len(text)
                
            return selected_context
            
        except Exception as e:
            print(f"Error in context retrieval: {e}")
            return ""

    def audit_config(self, config_text, device_type):
        """
        Analyze network configuration for security risks and compliance issues.
        """
        system_content = (
            "你是一位网络安全审计专家。"
            "你的目标是分析提供的网络配置文件，查找安全风险、合规性违规和配置错误。\n"
            "输出格式：\n"
            "提供一个 JSON 格式的问题列表。每个问题应包含以下字段：\n"
            "- 'name': 问题简述 (中文)\n"
            "- 'severity': 严重程度 (高危/中危/低危)\n"
            "- 'description': 详细解释 (中文)\n"
            "- 'suggestion': 修复建议 (中文)\n"
            "请不要输出 Markdown 代码块，如果可能请直接输出原始 JSON 字符串，或者用 ```json``` 包裹。"
        )

        user_prompt = f"设备类型: {device_type}\n配置内容:\n{config_text}"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        data = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_content},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2
        }
        
        try:
            # Ensure URL doesn't double-append path if user included it
            url = self.api_url.rstrip('/')
            if not url.endswith("/chat/completions"):
                url = f"{url}/chat/completions"
                
            req = urllib.request.Request(
                url,
                data=json.dumps(data).encode('utf-8'),
                headers=headers
            )
            
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode('utf-8'))
                content = result['choices'][0]['message']['content']
                
                # Clean up markdown
                content = content.replace("```json", "").replace("```", "").strip()
                
                try:
                    return json.loads(content)
                except json.JSONDecodeError:
                    return [{"name": "AI Parsing Error", "severity": "Medium", "description": "Raw Output: " + content[:200], "suggestion": "Check AI raw response"}]
                    
        except Exception as e:
            return [{"name": "AI API Error", "severity": "High", "description": str(e), "suggestion": "Check connection settings"}]

    def query(self, text, device_type):
        # Construct a flexible system prompt
        system_content = (
            "You are an expert network engineer and intelligent assistant. "
            "Your primary goal is to generate network configuration commands, but you must also answer general questions.\n"
            "Rules:\n"
            "1. If the user asks for network configuration, output ONLY the commands for the specified device. "
            "Do not include markdown formatting (like ```) if possible, just raw commands. "
            "Do not add explanations for config generation unless requested.\n"
            "2. If the user asks a general question or a question unrelated to network configuration, answer it normally and helpfully as an AI assistant.\n"
            "3. Use the provided Knowledge Base (if any) to learn from user-provided files and improve your answers.\n"
            "4. At the VERY END of your response, strictly on a new line, output metadata in this format:\n"
            "[METADATA] Category: <Config/General/Knowledge>, Confidence: <0-100>"
        )

        # Retrieve relevant context instead of dumping everything
        context = self._get_relevant_context(text)
        if context:
            system_content += f"\n\n[Relevant Knowledge Base/Context]:\n{context}\n"

        user_prompt = f"Device Type: {device_type}\nUser Input: {text}"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        data = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_content},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.3
        }
        
        try:
            # Ensure URL doesn't double-append path if user included it
            url = self.api_url.rstrip('/')
            if not url.endswith("/chat/completions"):
                url = f"{url}/chat/completions"
                
            req = urllib.request.Request(
                url,
                data=json.dumps(data).encode('utf-8'),
                headers=headers
            )
            
            with urllib.request.urlopen(req, timeout=30) as response:
                result = json.loads(response.read().decode('utf-8'))
                content = result['choices'][0]['message']['content']
                
                # Parse Metadata
                confidence = 0
                category = "Unknown"
                
                # Look for metadata line
                meta_match = re.search(r'\[METADATA\] Category: (\w+), Confidence: (\d+)', content)
                if meta_match:
                    category = meta_match.group(1)
                    confidence = int(meta_match.group(2))
                    # Remove metadata line from content
                    content = content.replace(meta_match.group(0), "").strip()
                
                # Clean up any markdown if LLM ignores instruction
                content = content.replace("```bash", "").replace("```shell", "").replace("```", "").strip()
                
                return {
                    "content": content,
                    "meta": {
                        "category": category,
                        "confidence": confidence,
                        "model": self.model
                    }
                }
                
        except urllib.error.HTTPError as e:
            try:
                error_body = e.read().decode('utf-8')
                error_json = json.loads(error_body)
                error_msg = error_json.get('error', {}).get('message', str(e))
                return {"error": f"# LLM API Error ({e.code}): {error_msg}"}
            except:
                return {"error": f"# LLM API Error ({e.code}): {e.reason}"}
        except Exception as e:
            return {"error": f"# LLM Error: {str(e)}"}

class NLPProcessor:
    def __init__(self):
        self.llm_client = None
        self.cached_kb = [] # Initialize as list

    def configure_llm(self, api_url, api_key, model):
        if api_url and api_key and model:
            # Ensure correct argument order: key, url, model
            self.llm_client = LLMClient(api_key, api_url, model)
            # Restore KB if exists
            if self.cached_kb:
                self.llm_client.set_knowledge_base(self.cached_kb)
        else:
            self.llm_client = None

    def set_knowledge_base(self, data):
        """
        Set knowledge base context for LLM.
        :param data: List of dicts
        """
        self.cached_kb = data
        if self.llm_client:
            self.llm_client.set_knowledge_base(data)

    def audit_config(self, config_text, device_type):
        """
        Audit configuration using LLM.
        """
        if not self.llm_client:
            raise Exception("LLM 客户端未配置，请先在设置中配置 AI API。")
        return self.llm_client.audit_config(config_text, device_type)

    def parse(self, text, device_type):
        """
        Parse natural language text into network device commands.
        If LLM is configured, use it. Otherwise fallback to regex.
        """
        # If LLM is active, try it first
        if self.llm_client:
            try:
                result = self.llm_client.query(text, device_type)
                if isinstance(result, dict) and "error" in result:
                     pass # Fall through to fallback on error? Or return error?
                     # Let's return error if it's an API error
                     return result
                return result
            except Exception:
                pass # Fallback to regex on error

        # Fallback to local regex engine
        lines = text.strip().split('\n')
        commands = []
        device_type = device_type.lower()

        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            cmd = self._process_line(line, device_type)
            if cmd:
                commands.append(cmd)
            else:
                commands.append(f"# 无法理解: {line}")

        return {
            "content": "\n".join(commands) + "\n",
            "meta": {
                "category": "Regex",
                "confidence": 100,
                "model": "Local"
            }
        }

    def _process_line(self, text, device_type):
        # Normalize text
        text_lower = text.lower()
        
        # 1. Create VLAN
        # Pattern: 创建/新建 vlan 10 [name/名字 office]
        vlan_pattern = re.search(r'(创建|新建|create|add)\s*vlan\s*(\d+)(?:\s+(?:name|名字|描述)\s+(\w+))?', text_lower)
        if vlan_pattern:
            vlan_id = vlan_pattern.group(2)
            vlan_name = vlan_pattern.group(3)
            
            if device_type == 'cisco':
                cmds = [f"vlan {vlan_id}"]
                if vlan_name:
                    cmds.append(f"name {vlan_name}")
                cmds.append("exit")
                return "\n".join(cmds)
            else: # Huawei/H3C
                cmds = [f"vlan {vlan_id}"]
                if vlan_name:
                    cmds.append(f"description {vlan_name}")
                cmds.append("quit")
                return "\n".join(cmds)

        # 2. Interface IP
        # Pattern: 配置/设置 接口 G0/0/1 IP 192.168.1.1 24 (or mask 255.255.255.0)
        int_ip_pattern = re.search(r'(配置|设置|config|set)\s*(?:接口|interface|int)\s*([a-zA-Z0-9/\-]+)\s*(?:ip|address|地址)\s*([0-9.]+)(?:\s*(?:mask|掩码)\s*([0-9.]+)|(?:\s*|/)([0-9]+))?', text_lower)
        if int_ip_pattern:
            interface = int_ip_pattern.group(2)
            # Fix interface name capitalization usually required? mostly case insensitive but let's keep what user typed or capitalize first letter?
            # Let's just use what user typed but handle common abbreviations if we want (later).
            ip = int_ip_pattern.group(3)
            mask_long = int_ip_pattern.group(4)
            mask_short = int_ip_pattern.group(5)
            
            mask = ""
            if mask_long:
                mask = mask_long
            elif mask_short:
                mask = mask_short
            else:
                mask = "24" # Default
                
            if device_type == 'cisco':
                # Cisco needs long mask usually. Simple converter or just assume user provides correct format?
                # If user gave /24, Cisco needs 255.255.255.0. This is tricky without a converter.
                # For now, let's assume if it's short, we try our best or just append.
                # Actually Cisco often supports / notation in newer IOS, but let's stick to standard.
                # We need a simple prefix to mask converter if we want to be robust.
                real_mask = mask
                if len(mask) <= 2: # It's likely a prefix length
                    real_mask = self._cidr_to_mask(int(mask))
                
                return f"interface {interface}\nip address {ip} {real_mask}\nno shutdown\nexit"
            else: # Huawei/H3C supports mask length
                real_mask = mask
                if "." in mask: # It's a long mask
                     pass # Huawei also supports long mask
                
                return f"interface {interface}\nip address {ip} {real_mask}\nundo shutdown\nquit"

        # 3. Static Route
        # Pattern: 添加/配置 路由 0.0.0.0 0 192.168.1.1
        route_pattern = re.search(r'(添加|配置|add|config)\s*(?:静态|static)?\s*路由\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)', text_lower)
        if route_pattern:
            dest = route_pattern.group(2)
            mask = route_pattern.group(3)
            next_hop = route_pattern.group(4)
            
            if device_type == 'cisco':
                return f"ip route {dest} {mask} {next_hop}"
            else:
                return f"ip route-static {dest} {mask} {next_hop}"

        # 4. Save
        if "保存" in text_lower or "save" in text_lower:
            if device_type == 'cisco':
                return "end\nwrite memory"
            else:
                return "return\nsave force"

        # 5. Interface Description
        desc_pattern = re.search(r'(配置|设置|config|set)\s*(?:接口|interface|int)\s*([a-zA-Z0-9/\-]+)\s*(?:描述|description|desc)\s*(.+)', text_lower)
        if desc_pattern:
            interface = desc_pattern.group(2)
            desc = desc_pattern.group(3)
            
            if device_type == 'cisco':
                return f"interface {interface}\ndescription {desc}\nexit"
            else:
                return f"interface {interface}\ndescription {desc}\nquit"

        # 6. Trunk Port
        # Pattern: 设置 G0/0/1 为 trunk 允许 vlan 10 20
        trunk_pattern = re.search(r'(设置|config|set)\s*([a-zA-Z0-9/\-]+)\s*(?:为|mode)\s*trunk(?:\s*(?:允许|allow)\s*vlan\s*(.+))?', text_lower)
        if trunk_pattern:
            interface = trunk_pattern.group(2)
            vlans = trunk_pattern.group(3) or "all"
            
            if device_type == 'cisco':
                return f"interface {interface}\nswitchport mode trunk\nswitchport trunk allowed vlan {vlans}\nexit"
            else:
                # Huawei syntax: port trunk allow-pass vlan ...
                return f"interface {interface}\nport link-type trunk\nport trunk allow-pass vlan {vlans}\nquit"

        # 7. Access Port
        # Pattern: 设置 G0/0/1 为 access vlan 10
        access_pattern = re.search(r'(设置|config|set)\s*([a-zA-Z0-9/\-]+)\s*(?:为|mode)\s*access\s*(?:vlan\s*)?(\d+)', text_lower)
        if access_pattern:
            interface = access_pattern.group(2)
            vlan = access_pattern.group(3)
            
            if device_type == 'cisco':
                return f"interface {interface}\nswitchport mode access\nswitchport access vlan {vlan}\nexit"
            else:
                return f"interface {interface}\nport link-type access\nport default vlan {vlan}\nquit"

        # 8. Undo/Shutdown
        # Pattern: 关闭/开启 接口 G0/0/1
        shutdown_pattern = re.search(r'(关闭|shutdown|disable)\s*(?:接口|interface|int)\s*([a-zA-Z0-9/\-]+)', text_lower)
        if shutdown_pattern:
            interface = shutdown_pattern.group(2)
            if device_type == 'cisco':
                return f"interface {interface}\nshutdown\nexit"
            else:
                return f"interface {interface}\nshutdown\nquit"
                
        noshutdown_pattern = re.search(r'(开启|启用|no shutdown|enable)\s*(?:接口|interface|int)\s*([a-zA-Z0-9/\-]+)', text_lower)
        if noshutdown_pattern:
            interface = noshutdown_pattern.group(2)
            if device_type == 'cisco':
                return f"interface {interface}\nno shutdown\nexit"
            else:
                return f"interface {interface}\nundo shutdown\nquit"

        return None

    def _cidr_to_mask(self, cidr):
        mask = [0, 0, 0, 0]
        for i in range(cidr):
            mask[i // 8] = mask[i // 8] + (1 << (7 - i % 8))
        return ".".join(map(str, mask))
