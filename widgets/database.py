import sqlite3
import os
from datetime import datetime

class DatabaseManager:
    def __init__(self, db_path="network_tools.db"):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Speedtest Table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS speedtest_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                server_name TEXT,
                ping REAL,
                download REAL,
                upload REAL,
                jitter REAL,
                packet_loss REAL
            )
        ''')
        
        conn.commit()
        conn.close()

    def add_speedtest_result(self, server, ping, download, upload, jitter, loss):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute('''
            INSERT INTO speedtest_history (timestamp, server_name, ping, download, upload, jitter, packet_loss)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (timestamp, server, ping, download, upload, jitter, loss))
        conn.commit()
        conn.close()

    def get_speedtest_history(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM speedtest_history ORDER BY id DESC')
        rows = cursor.fetchall()
        conn.close()
        return rows
