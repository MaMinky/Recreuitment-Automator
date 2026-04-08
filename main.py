# main.py
import sys
from PyQt6.QtWidgets import QApplication
from ui.gui_main import RecruitmentTool
from core.excel_processor import ExcelProcessor

def main():
    app = QApplication(sys.argv)
    
    # Khởi tạo giao diện
    window = RecruitmentTool()
    window.show()
    
    # Thoát ứng dụng khi đóng cửa sổ
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

# Tìm đến hàm handle_start_process trong class RecruitmentTool và cập nhật:
def handle_start_process(self):
    title = self.txt_title.text().strip()
    excel_path = self.txt_excel_path.text().strip()
    content_title = self.cbo_content.currentText()

    # Kiểm tra đầu vào cơ bản
    if not excel_path:
        self.append_log("[LỖI] Bạn chưa chọn file Excel!")
        return
    
    if not title:
        self.append_log("[LỖI] Vui lòng nhập tiêu đề bài đăng!")
        return

    self.append_log(f"--- BẮT ĐẦU QUY TRÌNH ---")
    self.append_log(f"Tiêu đề: {title}")
    self.append_log(f"Nội dung mẫu: {content_title}")
    self.append_log(f"Đang đọc file: {os.path.basename(excel_path)}...")

    # Gọi ExcelProcessor để lấy danh sách link
    links = ExcelProcessor.read_links(excel_path)

    if not links:
        self.append_log("[LỖI] Không tìm thấy link nào trong file hoặc file sai định dạng!")
        return

    self.append_log(f"✅ Đã tìm thấy {len(links)} đường link trong file.")

    # In danh sách link ra Log để test
    for i, link in enumerate(links, 1):
        self.append_log(f"Link {i}: {link}")

    self.append_log("--- KẾT THÚC TEST ĐỌC FILE ---")
    self.progress_bar.setValue(100) # Giả lập chạy xong 100%