# strategies/facebook_group.py
import time
import random
import os

class FacebookStrategy:
    
    def check_login_status(self, page):
        """Kiểm tra xem đã ở trong trạng thái đăng nhập chưa"""
        try:
            indicator = page.locator('input[aria-label*="Tìm kiếm"], [aria-label*="Trang cá nhân"], a[aria-label="Facebook"]').first
            return indicator.is_visible(timeout=5000)
        except:
            return False

    def wait_for_user_login(self, page, timeout_ms=120000):
        print("🔍 Đang đợi bạn đăng nhập... Hãy thao tác trên trình duyệt.")
        try:
            page.wait_for_selector('input[aria-label*="Tìm kiếm"], [aria-label*="Trang cá nhân"]', timeout=timeout_ms)
            print("✅ Đã nhận diện đăng nhập thành công!")
            return True
        except:
            return False

    # --- TÍNH NĂNG 1: ĐĂNG BÀI (HỖ TRỢ ẢNH) ---
    def execute_post(self, page, group_url, title, content, image_paths=None):
        try:
            page.goto(group_url, wait_until="domcontentloaded", timeout=60000)
            
            if not self.check_login_status(page):
                if not self.wait_for_user_login(page):
                    return False, "Không đăng nhập kịp thời."
                page.goto(group_url, wait_until="domcontentloaded")

            time.sleep(3) 
            
            post_trigger = page.locator('div[role="main"] div[role="button"]').filter(has_text="Bạn viết gì đi").first
            if not post_trigger.is_visible():
                post_trigger = page.get_by_role("button", name="Bạn viết gì đi...").first

            if post_trigger.is_visible():
                post_trigger.click(force=True)
                
                try:
                    textbox = page.locator('div[role="dialog"] div[role="textbox"]').first
                    textbox.wait_for(state="visible", timeout=10000)
                    
                    full_text = f"{title}\n\n{content}"
                    textbox.click(force=True)
                    time.sleep(1)
                    textbox.fill(full_text)
                    time.sleep(2)

                    if image_paths and len(image_paths) > 0:
                        # Lọc ra những đường dẫn ảnh thực sự tồn tại trên máy tính
                        valid_paths = [p for p in image_paths if os.path.exists(p)]
                        
                        if valid_paths:
                            print(f"📸 Chuẩn bị upload {len(valid_paths)} ảnh...")
                            try:
                                # Playwright chờ hộp thoại chọn file của Windows bật lên
                                with page.expect_file_chooser() as fc_info:
                                    # Click vào nút "Ảnh/Video" màu xanh lá
                                    page.locator('div[role="dialog"] div[aria-label*="Ảnh/video"]').first.click(force=True)
                                
                                # Gửi toàn bộ mảng [path1, path2...] vào hộp thoại chọn file
                                file_chooser = fc_info.value
                                file_chooser.set_files(valid_paths)
                                
                                # Đợi ảnh load lên server (1 ảnh mất khoảng 1.5s -> 4 ảnh mất 6s)
                                time.sleep(max(3, len(valid_paths) * 1.5)) 
                            except Exception as img_e:
                                print(f"⚠️ Không thể tải ảnh lên: {str(img_e)}")
                    # ===============================================

                    post_button = page.locator('div[role="dialog"] div[aria-label="Đăng"]').first
                    if post_button.is_visible():
                        post_button.click(force=True)
                        time.sleep(7) 
                        return True, "ĐÃ POST THÀNH CÔNG"
                    else:
                        return False, "Không thấy nút Đăng."
                    
                except Exception as e:
                    return False, f"Lỗi khi soạn bài: {str(e)}"
            else:
                return False, "Không thấy mục tạo bài viết. Có thể bạn chưa tham gia Group."

        except Exception as e:
            if "Target closed" in str(e):
                return False, "Mất kết nối với trình duyệt (EPIPE)."
            return False, f"Lỗi hệ thống: {str(e)}"

# --- TÍNH NĂNG 2: QUÉT BÌNH LUẬN (Tối ưu Tốc độ, HTML & Lọc Từ Khóa) ---
    def scrape_comments(self, page, post_url, keywords=None): # <-- Đã thêm keywords=None vào đây
        """Truy cập link bài viết, trích xuất Tên, Link FB và Nội dung bình luận"""
        comments_data = []
        try:
            print(f"🔄 Đang quét bài viết: {post_url}")
            page.goto(post_url, wait_until="domcontentloaded", timeout=60000)
            
            if not self.check_login_status(page):
                if not self.wait_for_user_login(page):
                    return [{"Tên Facebook": "Lỗi", "Link FB": "N/A", "Nội Dung": "Chưa đăng nhập", "Từ Khóa Khớp": "", "Link Bài Viết": post_url}]
                page.goto(post_url, wait_until="domcontentloaded", timeout=60000)

            # Đợi giao diện render nhanh
            page.wait_for_timeout(2000)
            
            # 1. Cuộn trang bằng phím PageDown
            for _ in range(4):
                page.keyboard.press("PageDown")
                page.wait_for_timeout(800)

            # 2. Tự động bấm nút "Xem thêm bình luận"
            try:
                more_btn = page.locator('div[role="button"]').filter(has_text="bình luận")
                if more_btn.count() > 0 and more_btn.first.is_visible():
                    more_btn.first.click()
                    page.wait_for_timeout(1500)
            except:
                pass

            # 3. Quét các khối bài viết
            articles = page.locator('div[role="article"]').all()
            
            for article in articles:
                try:
                    if not article.is_visible():
                        continue

                    # --- BƯỚC A: LẤY TÊN VÀ LINK FACEBOOK ---
                    author = "Không rõ"
                    profile_link = "Không tìm thấy link"
                    
                    link_tag = article.locator('a[role="link"]').first
                    if link_tag.is_visible():
                        author = link_tag.inner_text().strip()
                        raw_href = link_tag.get_attribute('href')
                        if raw_href:
                            clean_link = raw_href.split('?')[0].split('&')[0] 
                            if clean_link.startswith('/'):
                                clean_link = f"https://www.facebook.com{clean_link}"
                            profile_link = clean_link

                    # --- BƯỚC B: LẤY NỘI DUNG BÌNH LUẬN ---
                    comment = ""
                    text_box = article.locator('div[dir="auto"][style*="text-align: start"]').first
                    if text_box.is_visible():
                        comment = text_box.inner_text().strip()
                    
                    if not comment:
                        all_auto_divs = article.locator('div[dir="auto"]').all()
                        if len(all_auto_divs) >= 2:
                            comment = all_auto_divs[1].inner_text().strip()
                            
                    if not comment:
                        full_text = article.inner_text()
                        lines = [line.strip() for line in full_text.split('\n') if line.strip()]
                        if "Thích" in full_text:
                            try:
                                like_idx = lines.index("Thích")
                                comment = " ".join(lines[1:like_idx])
                            except:
                                comment = " ".join(lines[1:-2]) if len(lines) > 2 else ""

                    if not comment or comment == author:
                        continue

                    # --- BƯỚC C: LOGIC LỌC TỪ KHÓA ---
                    matched_kws = []
                    if keywords:
                        # Đưa comment về chữ thường để so sánh không phân biệt hoa thường
                        comment_lower = comment.lower()
                        for kw in keywords:
                            if kw.lower() in comment_lower:
                                matched_kws.append(kw)

                    comments_data.append({
                        "Tên Facebook": author,
                        "Link FB": profile_link,
                        "Nội Dung": comment,
                        "Từ Khóa Khớp": ", ".join(matched_kws) if matched_kws else "",
                        "Link Bài Viết": post_url
                    })
                    
                except Exception as row_error:
                    continue
                    
            return comments_data
            
        except Exception as e:
            print(f"⚠️ Lỗi quét link {post_url}: {str(e)}")
            return []