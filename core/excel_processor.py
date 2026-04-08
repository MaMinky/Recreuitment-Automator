# core/excel_processor.py
import pandas as pd
import os

class ExcelProcessor:
    @staticmethod
    def read_links(file_path):
        """Đọc danh sách link từ file Excel hoặc CSV"""
        if not os.path.exists(file_path):
            return []
        
        try:
            # Kiểm tra đuôi file để dùng hàm đọc tương ứng
            if file_path.endswith('.csv'):
                df = pd.read_csv(file_path)
            else:
                # Dùng engine openpyxl cho file .xlsx
                df = pd.read_excel(file_path, engine='openpyxl')
            
            if 'Link' in df.columns:
                # Lấy danh sách link, loại bỏ các dòng trống (NaN)
                links = df['Link'].dropna().tolist()
                return links
            else:
                # Nếu không tìm thấy cột 'Link', lấy cột đầu tiên làm mặc định
                links = df.iloc[:, 0].dropna().tolist()
                return links
                
        except Exception as e:
            print(f"Lỗi khi đọc file: {e}")
            return []