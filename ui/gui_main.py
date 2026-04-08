import sys
import subprocess
import os
import io
import time
import random
from datetime import datetime
import pandas as pd
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QHBoxLayout, QLabel, QLineEdit, QComboBox, 
                            QPushButton, QFileDialog, QTextEdit, QProgressBar,
                            QTabWidget, QMessageBox, QListWidget) 
from PyQt6.QtCore import QThread, pyqtSignal

from core.excel_processor import ExcelProcessor
from database.db_manager import DatabaseManager 

# 1. ÉP CONSOLE NHẬN TIẾNG VIỆT
if sys.stdout:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def setup_playwright_for_client():
    """Ép Playwright cài đặt trình duyệt vào thư mục data/browsers của App"""
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    browser_path = os.path.join(base_path, "data", "browsers")
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = browser_path
    
    if not os.path.exists(browser_path):
        print("He thong dang tai trinh duyet lan dau (khoang 100MB)... Vui long doi...")
        try:
            subprocess.run(f"playwright install chromium", shell=True, check=True)
            print("Tai trinh duyet hoan tat!")
        except Exception as e:
            print(f"Loi tai trinh duyet: {e}")

# Gọi hàm setup ngay lập tức
setup_playwright_for_client()

# ==========================================
# 1. WORKER: LUỒNG ĐĂNG BÀI (CÓ LƯU LỊCH SỬ)
# ==========================================
class AutomationWorker(QThread):
    progress_signal = pyqtSignal(int)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()

    def __init__(self, links, title, content, image_paths):
        super().__init__()
        self.links = links
        self.title = title
        self.content = content
        self.image_paths = image_paths

    def run(self):
        from core.browser_factory import BrowserFactory
        from strategies.facebook_group import FacebookStrategy
        
        self.log_signal.emit("🌐 Đang khởi động trình duyệt Playwright...")
        factory = BrowserFactory(headless=False) 
        db = DatabaseManager() 
        
        try:
            context, page = factory.create_persistent_context(user_id="default_user")
            fb_strategy = FacebookStrategy()

            for index, link in enumerate(self.links):
                self.log_signal.emit(f"🚀 Đang post Link {index + 1}/{len(self.links)}: {link}")
                
                if "facebook.com" in link:
                    # 1. Lưu trạng thái PENDING
                    log_data = {
                        'platform': 'Facebook Group',
                        'account_id': 'default_user',
                        'title': self.title,
                        'target_url': link
                    }
                    log_id = db.add_post_log(log_data) 
                    
                    # 2. Thực thi đăng bài
                    success, status = fb_strategy.execute_post(page, link, self.title, self.content, self.image_paths)
                    
                    # 3. Cập nhật kết quả vào DB
                    if success:
                        self.log_signal.emit(f"✅ THÀNH CÔNG: {status}")
                        db.update_post_status(log_id, 'SUCCESS', post_url=link)
                    else:
                        self.log_signal.emit(f"⚠️ LỖI: {status}")
                        db.update_post_status(log_id, 'FAILED', error_msg=status)
                
                self.progress_signal.emit(index + 1)
                
                if index < len(self.links) - 1:
                    time.sleep(random.randint(15, 30))

        except Exception as e:
            self.log_signal.emit(f"🔥 LỖI: {str(e)}")
            time.sleep(5)
        finally:
            factory.close()
            self.finished_signal.emit()

# ==========================================
# 2. WORKER: LUỒNG QUÉT BÌNH LUẬN
# ==========================================
class ScraperWorker(QThread):
    progress_signal = pyqtSignal(int)
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()

    # Đã giữ lại đúng 1 hàm __init__ đầy đủ
    def __init__(self, links, keywords):
        super().__init__()
        self.links = links
        self.keywords = keywords

    def run(self):
        from core.browser_factory import BrowserFactory
        from strategies.facebook_group import FacebookStrategy
        
        self.log_signal.emit("🌐 Khởi động máy quét dữ liệu...")
        factory = BrowserFactory(headless=False)
        all_scraped_data = []
        
        try:
            context, page = factory.create_persistent_context(user_id="default_user")
            fb_strategy = FacebookStrategy()

            for index, link in enumerate(self.links):
                self.log_signal.emit(f"🔍 Đang quét Link {index + 1}/{len(self.links)}: {link}")
                if "facebook.com" in link:
                    comments = fb_strategy.scrape_comments(page, link, self.keywords)
                    all_scraped_data.extend(comments)
                    self.log_signal.emit(f"✅ Thu thập được {len(comments)} bình luận từ link này.")
                
                self.progress_signal.emit(index + 1)
                time.sleep(random.uniform(2.0, 4.0))

            if all_scraped_data:
                save_dir = os.path.join(os.getcwd(), "data", "excel_information")
                os.makedirs(save_dir, exist_ok=True)
                
                # Format Tên file theo cấu trúc: Comments_Ngày_Tháng_Năm_Lan_X.xlsx
                date_str = datetime.now().strftime("%d_%m_%Y")
                existing_files = [f for f in os.listdir(save_dir) if f.startswith(f"Comments_{date_str}")]
                run_number = len(existing_files) + 1
                
                file_name = f"Comments_{date_str}_Lan_{run_number}.xlsx"
                full_path = os.path.join(save_dir, file_name)
                
                df = pd.DataFrame(all_scraped_data)
                
                # --- LOGIC ƯU TIÊN TỪ KHÓA ---
                if self.keywords and "Từ Khóa Khớp" in df.columns:
                    # Đẩy các dòng có chứa từ khóa lên trên cùng
                    df['Has_KW'] = df['Từ Khóa Khớp'] != ""
                    df = df.sort_values(by=['Has_KW'], ascending=False).drop(columns=['Has_KW'])
                
                # Cập nhật lại thứ tự cột cho đẹp
                expected_cols = ["Tên Facebook", "Link FB", "Nội Dung", "Từ Khóa Khớp", "Link Bài Viết"]
                df = df[[c for c in expected_cols if c in df.columns]]
                
                df.to_excel(full_path, index=False, engine='openpyxl')
                self.log_signal.emit(f"📁 ĐÃ LƯU THÀNH CÔNG VÀO:\n{file_name}")
            else:
                self.log_signal.emit("⚠️ Không tìm thấy bình luận nào để lưu.")

        except Exception as e:
            self.log_signal.emit(f"🔥 LỖI QUÉT: {str(e)}")
            time.sleep(5)
        finally:
            factory.close()
            self.finished_signal.emit()

# ==========================================
# 3. GIAO DIỆN CHÍNH (GUI)
# ==========================================
class RecruitmentTool(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI Recruitment Automator - v3.0 (Pro Version)")
        self.setMinimumSize(700, 650)
        self.db = DatabaseManager()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.main_layout = QVBoxLayout(central_widget)
        
        self.tabs = QTabWidget()
        self.main_layout.addWidget(self.tabs)

        self.tab_automation = QWidget()
        self.tab_content_management = QWidget()
        self.tab_scraper = QWidget()
        self.tab_file_manager = QWidget() # Tab 4 Mới

        self.tabs.addTab(self.tab_automation, "🚀 Vận hành Post bài")
        self.tabs.addTab(self.tab_content_management, "📝 Quản lý bài viết")
        self.tabs.addTab(self.tab_scraper, "📥 Quét Bình Luận")
        self.tabs.addTab(self.tab_file_manager, "📂 Quản lý File")

        self.init_automation_tab()
        self.init_content_tab()
        self.init_scraper_tab()
        self.init_file_manager_tab() # Khởi tạo giao diện Tab 4
        
        self.refresh_all_comboboxes()

    # --- KHỞI TẠO TAB 1 ---
    def init_automation_tab(self):
        layout = QVBoxLayout(self.tab_automation)
        layout.addWidget(QLabel("Tiêu đề tuyển dụng:"))
        self.txt_title = QLineEdit()
        layout.addWidget(self.txt_title)

        layout.addWidget(QLabel("Chọn nội dung mẫu:"))
        self.cbo_content = QComboBox()
        layout.addWidget(self.cbo_content)

        file_layout = QHBoxLayout()
        self.txt_excel_path = QLineEdit()
        self.btn_browse = QPushButton("Chọn File Excel Link")
        self.btn_browse.clicked.connect(lambda: self.handle_browse_file(self.txt_excel_path))
        file_layout.addWidget(self.txt_excel_path)
        file_layout.addWidget(self.btn_browse)
        layout.addLayout(file_layout)

        self.btn_start = QPushButton("BẮT ĐẦU POST BÀI")
        self.btn_start.setStyleSheet("background-color: #2ecc71; color: white; font-weight: bold; height: 40px;")
        self.btn_start.clicked.connect(self.handle_start_process)
        layout.addWidget(self.btn_start)

        self.progress_bar = QProgressBar()
        layout.addWidget(self.progress_bar)

        layout.addWidget(QLabel("Nhật ký hoạt động:"))
        self.log_display = QTextEdit()
        self.log_display.setReadOnly(True)
        self.log_display.setStyleSheet("background-color: #2c3e50; color: #ecf0f1;")
        layout.addWidget(self.log_display)

    # --- KHỞI TẠO TAB 2 ---
    def init_content_tab(self):
        layout = QVBoxLayout(self.tab_content_management)
        layout.addWidget(QLabel("Chọn bài viết có sẵn để xem/sửa:"))
        self.cbo_existing_contents = QComboBox()
        self.cbo_existing_contents.currentIndexChanged.connect(self.load_selected_content)
        layout.addWidget(self.cbo_existing_contents)

        layout.addWidget(QLabel("Tên bài viết:"))
        self.txt_new_content_title = QLineEdit()
        layout.addWidget(self.txt_new_content_title)

        layout.addWidget(QLabel("Nội dung:"))
        self.txt_content_editor = QTextEdit()
        layout.addWidget(self.txt_content_editor)

        self.selected_images = [] 
        img_layout = QHBoxLayout()
        self.btn_browse_images = QPushButton("🖼️ Chọn Hình Ảnh (Tối đa 4)")
        self.btn_browse_images.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold;")
        self.btn_browse_images.clicked.connect(self.handle_browse_images)
        self.lbl_selected_images = QLabel("Chưa có ảnh nào được chọn.")
        self.lbl_selected_images.setWordWrap(True)
        
        img_layout.addWidget(self.btn_browse_images)
        img_layout.addWidget(self.lbl_selected_images)
        layout.addLayout(img_layout)

        btn_layout = QHBoxLayout()
        self.btn_save_content = QPushButton("Lưu")
        self.btn_save_content.clicked.connect(self.handle_save_content)
        self.btn_clear_content = QPushButton("Làm mới")
        self.btn_clear_content.clicked.connect(self.clear_content_fields)
        
        btn_layout.addWidget(self.btn_clear_content)
        btn_layout.addWidget(self.btn_save_content)
        layout.addLayout(btn_layout)

    # --- KHỞI TẠO TAB 3 ---
    def init_scraper_tab(self):
        layout = QVBoxLayout(self.tab_scraper)
        layout.addWidget(QLabel("Mô tả: Tự động quét bình luận từ danh sách link bài viết và lưu ra file Excel."))
        
        file_layout = QHBoxLayout()
        self.txt_scrape_excel_path = QLineEdit()
        self.txt_scrape_excel_path.setPlaceholderText("Chọn file Excel chứa các link bài viết...")
        self.btn_scrape_browse = QPushButton("Chọn File Excel")
        self.btn_scrape_browse.clicked.connect(lambda: self.handle_browse_file(self.txt_scrape_excel_path))
        file_layout.addWidget(self.txt_scrape_excel_path)
        file_layout.addWidget(self.btn_scrape_browse)
        layout.addLayout(file_layout)

        # --- Ô NHẬP TỪ KHÓA ---
        kw_layout = QHBoxLayout()
        kw_layout.addWidget(QLabel("🔍 Từ khóa ưu tiên:"))
        self.txt_keywords = QLineEdit()
        self.txt_keywords.setPlaceholderText("Cách nhau bằng dấu phẩy. VD: quan tâm, inbox, giá, tư vấn...")
        kw_layout.addWidget(self.txt_keywords)
        layout.addLayout(kw_layout)

        self.btn_start_scrape = QPushButton("BẮT ĐẦU QUÉT BÌNH LUẬN")
        self.btn_start_scrape.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; height: 40px;")
        self.btn_start_scrape.clicked.connect(self.handle_start_scrape)
        layout.addWidget(self.btn_start_scrape)

        self.scrape_progress = QProgressBar()
        layout.addWidget(self.scrape_progress)

        layout.addWidget(QLabel("Nhật ký Quét dữ liệu:"))
        self.scrape_log = QTextEdit()
        self.scrape_log.setReadOnly(True)
        self.scrape_log.setStyleSheet("background-color: #1e272e; color: #ecf0f1;")
        layout.addWidget(self.scrape_log)

    # --- KHỞI TẠO TAB 4 ---
    def init_file_manager_tab(self):
        layout = QVBoxLayout(self.tab_file_manager)
        layout.addWidget(QLabel("Danh sách tệp dữ liệu khách hàng (Excel) đã thu thập:"))
        
        self.list_files = QListWidget()
        self.list_files.setStyleSheet("font-size: 14px; padding: 5px;")
        # Kích hoạt tính năng click đúp để mở file trực tiếp
        self.list_files.itemDoubleClicked.connect(self.open_selected_excel) 
        layout.addWidget(self.list_files)

        btn_layout = QHBoxLayout()
        self.btn_refresh_files = QPushButton("🔄 Làm mới danh sách")
        self.btn_refresh_files.setStyleSheet("background-color: #3498db; color: white; height: 35px;")
        self.btn_refresh_files.clicked.connect(self.load_excel_files)
        
        self.btn_open_folder = QPushButton("📁 Mở thư mục lưu trữ")
        self.btn_open_folder.setStyleSheet("background-color: #9b59b6; color: white; height: 35px;")
        self.btn_open_folder.clicked.connect(self.open_excel_folder)

        btn_layout.addWidget(self.btn_refresh_files)
        btn_layout.addWidget(self.btn_open_folder)
        layout.addLayout(btn_layout)
        self.load_excel_files()

    # --- CÁC HÀM TIỆN ÍCH CHUNG ---
    def append_log(self, text, target_log="post"):
        if target_log == "post":
            self.log_display.append(f"> {text}")
            self.log_display.ensureCursorVisible()
        elif target_log == "scrape":
            self.scrape_log.append(f"> {text}")
            self.scrape_log.ensureCursorVisible()

    def handle_browse_file(self, target_line_edit):
        file_path, _ = QFileDialog.getOpenFileName(self, "Chọn file Excel", "", "Excel Files (*.xlsx *.xls *.csv)")
        if file_path:
            target_line_edit.setText(file_path)

    def handle_browse_images(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Chọn hình ảnh", "", "Images (*.png *.jpg *.jpeg)")
        if files:
            if len(files) > 4:
                QMessageBox.warning(self, "Cảnh báo", "Bạn chỉ được phép chọn tối đa 4 ảnh để tránh bị chặn.")
                files = files[:4]
            self.selected_images = files
            names = [os.path.basename(f) for f in files]
            self.lbl_selected_images.setText(f"Đã chọn {len(files)} ảnh: " + ", ".join(names))

    # --- LOGIC QUẢN LÝ DB & TAB 2 ---
    def refresh_all_comboboxes(self):
        titles = self.db.get_all_template_titles()
        self.cbo_content.clear()
        self.cbo_content.addItems(titles)
        self.cbo_existing_contents.clear()
        self.cbo_existing_contents.addItems(["-- Chọn bài viết để xem --"] + titles)

    def load_selected_content(self):
        title = self.cbo_existing_contents.currentText()
        if title and title != "-- Chọn bài viết để xem --":
            data = self.db.get_content_by_title(title)
            if data:
                self.txt_new_content_title.setText(title)
                self.txt_content_editor.setPlainText(data['content'])
                paths_str = data.get('image_paths', '')
                if paths_str:
                    self.selected_images = paths_str.split(',')
                    names = [os.path.basename(f) for f in self.selected_images]
                    self.lbl_selected_images.setText(f"Đã chọn {len(names)} ảnh: " + ", ".join(names))
                else:
                    self.selected_images = []
                    self.lbl_selected_images.setText("Chưa có ảnh nào được chọn.")

    def clear_content_fields(self):
        self.txt_new_content_title.clear()
        self.txt_content_editor.clear()
        self.selected_images = []
        self.lbl_selected_images.setText("Chưa có ảnh nào được chọn.")
        self.cbo_existing_contents.setCurrentIndex(0)

    def handle_save_content(self):
        title = self.txt_new_content_title.text().strip()
        content = self.txt_content_editor.toPlainText().strip()
        image_paths_str = ",".join(self.selected_images) 

        if not title or not content:
            QMessageBox.warning(self, "Lỗi", "Vui lòng nhập đủ tiêu đề và nội dung!")
            return
        if self.db.check_title_exists(title):
            self.db.update_template(title, content, image_paths_str)
        else:
            self.db.save_template(title, content, image_paths_str)
            
        self.refresh_all_comboboxes()
        QMessageBox.information(self, "Thành công", "Đã lưu nội dung và ảnh vào cơ sở dữ liệu.")

    # --- KÍCH HOẠT WORKER ---
    def handle_start_process(self):
        title = self.txt_title.text().strip()
        template = self.cbo_content.currentText()
        excel = self.txt_excel_path.text().strip()

        if not title or not excel or not template:
            QMessageBox.warning(self, "Lỗi", "Nhập đủ thông tin Tab 1!")
            return

        self.log_display.clear()
        db_data = self.db.get_content_by_title(template)
        content = db_data['content']
        image_paths_str = db_data.get('image_paths', '')
        image_paths_list = image_paths_str.split(',') if image_paths_str else []
        
        links = ExcelProcessor.read_links(excel)
        
        self.btn_start.setEnabled(False)
        self.progress_bar.setMaximum(len(links))
        self.progress_bar.setValue(0)

        self.post_worker = AutomationWorker(links, title, content, image_paths_list)
        self.post_worker.log_signal.connect(lambda msg: self.append_log(msg, "post"))
        self.post_worker.progress_signal.connect(self.progress_bar.setValue)
        self.post_worker.finished_signal.connect(self.on_post_finished)
        self.post_worker.start()

    def on_post_finished(self):
        self.btn_start.setEnabled(True)
        QMessageBox.information(self, "Xong", "Đã chạy xong Auto Post!")

    def handle_start_scrape(self):
        excel = self.txt_scrape_excel_path.text().strip()
        if not excel:
            QMessageBox.warning(self, "Lỗi", "Vui lòng chọn file Excel chứa link bài viết!")
            return
            
        # Lấy từ khóa từ ô nhập liệu, tách thành mảng
        kw_text = self.txt_keywords.text().strip()
        keywords = [k.strip() for k in kw_text.split(',')] if kw_text else []
        
        self.scrape_log.clear()
        links = ExcelProcessor.read_links(excel)
        if not links:
            self.append_log("❌ Không đọc được link nào từ file Excel!", "scrape")
            return
            
        self.btn_start_scrape.setEnabled(False)
        self.scrape_progress.setMaximum(len(links))
        self.scrape_progress.setValue(0)
        
        self.scrape_worker = ScraperWorker(links, keywords)
        self.scrape_worker.log_signal.connect(lambda msg: self.append_log(msg, "scrape"))
        self.scrape_worker.progress_signal.connect(self.scrape_progress.setValue)
        self.scrape_worker.finished_signal.connect(self.on_scrape_finished)
        self.scrape_worker.start()

    def on_scrape_finished(self):
        self.btn_start_scrape.setEnabled(True)
        QMessageBox.information(self, "Hoàn tất", "Quá trình quét dữ liệu đã xong. File đã được lưu!")
        self.load_excel_files() # Tự động làm mới danh sách Tab 4

    # --- LOGIC TAB 4 ---
    def load_excel_files(self):
        self.list_files.clear()
        save_dir = os.path.join(os.getcwd(), "data", "excel_information")
        os.makedirs(save_dir, exist_ok=True)
        
        files = [f for f in os.listdir(save_dir) if f.endswith('.xlsx')]
        files.sort(key=lambda x: os.path.getmtime(os.path.join(save_dir, x)), reverse=True)
        
        if files:
            for file in files:
                self.list_files.addItem(f"📄 {file}")
        else:
            self.list_files.addItem("Trống! Chưa có dữ liệu nào được quét.")

    def open_excel_folder(self):
        save_dir = os.path.join(os.getcwd(), "data", "excel_information")
        os.makedirs(save_dir, exist_ok=True)
        os.startfile(save_dir) 

    def open_selected_excel(self, item):
        """Mở trực tiếp file Excel khi người dùng click đúp vào tên file"""
        text = item.text()
        if text.startswith("📄 "):
            file_name = text.replace("📄 ", "")
            save_dir = os.path.join(os.getcwd(), "data", "excel_information")
            file_path = os.path.join(save_dir, file_name)
            if os.path.exists(file_path):
                os.startfile(file_path)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RecruitmentTool()
    window.show()
    sys.exit(app.exec())