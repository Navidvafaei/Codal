# codal_processor.py (ذخیره فایل اکسل نهایی در پوشه صنعت نیز)
import os
import logging
import shutil
import json
from datetime import datetime
from reports.monthly_report import scrape_monthly_reports
from reports.quarterly_report import scrape_quarterly_reports
from reports.yearly_report import scrape_yearly_reports
from merge_excel import merge_and_format_excel

# مسیر فایل‌ها
PREDEFINED_SYMBOL_LIST = "../configs/missing_../configs/symbols.txt"
COMPANIES_FILE = "../configs/missing_symbols.json"
# BACKUP_SUFFIX = "__OLD"

# بارگذاری یا ایجاد دیکشنری نمادها
if os.path.exists(COMPANIES_FILE):
    with open(COMPANIES_FILE, encoding="utf-8") as f:
        companies = json.load(f)
else:
    companies = {}

# افزودن هوشمند نماد جدید به لیست و ذخیره‌سازی خودکار
def get_company_info(symbol):
    if symbol not in companies:
        companies[symbol] = {
            "name": "نام مشخص نشده",
            "industry": "نامشخص",
            "sub_industry": ""
        }
        with open(COMPANIES_FILE, "w", encoding="utf-8") as f:
            json.dump(companies, f, ensure_ascii=False, indent=2)
    return companies[symbol]

# دریافت تمام نمادهای یک صنعت خاص یا زیرصنعت خاص
def get_symbols_by_industry(industry=None, sub_industry=None):
    results = []
    for symbol, data in companies.items():
        if industry and data.get("industry") != industry:
            continue
        if sub_industry and data.get("sub_industry") != sub_industry:
            continue
        results.append(symbol)
    return results

def is_in_predefined_list(symbol):
    if not os.path.exists(PREDEFINED_SYMBOL_LIST):
        return False
    with open(PREDEFINED_SYMBOL_LIST, encoding='utf-8') as f:
        symbols = [line.strip() for line in f if line.strip()]
    return symbol in symbols

# def backup_existing_data(report_dir):
#     if os.path.exists(report_dir):
#         backup_dir = report_dir + BACKUP_SUFFIX
#         if os.path.exists(backup_dir):
#             shutil.rmtree(backup_dir)
#         shutil.copytree(report_dir, backup_dir)
#         logging.info(f"📦 کپی از داده‌های قبلی ساخته شد: {backup_dir}")

# def remove_backup(report_dir):
#     backup_dir = report_dir + BACKUP_SUFFIX
#     if os.path.exists(backup_dir):
#         shutil.rmtree(backup_dir)
#         logging.info(f"🗑 بکاپ حذف شد: {backup_dir}")

def process_reports(symbol, selected_report_types, base_output_dir):
    get_company_info(symbol)
    in_bulk_list = is_in_predefined_list(symbol)
    if not in_bulk_list:
        logging.info(f" نماد {symbol} در لیست دسته‌ای نیست، پردازش به‌صورت اختصاصی آغاز می‌شود (حدود 10 دقیقه).")

    logging.info(f"📦 شروع پردازش نماد: {symbol} -- گزارش‌ها: {selected_report_types}")

    industry = companies[symbol].get("industry", "سایر") or "سایر"
    industry_dir = os.path.join(base_output_dir, industry)
    base_symbol_dir = os.path.join(industry_dir, f"reports_{symbol}")
    monthly_dir = os.path.join(base_symbol_dir, "monthly")
    quarterly_dir = os.path.join(base_symbol_dir, "quarterly")
    yearly_dir = os.path.join(base_symbol_dir, "yearly")

    quarterly_selected_columns = ['درآمد', 'بهای تمام شده', 'سود خالص', 'سود هر سهم']
    yearly_selected_columns = ['درآمد', 'بهای تمام شده', 'سود خالص', 'سود هر سهم',
                               'حاشیه سود خالص (%)', 'هزینه تولید به فروش (%)',
                               'رشد درآمد (%)', 'نرخ دلار']

    success = True

    try:
        # if in_bulk_list:
        #     backup_existing_data(base_symbol_dir)

        if "ماهانه" in selected_report_types:
            os.makedirs(monthly_dir, exist_ok=True)
            success &= scrape_monthly_reports(symbol, monthly_dir, force_download=True)

        if "فصلی" in selected_report_types:
            os.makedirs(quarterly_dir, exist_ok=True)
            success &= scrape_quarterly_reports(symbol, quarterly_dir, quarterly_selected_columns, force_download=True)

        if "سالانه" in selected_report_types:
            os.makedirs(yearly_dir, exist_ok=True)
            success &= scrape_yearly_reports(symbol, yearly_dir, yearly_selected_columns, force_download=True)

        if success:
            excel_path = merge_and_format_excel(base_symbol_dir, symbol, yearly_selected_columns)
            if excel_path and os.path.exists(excel_path):
                # کپی اکسل به مسیر صنعتی اصلی
                industry_excel_path = os.path.join(industry_dir, f"{symbol}../output/_financial_summary.xlsx")
                shutil.copy2(excel_path, industry_excel_path)
                logging.info(f"📤 اکسل {symbol} در پوشه صنعت نیز ذخیره شد: {industry_excel_path}")

                # if in_bulk_list:
                #     remove_backup(base_symbol_dir)
                # return True, excel_path
            else:
                return False, None
        else:
            return False, None

    except Exception as e:
        logging.error(f" خطا در پردازش نماد {symbol}: {e}")
        return False, None
