# test_runner.py

import threading
import time
import tkinter as tk
from test4 import FinancialAnalyzer
from main_processing_file import main

# تنظیم مسیر دیتابیس
DB_PATH = r'C:\Users\Administrator\Documents\codal_scrapper\src\db\financial_data.db'

# مقداردهی نماد برای تست
TEST_SYMBOL = "شپنا"  # ← اینجا یک نماد واقعی از دیتابیس خودت وارد کن

# اجرای برنامه GUI در Thread جدا
def run_gui():
    analyzer = FinancialAnalyzer(DB_PATH)
    analyzer.root.after(1000, lambda: analyzer.symbol_var.set(TEST_SYMBOL))
    analyzer.root.after(1500, analyzer.analyze)
    analyzer.run()

# اجرای تحلیل متنی و اکسل
def run_main_processing():
    print("\n===== تحلیل با main_processing_file.py =====\n")
    summary, charts = main(TEST_SYMBOL)
    print(summary)
    print("\nنمودارها:", charts)

if __name__ == "__main__":
    # اجرای GUI در Thread جدا تا بلوکه نشه
    gui_thread = threading.Thread(target=run_gui)
    gui_thread.start()

    # کمی صبر برای اجرای GUI
    time.sleep(5)

    # اجرای تحلیل متنی
    run_main_processing()
