# core/browser_factory.py
import os
import sys
from playwright.sync_api import sync_playwright

class BrowserFactory:
    def __init__(self, headless=False):
        self.pw = sync_playwright().start()
        self.headless = headless
        
        # [STEALTH 1] - Các Arguments lách luật từ sâu bên trong Chrome
        self.args = [
            "--disable-blink-features=AutomationControlled", # Quan trọng nhất: Tắt cờ Automation của Google
            "--start-maximized",                             # Mở to cửa sổ như người dùng thật
            "--disable-infobars",                            # Ẩn dòng chữ "Chrome is being controlled by..."
            "--no-sandbox",
            "--disable-dev-shm-usage"
        ]

    def create_persistent_context(self, user_id="default_user"):
        """Tạo môi trường riêng biệt, lưu trữ Cookies và Lịch sử duyệt web"""
        # THÊM DÒNG NÀY VÀO ĐẦU HÀM
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.join(base_path, "data", "browsers")
        # Tạo thư mục tự động nếu chưa có
        profile_dir = os.path.join(os.getcwd(), "data", "profiles", user_id)
        os.makedirs(profile_dir, exist_ok=True)

        context = self.pw.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            headless=self.headless,
            args=self.args,
            no_viewport=True, # Để trang web tự khớp với màn hình thật
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
        
        # Nếu đã có trang mở sẵn thì dùng, chưa có thì tạo mới
        page = context.pages[0] if context.pages else context.new_page()

        # ====================================================================
        # [STEALTH 2] - TIÊM JAVASCRIPT ĐỂ CHE GIẤU DẤU VẾT BOT TRƯỚC AI FACEBOOK
        # ====================================================================
        page.add_init_script("""
            // 1. Xóa cờ navigator.webdriver (Cái mà Facebook dùng để check Bot đầu tiên)
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            // 2. Giả lập thông số của Chrome thực (Các bot headless thường bị thiếu cái này)
            window.navigator.chrome = {
                runtime: {},
                app: {}
            };
            // 3. Giả lập có cài đặt Plugin (Bot thường không có Plugin)
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3],
            });
            // 4. Che giấu ngôn ngữ lập trình tự động
            Object.defineProperty(navigator, 'languages', {
                get: () => ['vi-VN', 'vi', 'en-US', 'en']
            });
        """)

        # Thử nạp thư viện cũ, nếu nó bị lỗi phiên bản thì bỏ qua vì JAVASCRIPT ở trên đã làm thay việc của nó rồi
        try:
            from playwright_stealth import stealth_sync
            stealth_sync(page)
        except Exception:
            pass # Không crash nữa, vì đã có Stealth Native bảo kê!

        return context, page

    def close(self):
        self.pw.stop()