import sqlite3
import os
import json
import base64
import hashlib
import shutil
import re
from datetime import datetime
from cryptography.fernet import Fernet
from PyQt6.QtCore import QObject, pyqtSignal

# Import document processors
try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

try:
    import docx
except ImportError:
    docx = None

try:
    from pptx import Presentation
except ImportError:
    Presentation = None

class KnowledgeBaseManager(QObject):
    # Signals for async ops if needed
    
    def __init__(self, db_path=None, key_path=None, repo_root=None):
        super().__init__()
        
        # Determine valid user data directory
        self.app_data_dir = self._get_app_data_dir()
        if not os.path.exists(self.app_data_dir):
            os.makedirs(self.app_data_dir)

        self.db_path = db_path if db_path else os.path.join(self.app_data_dir, "knowledge_base.db")
        self.key_path = key_path if key_path else os.path.join(self.app_data_dir, "kb_key.key")
        self.repo_root = repo_root if repo_root else os.path.join(self.app_data_dir, "knowledge_repo")
        
        self.cipher = None
        self._init_encryption()
        self._init_db()
        self._init_repo()

    def _get_app_data_dir(self):
        """Get a writable directory for application data."""
        if os.name == 'nt':
            # Windows: %APPDATA%\NetworkToolkit
            base_path = os.environ.get('APPDATA')
            if base_path:
                return os.path.join(base_path, "NetworkToolkit")
        
        # Fallback or Linux/Mac: ~/.network_toolkit
        return os.path.join(os.path.expanduser("~"), ".network_toolkit")

    def _init_encryption(self):
        if os.path.exists(self.key_path):
            with open(self.key_path, 'rb') as f:
                key = f.read()
        else:
            key = Fernet.generate_key()
            with open(self.key_path, 'wb') as f:
                f.write(key)
        self.cipher = Fernet(key)

    def _init_repo(self):
        if not os.path.exists(self.repo_root):
            os.makedirs(self.repo_root)

    def _encrypt(self, text):
        if not text: return b""
        return self.cipher.encrypt(text.encode('utf-8'))

    def _decrypt(self, data):
        if not data: return ""
        try:
            return self.cipher.decrypt(data).decode('utf-8')
        except:
            return "[Decryption Failed]"

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Knowledge Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS knowledge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content BLOB,
                source TEXT,
                tags TEXT,
                content_hash TEXT UNIQUE,
                created_at TEXT,
                file_path TEXT,
                file_type TEXT,
                vendor TEXT,
                original_name TEXT,
                file_size INTEGER
            )
        ''')
        
        # Operation Log Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS operation_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_type TEXT,
                operator TEXT,
                target_file TEXT,
                details TEXT,
                timestamp TEXT
            )
        ''')
        
        conn.commit()
        conn.close()

    def _log_operation(self, op_type, operator, target, details):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute('''
                INSERT INTO operation_log (operation_type, operator, target_file, details, timestamp)
                VALUES (?, ?, ?, ?, ?)
            ''', (op_type, operator, target, details, timestamp))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Logging failed: {e}")

    def detect_vendor(self, text_content, filename):
        vendors = {
            "H3C": [r"H3C", r"华三"],
            "Huawei": [r"Huawei", r"华为", r"FusionServer", r"Kunpeng", r"鲲鹏", r"Ascend", r"昇腾"],
            "Cisco": [r"Cisco", r"思科"],
            "VMware": [r"VMware", r"ESXi", r"vCenter", r"vSphere", r"威睿"],
            "Ruijie": [r"Ruijie", r"锐捷"],
            "ZTE": [r"ZTE", r"中兴"],
            "DELL": [r"DELL", r"PowerEdge", r"iDRAC", r"戴尔"],
            "Inspur": [r"Inspur", r"浪潮"],
            "Lenovo": [r"Lenovo", r"ThinkSystem", r"XClarity", r"联想"],
            "SuperFusion": [r"SuperFusion", r"超聚变", r"FusionOS"]
        }
        
        # Priority 1: Filename
        for vendor, patterns in vendors.items():
            for p in patterns:
                if re.search(p, filename, re.IGNORECASE):
                    return vendor
        
        # Priority 2: Content (First 1000 chars)
        sample = text_content[:1000] if text_content else ""
        for vendor, patterns in vendors.items():
            for p in patterns:
                if re.search(p, sample, re.IGNORECASE):
                    return vendor
                    
        return "Unknown"

    def extract_text(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        content = ""
        
        try:
            if ext == '.txt' or ext == '.conf' or ext == '.log' or ext == '.cfg':
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
            
            elif ext == '.pdf' and PyPDF2:
                with open(file_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    for page in reader.pages:
                        content += page.extract_text() + "\n"
            
            elif ext == '.docx' and docx:
                doc = docx.Document(file_path)
                for para in doc.paragraphs:
                    content += para.text + "\n"
            
            elif ext == '.pptx' and Presentation:
                prs = Presentation(file_path)
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text"):
                            content += shape.text + "\n"
            else:
                return None, "Unsupported format or missing library"
                
        except Exception as e:
            return None, str(e)
            
        return content, None

    def process_file_upload(self, file_path, operator="User"):
        if not os.path.exists(file_path):
            return False, "File not found"
            
        # 1. Extract Text
        content, error = self.extract_text(file_path)
        if error:
            return False, f"Extraction failed: {error}"
        
        if not content.strip():
            return False, "Empty content"

        # 2. Metadata
        filename = os.path.basename(file_path)
        file_size = os.path.getsize(file_path)
        ext = os.path.splitext(filename)[1].lower()
        file_type = ext.replace('.', '').upper()
        
        # 3. Vendor Detection
        vendor = self.detect_vendor(content, filename)
        
        # 4. Generate Target Path (Repo/YYYY-MM-DD/Vendor/Type/)
        # But user requested "Generate time dimension directory", "Generate type dimension directory", "Generate vendor dimension directory".
        # We can't put one file in 3 places physically.
        # We will use Time/Vendor structure as primary physical storage.
        
        date_str = datetime.now().strftime("%Y-%m-%d")
        target_dir = os.path.join(self.repo_root, date_str, vendor)
        
        if not os.path.exists(target_dir):
            os.makedirs(target_dir)
            
        # 5. Naming Convention: [Vendor][Type]OriginalName
        new_filename = f"[{vendor}][{file_type}]{filename}"
        target_path = os.path.join(target_dir, new_filename)
        
        # Handle collision
        if os.path.exists(target_path):
            timestamp = datetime.now().strftime("%H%M%S")
            new_filename = f"[{vendor}][{file_type}]{timestamp}_{filename}"
            target_path = os.path.join(target_dir, new_filename)
            
        # 6. Copy File
        try:
            shutil.copy2(file_path, target_path)
        except Exception as e:
            return False, f"File copy failed: {e}"
            
        # 7. Add to DB
        if self.add_knowledge(content, source=filename, tags=f"{vendor},{file_type}", 
                              file_path=target_path, file_type=file_type, 
                              vendor=vendor, original_name=filename, file_size=file_size):
            
            self._log_operation("UPLOAD", operator, new_filename, f"Success. Vendor: {vendor}, Size: {file_size}")
            return True, "Success"
        else:
            self._log_operation("UPLOAD_FAIL", operator, filename, "DB Insert Failed")
            return False, "Database insertion failed (possibly duplicate)"

    def add_knowledge(self, content, source="User", tags="", file_path="", file_type="", vendor="", original_name="", file_size=0):
        if not content: return False
        
        content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
        encrypted_content = self._encrypt(content)
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Check if columns exist (migration for existing DB)
            cursor.execute("PRAGMA table_info(knowledge)")
            columns = [info[1] for info in cursor.fetchall()]
            if 'file_path' not in columns:
                cursor.execute("ALTER TABLE knowledge ADD COLUMN file_path TEXT")
                cursor.execute("ALTER TABLE knowledge ADD COLUMN file_type TEXT")
                cursor.execute("ALTER TABLE knowledge ADD COLUMN vendor TEXT")
                cursor.execute("ALTER TABLE knowledge ADD COLUMN original_name TEXT")
                cursor.execute("ALTER TABLE knowledge ADD COLUMN file_size INTEGER")
            
            cursor.execute('''
                INSERT OR IGNORE INTO knowledge 
                (content, source, tags, content_hash, created_at, file_path, file_type, vendor, original_name, file_size)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (encrypted_content, source, tags, content_hash, created_at, file_path, file_type, vendor, original_name, file_size))
            
            rows_affected = cursor.rowcount
            conn.commit()
            conn.close()
            return rows_affected > 0
        except Exception as e:
            print(f"Error adding knowledge: {e}")
            return False

    def get_all_knowledge(self):
        results = []
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Handle schema evolution safely
            cursor.execute("PRAGMA table_info(knowledge)")
            columns = [info[1] for info in cursor.fetchall()]
            
            if 'vendor' in columns:
                query = 'SELECT id, content, source, tags, created_at, vendor, file_type, file_path, file_size FROM knowledge ORDER BY created_at DESC'
            else:
                query = 'SELECT id, content, source, tags, created_at FROM knowledge ORDER BY created_at DESC'
                
            cursor.execute(query)
            rows = cursor.fetchall()
            conn.close()
            
            for row in rows:
                item = {
                    "id": row[0],
                    "content": self._decrypt(row[1]),
                    "source": row[2],
                    "tags": row[3],
                    "created_at": row[4]
                }
                if 'vendor' in columns and len(row) > 5:
                    item["vendor"] = row[5]
                    item["file_type"] = row[6]
                    item["file_path"] = row[7]
                    item["file_size"] = row[8] if len(row) > 8 else 0
                else:
                    item["vendor"] = "Unknown"
                    item["file_type"] = "TXT"
                    item["file_path"] = ""
                    
                results.append(item)
        except Exception as e:
            print(f"Error getting knowledge: {e}")
        return results

    def delete_knowledge(self, kid):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Get file path to delete physical file if needed
            # (Optional: User didn't explicitly say delete should delete physical file, but usually yes)
            # For safety, let's keep physical file or move to trash? 
            # Given "Keep original file integrity", maybe just delete from index?
            # I'll just delete from DB for now to avoid data loss.
            
            cursor.execute('DELETE FROM knowledge WHERE id = ?', (kid,))
            conn.commit()
            conn.close()
            return True
        except:
            return False

    def export_data(self, file_path):
        data = self.get_all_knowledge()
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            return True
        except:
            return False

    def import_data(self, file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            count = 0
            for item in data:
                # Calculate file size if missing
                content = item.get('content', '')
                file_size = item.get('file_size', 0)
                if file_size == 0 and content:
                    file_size = len(content.encode('utf-8'))

                # Pass all available fields to add_knowledge
                if self.add_knowledge(
                    content=content, 
                    source=item.get('source', 'Imported'), 
                    tags=item.get('tags', ''),
                    vendor=item.get('vendor', ''),
                    file_type=item.get('file_type', ''),
                    original_name=item.get('original_name', ''),
                    file_size=file_size
                ):
                    count += 1
            return count
        except Exception as e:
            print(f"Import error: {e}")
            return -1

    def backup_db(self, backup_dir="backups"):
        if not os.path.exists(backup_dir):
            os.makedirs(backup_dir)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(backup_dir, f"kb_backup_{timestamp}.db")
        
        try:
            with open(self.db_path, 'rb') as src, open(backup_path, 'wb') as dst:
                dst.write(src.read())
            return backup_path
        except:
            return None
