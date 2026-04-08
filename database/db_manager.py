# database/db_manager.py
import sqlite3
import os

# Đường dẫn tự động tạo file database.sqlite trong thư mục data/
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DB_DIR, "recruitment_db.sqlite")

class DatabaseManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DatabaseManager, cls).__new__(cls)
            os.makedirs(DB_DIR, exist_ok=True)
            cls._instance._init_db()
        return cls._instance

    def get_connection(self):
        # Thiết lập kết nối SQLite, cho phép đa luồng (check_same_thread=False)
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row # Trả về dạng Dictionary giống hệt MySQL
        return conn

    def _init_db(self):
        """Tự động tạo bảng nếu máy khách hàng chưa có"""
        query_template = """
        CREATE TABLE IF NOT EXISTS content_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT UNIQUE,
            content TEXT,
            image_paths TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
        query_history = """
        CREATE TABLE IF NOT EXISTS post_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT,
            account_id TEXT,
            title TEXT,
            target_url TEXT,
            status TEXT DEFAULT 'PENDING',
            post_url TEXT,
            error_message TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
        with self.get_connection() as conn:
            conn.execute(query_template)
            conn.execute(query_history)
            conn.commit()

    def execute_query(self, query, params=None, commit=False):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, params or ())
                if commit:
                    conn.commit()
                    return cursor.lastrowid
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            print(f"Database Error: {e}")
            return []

    # --- CÁC HÀM XỬ LÝ (Giữ nguyên logic, chỉ đổi %s thành ? cho chuẩn SQLite) ---
    def add_post_log(self, data: dict):
        query = "INSERT INTO post_history (platform, account_id, title, target_url, status) VALUES (?, ?, ?, ?, 'PENDING')"
        params = (data['platform'], data['account_id'], data['title'], data['target_url'])
        return self.execute_query(query, params, commit=True)

    def update_post_status(self, log_id, status, post_url=None, error_msg=None):
        query = "UPDATE post_history SET status = ?, post_url = ?, error_message = ? WHERE id = ?"
        self.execute_query(query, (status, post_url, error_msg, log_id), commit=True)

    def get_all_template_titles(self):
        query = "SELECT title FROM content_templates ORDER BY created_at DESC"
        results = self.execute_query(query)
        return [row['title'] for row in results] if results else []

    def check_title_exists(self, title):
        query = "SELECT id FROM content_templates WHERE title = ?"
        result = self.execute_query(query, (title,))
        return len(result) > 0 if result else False

    def save_template(self, title, content, image_paths=""):
        query = "INSERT INTO content_templates (title, content, image_paths) VALUES (?, ?, ?)"
        return self.execute_query(query, (title, content, image_paths), commit=True)

    def update_template(self, title, content, image_paths=""):
        query = "UPDATE content_templates SET content = ?, image_paths = ? WHERE title = ?"
        return self.execute_query(query, (content, image_paths, title), commit=True)
    
    def get_content_by_title(self, title):
        query = "SELECT content, image_paths FROM content_templates WHERE title = ?"
        result = self.execute_query(query, (title,))
        if result:
            return {
                "content": result[0]['content'],
                "image_paths": result[0].get('image_paths', '')
            }
        return None