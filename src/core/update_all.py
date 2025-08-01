
# import os
# import logging
# from datetime import datetime, timedelta
# from concurrent.futures import ThreadPoolExecutor, as_completed
# from process_logic import process_reports, get_company_info

# SYMBOLS_FILE = "../configs/missing_../configs/symbols.txt"
# SYMBOLS_BY_INDUSTRY_FILE = "../configs/missing_symbols_by_industry.txt"
# OUTPUT_BASE_DIR = r"C:\Users\Administrator\Documents\codal_reportsoutputs"
# LOG_FILE = os.path.join(OUTPUT_BASE_DIR, "weekly_update.log")
# MAX_WORKERS = 6  # تعداد تردهای همزمان

# logging.basicConfig(
#     filename=LOG_FILE,
#     level=logging.INFO,
#     format="%(asctime)s - %(levelname)s - %(message)s",
#     encoding='utf-8'
# )

# def append_to_symbols_txt(symbol):
#     with open(SYMBOLS_FILE, "a", encoding="utf-8") as f:
#         f.write(symbol + "\n")

# def append_to_symbols_by_industry(symbol, industry="نامشخص"):
#     lines = []
#     if os.path.exists(SYMBOLS_BY_INDUSTRY_FILE):
#         with open(SYMBOLS_BY_INDUSTRY_FILE, "r", encoding="utf-8") as f:
#             lines = f.readlines()

#     industry_header = f"# {industry.strip()}\n"
#     if industry_header not in lines:
#         lines.append(f"\n{industry_header}")
#         lines.append(f"{symbol}\n")
#     else:
#         index = lines.index(industry_header)
#         lines.insert(index + 1, f"{symbol}\n")

#     with open(SYMBOLS_BY_INDUSTRY_FILE, "w", encoding="utf-8") as f:
#         f.writelines(lines)

# def load_symbols():
#     if not os.path.exists(SYMBOLS_FILE):
#         logging.error(" فایل ../configs/symbols.txt پیدا نشد.")
#         return []
#     with open(SYMBOLS_FILE, encoding="utf-8") as f:
#         return [line.strip() for line in f if line.strip()]

# def process_symbol(symbol):
#     info = get_company_info(symbol)
#     industry = info.get("industry", "نامشخص")
#     industry = industry or "نامشخص"

#     if not os.path.exists(SYMBOLS_FILE) or symbol not in load_symbols():
#         append_to_symbols_txt(symbol)
#     if not os.path.exists(SYMBOLS_BY_INDUSTRY_FILE) or symbol not in open(SYMBOLS_BY_INDUSTRY_FILE, encoding="utf-8").read():
#         append_to_symbols_by_industry(symbol, industry)

#     base_path = os.path.join(OUTPUT_BASE_DIR, industry, f"reports_{symbol}")
#     final_excel = os.path.join(base_path, f"{symbol}../output/_financial_summary.xlsx")
#     if os.path.exists(final_excel):
#         last_modified = datetime.fromtimestamp(os.path.getmtime(final_excel))
#         if datetime.now() - last_modified < timedelta(days=7):
#             logging.info(f"⏭ اکسل برای نماد {symbol} جدید است (کمتر از یک هفته). رد شد.")
#             return
#         else:
#             logging.info(f"🔁 اکسل قدیمی است. آپدیت مجدد برای نماد: {symbol}")

#     logging.info(f"🔄 شروع پردازش نماد: {symbol}")
#     success, path = process_reports(symbol, ["ماهانه", "فصلی", "سالانه"], OUTPUT_BASE_DIR)
#     if success:
#         logging.info(f" اکسل ساخته شد: {path}")
#     else:
#         logging.error(f" پردازش ناموفق برای نماد: {symbol}")

# def main():
#     logging.info("🚀 شروع آپدیت دسته‌ای چندنخی (Multi-threaded)")
#     symbols = load_symbols()
#     if not symbols:
#         logging.warning(" هیچ نمادی برای پردازش پیدا نشد.")
#         return

#     with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
#         futures = [executor.submit(process_symbol, symbol) for symbol in symbols]
#         for future in as_completed(futures):
#             try:
#                 future.result()
#             except Exception as e:
#                 logging.error(f" خطا در اجرای ترد: {e}")

#     logging.info(" پایان آپدیت دسته‌ای")

# if __name__ == "__main__":
#     main()

# تغییر کامل و جامع برای ادغام ایمن
import os
import logging
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from process_logic import process_reports, get_company_info
import data_based
import importlib
import time
import random

SYMBOLS_FILE = "../configs/missing_../configs/symbols.txt"
SYMBOLS_BY_INDUSTRY_FILE = "../configs/missing_symbols_by_industry.txt"
OUTPUT_BASE_DIR = r"C:\Users\Administrator\Documents\codal_reportsoutputs"
LOG_FILE = os.path.join(OUTPUT_BASE_DIR, "weekly_update.log")
MAX_WORKERS = 3

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding='utf-8'
)

def append_to_symbols_txt(symbol):
    with open(SYMBOLS_FILE, "a", encoding="utf-8") as f:
        f.write(symbol + "\n")

def append_to_symbols_by_industry(symbol, industry="نامشخص"):
    lines = []
    if os.path.exists(SYMBOLS_BY_INDUSTRY_FILE):
        with open(SYMBOLS_BY_INDUSTRY_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()

    industry_header = f"# {industry.strip()}\n"
    if industry_header not in lines:
        lines.append(f"\n{industry_header}")
        lines.append(f"{symbol}\n")
    else:
        index = lines.index(industry_header)
        lines.insert(index + 1, f"{symbol}\n")

    with open(SYMBOLS_BY_INDUSTRY_FILE, "w", encoding="utf-8") as f:
        f.writelines(lines)

def load_symbols():
    if not os.path.exists(SYMBOLS_FILE):
        logging.error(" فایل ../configs/symbols.txt پیدا نشد.")
        return []
    with open(SYMBOLS_FILE, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def folder_size(path):
    """محاسبه اندازه کل فولدر به بایت"""
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if os.path.isfile(fp):
                total_size += os.path.getsize(fp)
    return total_size

def process_symbol(symbol):
    info = get_company_info(symbol)
    industry = info.get("industry", "نامشخص") or "نامشخص"

    if not os.path.exists(SYMBOLS_FILE) or symbol not in load_symbols():
        append_to_symbols_txt(symbol)
    if not os.path.exists(SYMBOLS_BY_INDUSTRY_FILE) or symbol not in open(SYMBOLS_BY_INDUSTRY_FILE, encoding="utf-8").read():
        append_to_symbols_by_industry(symbol, industry)

    base_path = os.path.join(OUTPUT_BASE_DIR, industry, f"reports_{symbol}")

    # 💥 بررسی حجم فولدر:
    if os.path.exists(base_path):
        size = folder_size(base_path)
        if size > 1 * 1024 * 1024:
            logging.info(f"⏭ نماد {symbol} قبلاً پردازش شده (حجم فولدر >1MB). رد شد.")
            return

    logging.info(f"🔄 شروع پردازش نماد: {symbol}")

    try:
        success, path = process_reports(symbol, ["ماهانه", "فصلی", "سالانه"], OUTPUT_BASE_DIR)
        if success:
            logging.info(f" اکسل ساخته شد: {path}")
            try:
                importlib.reload(data_based)
                if hasattr(data_based, 'main'):
                    data_based.main()
                    logging.info(f" دیتابیس برای نماد {symbol} به‌روزرسانی شد")
                else:
                    logging.error(" data_based فاقد تابع main است")
            except Exception as e:
                logging.error(f" خطا در اجرای data_based برای نماد {symbol}: {e}")
        else:
            logging.error(f" پردازش ناموفق برای نماد: {symbol}")
    except Exception as e:
        logging.error(f" خطا در پردازش کلی {symbol}: {e}")

    # مکث تصادفی برای کاهش فشار روی سرور
    time.sleep(random.randint(1, 3))

def main():
    logging.info("🚀 شروع آپدیت دسته‌ای چندنخی (Multi-threaded)")
    symbols = load_symbols()
    if not symbols:
        logging.warning(" هیچ نمادی برای پردازش پیدا نشد.")
        return

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(process_symbol, symbol) for symbol in symbols]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as e:
                logging.error(f" خطا در اجرای ترد: {e}")

    logging.info(" پایان آپدیت دسته‌ای")

if __name__ == "__main__":
    main()
