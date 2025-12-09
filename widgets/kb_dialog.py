from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, 
                             QTableWidgetItem, QPushButton, QHeaderView, QMessageBox,
                             QLabel, QFileDialog, QLineEdit)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from modules.ai.knowledge_base import KnowledgeBaseManager

class KBLoaderThread(QThread):
    loaded_signal = pyqtSignal(list)
    
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
    def run(self):
        data = self.manager.get_all_knowledge()
        self.loaded_signal.emit(data)

class NumericTableWidgetItem(QTableWidgetItem):
    def __lt__(self, other):
        # Retrieve raw value stored in UserRole, fallback to text
        val1 = self.data(Qt.ItemDataRole.UserRole)
        val2 = other.data(Qt.ItemDataRole.UserRole)
        
        try:
            return float(val1) < float(val2)
        except (ValueError, TypeError):
            return super().__lt__(other)

class KnowledgeBaseDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("知识库管理")
        self.resize(900, 600)
        self.init_ui()
        self.load_data()

    def format_size(self, size_in_bytes):
        if not size_in_bytes:
            return "0 B"
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_in_bytes < 1024.0:
                return f"{size_in_bytes:.2f} {unit}"
            size_in_bytes /= 1024.0
        return f"{size_in_bytes:.2f} PB"

    def init_ui(self):
        layout = QVBoxLayout()
        
        # Toolbar
        toolbar = QHBoxLayout()
        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.clicked.connect(self.load_data)
        
        self.btn_delete = QPushButton("删除选中")
        self.btn_delete.setStyleSheet("color: red;")
        self.btn_delete.clicked.connect(self.delete_item)
        
        self.btn_export = QPushButton("导出 JSON")
        self.btn_export.clicked.connect(self.export_data)
        
        self.btn_import = QPushButton("导入 JSON")
        self.btn_import.clicked.connect(self.import_data)
        
        self.btn_backup = QPushButton("立即备份")
        self.btn_backup.clicked.connect(self.backup_db)
        
        toolbar.addWidget(self.btn_refresh)
        toolbar.addWidget(self.btn_import)
        toolbar.addWidget(self.btn_export)
        toolbar.addWidget(self.btn_backup)
        toolbar.addStretch()
        toolbar.addWidget(self.btn_delete)
        
        layout.addLayout(toolbar)
        
        # Search
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel("搜索内容:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("输入关键词过滤...")
        self.search_input.textChanged.connect(self.filter_table)
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)
        
        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels(["ID", "文件名称", "厂商", "类型", "大小", "标签", "投喂时间", "内容预览"])
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setSortingEnabled(True) # Enable sorting
        layout.addWidget(self.table)
        
        # Status Bar with Stats
        self.status_layout = QHBoxLayout()
        self.status_label = QLabel("就绪")
        self.total_size_label = QLabel("总存储: 0 B")
        self.status_layout.addWidget(self.status_label)
        self.status_layout.addStretch()
        self.status_layout.addWidget(self.total_size_label)
        layout.addLayout(self.status_layout)
        
        self.setLayout(layout)

    def load_data(self):
        self.status_label.setText("正在加载数据...")
        self.loader = KBLoaderThread(self.manager)
        self.loader.loaded_signal.connect(self.populate_table)
        self.loader.start()

    def populate_table(self, data):
        self.full_data = data
        self.filter_table()
        # Initial status update handled in filter_table

    def filter_table(self):
        self.table.setSortingEnabled(False) # Disable sorting while populating
        filter_text = self.search_input.text().lower()
        rows = []
        total_bytes = 0
        
        for item in self.full_data:
            if filter_text in item.get('content', '').lower() or \
               filter_text in item.get('source', '').lower() or \
               filter_text in item.get('vendor', '').lower() or \
               filter_text in item.get('tags', '').lower():
                rows.append(item)
                total_bytes += item.get('file_size', 0)
                
        self.table.setRowCount(0)
        for i, item in enumerate(rows):
            self.table.insertRow(i)
            
            # ID (Sortable)
            id_item = NumericTableWidgetItem(str(item.get('id', '')))
            id_item.setData(Qt.ItemDataRole.UserRole, item.get('id', 0)) # Sort by ID
            self.table.setItem(i, 0, id_item)
            
            self.table.setItem(i, 1, QTableWidgetItem(item.get('source', '')))
            self.table.setItem(i, 2, QTableWidgetItem(item.get('vendor', 'Unknown')))
            self.table.setItem(i, 3, QTableWidgetItem(item.get('file_type', 'TXT')))
            
            # Size (Sortable & Formatted)
            size_bytes = item.get('file_size', 0)
            size_str = self.format_size(size_bytes)
            size_item = NumericTableWidgetItem(size_str)
            size_item.setData(Qt.ItemDataRole.UserRole, size_bytes) # Sort by raw bytes
            self.table.setItem(i, 4, size_item)
            
            self.table.setItem(i, 5, QTableWidgetItem(item.get('tags', '')))
            self.table.setItem(i, 6, QTableWidgetItem(item.get('created_at', '')))
            
            content = item.get('content', '')
            preview = content[:50].replace('\n', ' ') + "..." if content else ""
            self.table.setItem(i, 7, QTableWidgetItem(preview))
            
            # Store full ID in user role for deletion (reuse column 0's UserRole for ID retrieval)
            # Actually, my custom item uses UserRole for sorting.
            # I can just use the text of column 0 for deletion ID since it's the ID.
            
        self.table.setSortingEnabled(True) # Re-enable sorting
        self.status_label.setText(f"共加载 {len(rows)} 条知识")
        self.total_size_label.setText(f"总存储: {self.format_size(total_bytes)}")

    def delete_item(self):
        row = self.table.currentRow()
        if row < 0:
            return
            
        # Get ID from text of column 0
        try:
            kid = int(self.table.item(row, 0).text())
        except:
            return

        if QMessageBox.question(self, "确认", "确定要删除这条知识吗？") == QMessageBox.StandardButton.Yes:
            if self.manager.delete_knowledge(kid):
                self.load_data()
            else:
                QMessageBox.warning(self, "错误", "删除失败")

    def export_data(self):
        fname, _ = QFileDialog.getSaveFileName(self, "导出知识库", "kb_export.json", "JSON Files (*.json)")
        if fname:
            if self.manager.export_data(fname):
                QMessageBox.information(self, "成功", "导出成功")
            else:
                QMessageBox.critical(self, "错误", "导出失败")

    def import_data(self):
        fname, _ = QFileDialog.getOpenFileName(self, "导入知识库", "", "JSON Files (*.json)")
        if fname:
            count = self.manager.import_data(fname)
            if count >= 0:
                QMessageBox.information(self, "成功", f"成功导入 {count} 条知识")
                self.load_data()
            else:
                QMessageBox.critical(self, "错误", "导入失败")

    def backup_db(self):
        path = self.manager.backup_db()
        if path:
            QMessageBox.information(self, "成功", f"备份已保存至:\n{path}")
        else:
            QMessageBox.critical(self, "错误", "备份失败")
