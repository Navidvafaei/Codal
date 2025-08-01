import sys
sys.stdout.reconfigure(encoding="utf-8")
# -*- coding: utf-8 -*-
# financial_data_processor_v2.py

import os
import sqlite3
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
import logging
import re
import json
from typing import Optional, Dict, List
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import queue  # برای ارتباط بین تردها

# === بخش استخراج داده (با فرض وجود فایل‌های yearly_report.py و quarterly_report.py) ===
# TODO: اطمینان حاصل کنید که این توابع به درستی پیاده‌سازی شده‌اند
#       و دیکشنری‌هایی با کلیدهای مورد انتظار برمی‌گردانند.
try:
    # فرض بر این است که این ماژول‌ها در کنار اسکریپت هستند
    from reports.yearly_report import extract_from_html
except ImportError:
    logging.warning("ماژول yearly_report.py یافت نشد. از تابع جایگزین استفاده می‌شود.")
    def extract_from_html(filepath: str) -> Optional[Dict]:
        logging.info(f"Processing yearly report (Placeholder): {filepath}")
        # Placeholder: Implement actual extraction logic from reports.yearly_report.py
        year_match = re.search(r'(\d{4})', os.path.basename(filepath))
        year = int(year_match.group(1)) if year_match else 2023 # Example year extraction
        # IMPORTANT: Ensure 'سال' key is present in the returned dict
        return {
            'سال': year, # <--- کلید ضروری
            'درآمد': 10000, 'بهای تمام شده': 6000, 'سود خالص': 2000, 'سود هر سهم': 100,
            'سود ناخالص': 4000, 'سود عملیاتی': 3000, 'سود قبل از مالیات': 2500, 'مالیات': 500,
            'نرخ دلار': 50000, 'حاشیه سود خالص (%)': 20.0, 'هزینه تولید به فروش (%)': 60.0
        }

try:
    # فرض بر این است که این ماژول‌ها در کنار اسکریپت هستند
    from reports.quarterly_report import extract_financial_data
except ImportError:
    logging.warning("ماژول quarterly_report.py یافت نشد. از تابع جایگزین استفاده می‌شود.")
    def extract_financial_data(filepath: str) -> Optional[Dict]:
        logging.info(f"Processing quarterly report (Placeholder): {filepath}")
        # Placeholder: Implement actual extraction logic from reports.quarterly_report.py
        match = re.search(r'(\d{4}).*?([Qq])(\d)', os.path.basename(filepath)) # Improved regex for quarter
        year = int(match.group(1)) if match else 2023
        q_num = match.group(3) if match else "1"
        q = f"Q{q_num}"
        # IMPORTANT: Ensure 'سال' and 'فصل' keys are present
        return {
            'سال': year,  # <--- کلید ضروری
            'فصل': q,     # <--- کلید ضروری
            'درآمد': 2500, 'بهای تمام شده': 1500, 'سود خالص': 500, 'سود هر سهم': 25,
            'سود ناخالص': 1000, 'سود عملیاتی': 750, 'سود قبل از مالیات': 625, 'مالیات': 125,
            'نرخ دلار': 50000, 'حاشیه سود خالص (%)': 20.0, 'هزینه تولید به فروش (%)': 60.0
        }

# === بخش اصلی پردازش و پایگاه داده ===

# تنظیمات لاگ‌گیری (فقط در فایل)
log_filename = 'financial_data_processor_v2.log' # نام فایل لاگ نسخه ۲
logging.basicConfig(
    level=logging.INFO, # سطح لاگ را به INFO تغییر دهید (یا DEBUG برای جزئیات بیشتر)
    format='%(asctime)s - %(levelname)s - %(threadName)s - %(message)s',
    handlers=[logging.FileHandler(log_filename, encoding='utf-8')]
)
logging.info("--- شروع اجرای اسکریپت financial_data_processor_v2 ---")

# --- تعریف مسیر پایگاه داده ---
# گزینه ۱: ذخیره در پوشه Documents کاربر (توصیه شده برای کاهش مشکلات دسترسی)
try:
    docs_path = os.path.join(os.path.expanduser('~'), 'Documents')
    if not os.path.exists(docs_path):
        # اگر پوشه Documents وجود نداشت (بسیار نادر)، در کنار اسکریپت ذخیره کن
        docs_path = '.'
    DB_PATH = os.path.join(docs_path, '../db/financial_data_v2.db') # نام پایگاه داده نسخه ۲
    logging.info(f"مسیر پایگاه داده تنظیم شد روی: {DB_PATH}")
except Exception as e:
    logging.warning(f"خطا در تعیین پوشه Documents، پایگاه داده در کنار اسکریپت ذخیره می‌شود: {e}")
    DB_PATH = '../db/financial_data_v2.db'
    logging.info(f"مسیر پایگاه داده تنظیم شد روی: {DB_PATH}")

# # گزینه ۲: ذخیره در کنار فایل اسکریپت (اگر گزینه ۱ مشکل داشت)
# DB_PATH = '../db/financial_data_v2.db'
# logging.info(f"مسیر پایگاه داده تنظیم شد روی: {DB_PATH}")


# ثابت‌ها
MAX_WORKERS = 6
PERSIAN_MONTHS = {
    'فروردین': 1, 'اردیبهشت': 2, 'خرداد': 3, 'تیر': 4,
    'مرداد': 5, 'شهریور': 6, 'مهر': 7, 'آبان': 8,
    'آذر': 9, 'دی': 10, 'بهمن': 11, 'اسفند': 12
}
ENCODINGS = ['utf-8', 'utf-8-sig', 'windows-1256', 'latin1']

def init_db():
    """ایجاد پایگاه داده و جداول مورد نیاز با مدیریت خطای بهتر"""
    conn = None # Initialize conn to None
    try:
        logging.info(f"تلاش برای اتصال و مقداردهی اولیه پایگاه داده در: {DB_PATH}")
        # اطمینان از وجود دایرکتوری
        db_dir = os.path.dirname(DB_PATH)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir)
            logging.info(f"پوشه پایگاه داده ایجاد شد: {db_dir}")

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # حذف جدول قبلی (اگر وجود داشته باشد) برای اطمینان از ساختار صحیح
        # این کار در هنگام توسعه یا تغییر ساختار مفید است.
        # اگر داده‌های قبلی مهم هستند، این خط را کامنت کنید یا با احتیاط استفاده کنید.
        c.execute("DROP TABLE IF EXISTS reports")
        logging.info("جدول 'reports' (اگر وجود داشت) حذف شد.")

        # ایجاد جدول جدید با ساختار دقیق
        c.execute('''CREATE TABLE reports (
                        symbol TEXT NOT NULL,
                        industry TEXT,
                        year INTEGER NOT NULL,
                        quarter TEXT, -- e.g., 'Q1', 'Q2', NULL for yearly/monthly
                        month INTEGER, -- e.g., 1-12, NULL for yearly/quarterly
                        report_type TEXT NOT NULL CHECK(report_type IN ('yearly', 'quarterly', 'monthly')),
                        revenue REAL,
                        cost REAL,
                        net_profit REAL,
                        eps REAL,
                        gross_profit REAL,
                        operating_profit REAL,
                        pre_tax_profit REAL,
                        tax REAL,
                        dollar_rate REAL,
                        net_margin REAL,
                        cost_to_revenue REAL,
                        sales_amount REAL,
                        -- Composite Primary Key: uniquely identifies a report instance
                        PRIMARY KEY (symbol, year, report_type, COALESCE(quarter, 'N/A'), COALESCE(month, 0))
                     )''')
        logging.info("جدول 'reports' با موفقیت ایجاد شد.")

        # ایجاد ایندکس‌ها
        c.execute('''CREATE INDEX IF NOT EXISTS idx_report_symbol ON reports (symbol)''')
        c.execute('''CREATE INDEX IF NOT EXISTS idx_report_period ON reports (year, quarter, month)''')
        c.execute('''CREATE INDEX IF NOT EXISTS idx_report_industry ON reports (industry)''')
        logging.info("ایندکس‌ها ایجاد یا تأیید شدند.")

        conn.commit()
        logging.info("تغییرات پایگاه داده commit شد.")
        logging.info("پایگاه داده با موفقیت مقداردهی اولیه شد.")
        return True # Indicate success

    except sqlite3.Error as e:
        # لاگ کردن خطای خاص SQLite
        logging.error(f"خطای SQLite در مقداردهی اولیه پایگاه داده: {e}", exc_info=True)
        # جزئیات بیشتر خطا (ممکن است مفید باشد)
        logging.error(f"Arguments: {e.args}")
        # logging.error(f"Error code: {e.sqlite_errorcode}") # Requires Python 3.11+
        # logging.error(f"Error name: {e.sqlite_errorname}") # Requires Python 3.11+
        return False # Indicate failure
    except OSError as e:
        # خطاهای مربوط به فایل سیستم (مثل عدم دسترسی)
        logging.error(f"خطای سیستم فایل در مقداردهی اولیه پایگاه داده ({DB_PATH}): {e}", exc_info=True)
        return False # Indicate failure
    except Exception as e:
        # سایر خطاهای پیش‌بینی نشده
        logging.error(f"خطای نامشخص در مقداردهی اولیه پایگاه داده: {e}", exc_info=True)
        return False # Indicate failure
    finally:
        if conn:
            conn.close()
            logging.info("اتصال به پایگاه داده بسته شد.")

def read_html_file(filepath: str) -> Optional[str]:
    """خواندن فایل HTML با پشتیبانی از چندین انکدینگ"""
    for enc in ENCODINGS:
        try:
            with open(filepath, 'r', encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
        except OSError as e:
            logging.error(f"خطای سیستم فایل در خواندن {filepath}: {e}")
            return None
    logging.warning(f"فایل با هیچکدام از انکدینگ‌های {ENCODINGS} خوانده نشد: {filepath}")
    return None

def extract_sales_data(filepath: str) -> Optional[Dict]:
    """استخراج داده‌های فروش ماهانه با بررسی‌های بیشتر"""
    logging.debug(f"Processing monthly file: {os.path.basename(filepath)}")

    html = read_html_file(filepath)
    if not html:
        return None

    result = {'sales_amount': None, 'year': None, 'month': None} # Initialize keys

    # 1. Extract from datasource
    datasource_found = False
    if 'var datasource' in html:
        match = re.search(r'var\s+datasource\s*=\s*(\{.*?\});', html, re.DOTALL | re.IGNORECASE)
        if match:
            json_str = match.group(1).strip().lstrip('\ufeff')
            try:
                json_str = re.sub(r',\s*([\}\]])', r'\1', json_str)
                json_str = re.sub(r'//.*?\n', '\n', json_str)
                json_str = re.sub(r'/\*.*?\*/', '', json_str, flags=re.DOTALL)
                datasource = json.loads(json_str)
                datasource_found = True # Mark datasource as found and parsed

                # Extract Year/Month
                date_str = datasource.get('periodEndToDate', '')
                if date_str and isinstance(date_str, str) and '/' in date_str:
                    parts = date_str.split('/')
                    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                        result['year'] = int(parts[0])
                        result['month'] = int(parts[1])

                # Extract Sales Amount
                sheets = datasource.get('sheets', [])
                if sheets and isinstance(sheets, list) and len(sheets) > 0:
                    tables = sheets[0].get('tables', [])
                    if tables and isinstance(tables, list) and len(tables) > 0:
                        cells = tables[0].get('cells', [])
                        if cells and isinstance(cells, list):
                            total_row_info = next((c for c in cells if str(c.get('value', '')).strip() == 'جمع' and c.get('columnCode') == 1), None)
                            if total_row_info:
                                row_code = total_row_info.get('rowCode')
                                sales_values = []
                                for c in cells:
                                    # Check row and ensure value exists and is potentially numeric
                                    if c.get('rowCode') == row_code and c.get('columnCode', 0) > 1 and 'value' in c:
                                        value = c['value']
                                        if value is not None:
                                            try:
                                                # Handle potential non-string values before replace
                                                numeric_value = int(str(value).replace(',', '').strip())
                                                sales_values.append(numeric_value)
                                            except (ValueError, TypeError):
                                                logging.debug(f"Non-numeric value skipped in datasource row {row_code}: {value} in {filepath}")
                                                continue
                                if sales_values:
                                    result['sales_amount'] = max(sales_values)

            except json.JSONDecodeError as e:
                logging.warning(f"JSON decode error for datasource in {filepath}: {e}")
            except (KeyError, IndexError, ValueError, TypeError) as e:
                 logging.warning(f"Error parsing datasource structure in {filepath}: {e}")

    # 2. Extract from HTML Table (if needed or datasource incomplete)
    if result['year'] is None or result['month'] is None or result['sales_amount'] is None:
        logging.debug(f"Trying HTML table extraction for {filepath} (needed: year={result['year'] is None}, month={result['month'] is None}, sales={result['sales_amount'] is None})")
        soup = BeautifulSoup(html, 'html.parser')

        # Extract Year/Month from HTML/Filename (if not found in datasource)
        if result['year'] is None or result['month'] is None:
            date_match = re.search(r'منتهی\s+به\s+(\d{4})/(\d{1,2})/(\d{1,2})', html) # Look for specific date patterns
            if date_match:
                result['year'] = int(date_match.group(1))
                result['month'] = int(date_match.group(2))
            else: # Fallback to filename
                fname = os.path.basename(filepath)
                year_match_fn = re.search(r'(\d{4})', fname)
                if result['year'] is None and year_match_fn:
                    result['year'] = int(year_match_fn.group(1))

                if result['month'] is None:
                    month_name_found = None
                    for p_month, m_num in PERSIAN_MONTHS.items():
                         if p_month in fname:
                             month_name_found = m_num
                             break
                    if month_name_found:
                         result['month'] = month_name_found

        # Extract Sales Amount from HTML Table (if not found in datasource)
        if result['sales_amount'] is None:
            tables = soup.find_all('table')
            target_table = None
            for t in tables:
                if (t.get('id') == '3194' or
                    'rayanDynamicStatement' in t.get('class', []) or
                    t.find(lambda tag: tag.name in ['td', 'th'] and 'جمع' in tag.get_text(strip=True))):
                     target_table = t
                     break

            if target_table:
                total_row = None
                for row in reversed(target_table.find_all('tr')):
                     cells = row.find_all(['td', 'th'])
                     if cells and 'جمع' in cells[0].get_text(strip=True):
                         total_row = row
                         break

                if total_row:
                    sales_value_found = None
                    for cell in reversed(total_row.find_all(['td', 'th'])):
                        text = cell.get_text(strip=True).replace(',', '')
                        # Regex to find integer possibly in parentheses (negative) or plain
                        num_match = re.search(r'\(?(\d+)\)?', text)
                        if num_match:
                            try:
                                value = int(num_match.group(1))
                                if sales_value_found is None or value > sales_value_found: # Take largest value? Or first from right? Largest seems safer for totals.
                                    sales_value_found = value
                            except ValueError:
                                continue
                    if sales_value_found is not None:
                        result['sales_amount'] = sales_value_found

    # Final Check: Ensure all required parts are found
    if result['year'] is not None and result['month'] is not None and result['sales_amount'] is not None:
        logging.info(f"Extracted monthly data ({'datasource' if datasource_found else 'HTML'}): Year={result['year']}, Month={result['month']}, Sales={result['sales_amount']} for {filepath}")
        return result
    else:
        logging.warning(f"اطلاعات کامل ماهانه استخراج نشد از: {filepath}. Year={result['year']}, Month={result['month']}, Sales={result['sales_amount']}")
        return None


def insert_report(conn: sqlite3.Connection, symbol: str, industry: str, year: int,
                 report_type: str, quarter: Optional[str], month: Optional[int],
                 data: Dict) -> bool:
    """درج یا جایگزینی گزارش در پایگاه داده با استفاده از INSERT OR REPLACE."""
    c = conn.cursor()
    query = '''INSERT OR REPLACE INTO reports
                 (symbol, industry, year, quarter, month, report_type,
                  revenue, cost, net_profit, eps, gross_profit,
                  operating_profit, pre_tax_profit, tax, dollar_rate,
                  net_margin, cost_to_revenue, sales_amount)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'''

    # Prepare values, ensuring numeric fields default to 0 or None if missing
    values = (
        symbol, industry, year, quarter, month, report_type,
        data.get('revenue') or data.get('درآمد') or 0, # Allow both key names
        data.get('cost') or data.get('بهای تمام شده') or 0,
        data.get('net_profit') or data.get('سود خالص') or 0,
        data.get('eps') or data.get('سود هر سهم') or 0,
        data.get('gross_profit') or data.get('سود ناخالص') or 0,
        data.get('operating_profit') or data.get('سود عملیاتی') or 0,
        data.get('pre_tax_profit') or data.get('سود قبل از مالیات') or 0,
        data.get('tax') or data.get('مالیات') or 0,
        data.get('dollar_rate') or data.get('نرخ دلار') or 0,
        data.get('net_margin') or data.get('حاشیه سود خالص (%)') or 0,
        data.get('cost_to_revenue') or data.get('هزینه تولید به فروش (%)') or 0,
        data.get('sales_amount') or 0 # Use 'sales_amount' specifically for monthly
    )

    try:
        c.execute(query, values)
        logging.debug(f"Queued insert/replace for {symbol} {year} {report_type} {quarter or month}")
        return True
    except sqlite3.Error as e:
        # Log detailed error including the values that failed
        logging.error(f"خطای پایگاه داده هنگام درج/جایگزینی برای {symbol} {year} {report_type}: {e}")
        logging.error(f"Failed Values Tuple: {values}")
        logging.error(f"Original Data Dict: {data}")
        return False

def delete_symbol_data(symbol: str):
    """حذف تمام رکوردهای مربوط به یک نماد خاص"""
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        logging.info(f"در حال حذف داده‌های نماد {symbol}...")
        c.execute("DELETE FROM reports WHERE symbol = ?", (symbol,))
        deleted_rows = c.rowcount # Get number of deleted rows
        conn.commit()
        logging.info(f"{deleted_rows} رکورد برای نماد {symbol} حذف شد.")
        return True
    except sqlite3.Error as e:
        logging.error(f"خطا در حذف داده‌های نماد {symbol}: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def delete_industry_data(industry: str):
    """حذف تمام رکوردهای مربوط به یک صنعت خاص"""
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        logging.info(f"در حال حذف داده‌های صنعت {industry}...")
        c.execute("DELETE FROM reports WHERE industry = ?", (industry,))
        deleted_rows = c.rowcount
        conn.commit()
        logging.info(f"{deleted_rows} رکورد برای صنعت {industry} حذف شد.")
        return True
    except sqlite3.Error as e:
        logging.error(f"خطا در حذف داده‌های صنعت {industry}: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

def process_symbol_files(symbol: str, industry: str, base_dir: str, status_queue: Optional[queue.Queue] = None):
    """پردازش تمام فایل‌های گزارش‌های یک نماد و درج در دیتابیس"""
    symbol_processed = False
    base_path = os.path.join(base_dir, industry, f"reports_{symbol}")
    if not os.path.isdir(base_path):
        msg = f"هشدار: پوشه نماد یافت نشد و رد شد: {base_path}"
        logging.warning(msg)
        if status_queue: status_queue.put(msg)
        return # Skip this symbol if folder doesn't exist

    conn = None
    try:
        conn = sqlite3.connect(DB_PATH) # Open connection once per symbol

        # پردازش گزارش‌های سالانه
        yearly_dir = os.path.join(base_path, 'yearly')
        if os.path.exists(yearly_dir):
            for file in os.listdir(yearly_dir):
                if file.endswith('.html'):
                    path = os.path.join(yearly_dir, file)
                    result = extract_from_html(path) # Call extraction func
                    if result and isinstance(result, dict):
                        # *** مهم: بررسی وجود کلید 'سال' ***
                        if year := result.get('سال'):
                            if isinstance(year, int) and year > 1300: # Basic validation
                                insert_report(conn, symbol, industry, year, 'yearly', None, None, result)
                                symbol_processed = True
                            else:
                                logging.warning(f"مقدار 'سال' نامعتبر ({year}) در گزارش سالانه یافت شد: {path}")
                        else:
                            logging.warning(f"کلید 'سال' در نتیجه استخراج سالانه یافت نشد: {path}")
                    elif result is not None:
                        logging.warning(f"نتیجه استخراج سالانه یک دیکشنری نبود: {path} | Result: {result}")

        # پردازش گزارش‌های فصلی
        quarterly_dir = os.path.join(base_path, 'quarterly')
        if os.path.exists(quarterly_dir):
            for file in os.listdir(quarterly_dir):
                if file.endswith('.html'):
                    path = os.path.join(quarterly_dir, file)
                    result = extract_financial_data(path) # Call extraction func
                    if result and isinstance(result, dict):
                        # *** مهم: بررسی وجود کلیدهای 'سال' و 'فصل' ***
                        year = result.get('سال')
                        quarter = result.get('فصل')
                        if year and quarter:
                             if isinstance(year, int) and year > 1300 and isinstance(quarter, str) and quarter.startswith('Q'): # Basic validation
                                insert_report(conn, symbol, industry, year, 'quarterly', quarter, None, result)
                                symbol_processed = True
                             else:
                                logging.warning(f"مقادیر 'سال' ({year}) یا 'فصل' ({quarter}) نامعتبر در گزارش فصلی یافت شد: {path}")
                        else:
                            logging.warning(f"کلیدهای 'سال' ({year}) یا 'فصل' ({quarter}) در نتیجه استخراج فصلی یافت نشد: {path}")
                    elif result is not None:
                        logging.warning(f"نتیجه استخراج فصلی یک دیکشنری نبود: {path} | Result: {result}")

        # پردازش گزارش‌های ماهانه
        monthly_dir = os.path.join(base_path, 'monthly')
        if os.path.exists(monthly_dir):
            for file in os.listdir(monthly_dir):
                if file.endswith('.html'):
                    path = os.path.join(monthly_dir, file)
                    result = extract_sales_data(path) # Call extraction func
                    if result and isinstance(result, dict):
                         # *** مهم: بررسی وجود کلیدهای 'year' و 'month' ***
                        year = result.get('year')
                        month = result.get('month')
                        sales = result.get('sales_amount') # Sales amount is the primary data here
                        if year and month and sales is not None: # Ensure sales is not None
                            if isinstance(year, int) and year > 1300 and isinstance(month, int) and 1 <= month <= 12: # Basic validation
                                # Pass only the sales amount, other fields are NULL for monthly
                                monthly_data = {'sales_amount': sales}
                                insert_report(conn, symbol, industry, year, 'monthly', None, month, monthly_data)
                                symbol_processed = True
                            else:
                                logging.warning(f"مقادیر 'year' ({year}) یا 'month' ({month}) نامعتبر در گزارش ماهانه یافت شد: {path}")
                        else:
                            logging.warning(f"کلیدهای 'year' ({year}), 'month' ({month}) یا 'sales_amount' ({sales}) در نتیجه استخراج ماهانه یافت نشد: {path}")
                    elif result is not None:
                         logging.warning(f"نتیجه استخراج ماهانه یک دیکشنری نبود: {path} | Result: {result}")

        conn.commit() # Commit all successful inserts/replaces for this symbol
        if symbol_processed:
            msg = f"پردازش نماد {symbol} کامل شد."
            logging.info(msg)
            if status_queue: status_queue.put(msg)
        else:
            msg = f"هیچ گزارش معتبری برای پردازش نماد {symbol} یافت نشد."
            logging.info(msg)
            if status_queue: status_queue.put(msg)

    except sqlite3.Error as e:
        logging.error(f"خطای پایگاه داده در حین پردازش نماد {symbol}: {e}", exc_info=True)
        if conn: conn.rollback()
        if status_queue: status_queue.put(f"خطای DB در پردازش {symbol}: {e}")
    except Exception as e:
        logging.error(f"خطای نامشخص در پردازش نماد {symbol}: {e}", exc_info=True)
        if conn: conn.rollback()
        if status_queue: status_queue.put(f"خطای ناشناخته در پردازش {symbol}: {e}")
    finally:
        if conn:
            conn.close()


def run_processing(base_dir: str, companies_json: str,
                   target_symbol: Optional[str] = None,
                   target_industry: Optional[str] = None,
                   overwrite: bool = False,
                   status_queue: Optional[queue.Queue] = None):
    """تابع اصلی برای اجرای پردازش با قابلیت هدف‌گیری و بازنویسی"""
    if status_queue: status_queue.put("شروع فرآیند پردازش...")
    logging.info("شروع فرآیند پردازش...")
    try:
        # --- اعتبارسنجی ورودی‌ها ---
        if not os.path.isdir(base_dir):
            raise FileNotFoundError(f"پوشه پایه گزارش‌ها یافت نشد: {base_dir}")
        if not os.path.isfile(companies_json):
             raise FileNotFoundError(f"فایل ../configs/companies.json یافت نشد: {companies_json}")

        if status_queue: status_queue.put(f"خواندن فایل شرکت‌ها از: {companies_json}")
        companies_df = pd.read_json(companies_json).T
        logging.info(f"تعداد {len(companies_df)} شرکت از فایل خوانده شد.")
        if 'industry' not in companies_df.columns:
            logging.warning("ستون 'industry' در فایل ../configs/companies.json وجود ندارد. صنعت 'نامشخص' در نظر گرفته می‌شود.")
            companies_df['industry'] = 'نامشخص'


        companies_to_process: List[tuple[str, str, str]] = [] # (symbol, industry, base_dir)

        # --- تعیین شرکت‌های هدف و مدیریت بازنویسی ---
        if target_symbol:
            target_symbol = target_symbol.strip().upper()
            if target_symbol in companies_df.index:
                if overwrite:
                    msg = f"درخواست بازنویسی برای نماد {target_symbol}."
                    logging.info(msg)
                    if status_queue: status_queue.put(msg)
                    if not delete_symbol_data(target_symbol):
                         raise Exception(f"حذف داده‌های نماد {target_symbol} با شکست مواجه شد. به لاگ‌ها مراجعه کنید.")
                row = companies_df.loc[target_symbol]
                industry = row.get('industry', 'نامشخص')
                companies_to_process.append((target_symbol, industry, base_dir))
                msg = f"پردازش فقط برای نماد '{target_symbol}' در صنعت '{industry}' اجرا می‌شود."
                logging.info(msg)
                if status_queue: status_queue.put(msg)
            else:
                raise ValueError(f"نماد {target_symbol} در فایل ../configs/companies.json یافت نشد.")

        elif target_industry:
            target_industry = target_industry.strip()
            # جستجوی بدون حساسیت به حروف کوچک و بزرگ برای صنعت
            industry_df = companies_df[companies_df['industry'].str.strip().str.lower() == target_industry.lower()]
            if not industry_df.empty:
                actual_industry_name = industry_df['industry'].iloc[0] # Get consistent industry name from data
                if overwrite:
                     msg = f"درخواست بازنویسی برای صنعت {actual_industry_name}."
                     logging.info(msg)
                     if status_queue: status_queue.put(msg)
                     if not delete_industry_data(actual_industry_name):
                         raise Exception(f"حذف داده‌های صنعت {actual_industry_name} با شکست مواجه شد. به لاگ‌ها مراجعه کنید.")

                for symbol, row in industry_df.iterrows():
                    companies_to_process.append((symbol, actual_industry_name, base_dir))

                msg = f"پردازش برای {len(companies_to_process)} نماد در صنعت '{actual_industry_name}' اجرا می‌شود."
                logging.info(msg)
                if status_queue: status_queue.put(msg)
            else:
                 raise ValueError(f"صنعت '{target_industry}' یافت نشد یا هیچ نمادی در این صنعت در ../configs/companies.json وجود ندارد.")

        else:
            # پردازش همه شرکت‌ها
            if overwrite:
                 msg = "هشدار: درخواست بازنویسی برای *تمام* نمادها. تمام داده‌های موجود حذف خواهند شد!"
                 logging.warning(msg)
                 if status_queue: status_queue.put(msg)
                 # گزینه ۱: حذف کل جدول و ایجاد مجدد (سریعتر برای حجم زیاد)
                 # if not init_db(): # Re-initialize (drops and creates)
                 #     raise Exception("مقداردهی اولیه پایگاه داده برای بازنویسی کلی با شکست مواجه شد.")
                 # logging.info("پایگاه داده برای بازنویسی کلی مجددا مقداردهی اولیه شد.")
                 # if status_queue: status_queue.put("پایگاه داده برای بازنویسی کلی بازنشانی شد.")

                 # گزینه ۲: حذف تمام رکوردها (امن‌تر اگر init_db مشکل داشته باشد)
                 conn_del = None
                 try:
                     conn_del = sqlite3.connect(DB_PATH)
                     logging.info("در حال حذف تمام رکوردهای جدول reports برای بازنویسی کلی...")
                     cur_del = conn_del.cursor()
                     cur_del.execute("DELETE FROM reports")
                     deleted_rows = cur_del.rowcount
                     conn_del.commit()
                     logging.info(f"{deleted_rows} رکورد از جدول reports حذف شدند.")
                     if status_queue: status_queue.put(f"تمام {deleted_rows} داده‌های قبلی حذف شدند.")
                 except sqlite3.Error as e:
                     logging.error(f"خطا در حذف تمام داده‌ها برای بازنویسی کلی: {e}")
                     if status_queue: status_queue.put(f"خطا در حذف تمام داده‌ها: {e}")
                     raise # Stop processing if delete fails
                 finally:
                     if conn_del: conn_del.close()

            # افزودن همه شرکت‌ها به لیست پردازش
            for symbol, row in companies_df.iterrows():
                 industry = row.get('industry', 'نامشخص')
                 companies_to_process.append((symbol, industry, base_dir))

            msg = f"پردازش برای تمام {len(companies_to_process)} نماد اجرا می‌شود (بازنویسی={'فعال' if overwrite else 'غیرفعال'})."
            logging.info(msg)
            if status_queue: status_queue.put(msg)


        # --- اجرای پردازش موازی ---
        if not companies_to_process:
            msg = "هیچ شرکتی برای پردازش یافت نشد."
            logging.warning(msg)
            if status_queue: status_queue.put(msg)
            return

        processed_count = 0
        total_count = len(companies_to_process)
        if status_queue: status_queue.put(f"شروع پردازش {total_count} نماد با {MAX_WORKERS} ترد...")

        # Use ThreadPoolExecutor for parallel processing
        with ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="Worker") as executor:
            # Create futures for each symbol processing task
            # Pass symbol, industry, base_dir, and queue to the worker function
            futures = {executor.submit(process_symbol_files, symbol, industry, bdir, status_queue): symbol
                       for symbol, industry, bdir in companies_to_process}

            for future in as_completed(futures):
                symbol_name = futures[future]
                try:
                    future.result()  # Get result or raise exception from the thread
                    processed_count += 1
                    logging.info(f"ترد برای نماد {symbol_name} با موفقیت پایان یافت.")
                    # Update progress (optional, can make GUI slow if too many updates)
                    # if status_queue: status_queue.put(f"پیشرفت: {processed_count}/{total_count} نماد")
                except Exception as exc:
                    logging.error(f"خطا در ترد پردازش نماد {symbol_name}: {exc}", exc_info=True)
                    if status_queue: status_queue.put(f"خطا در پردازش نماد {symbol_name}: {exc}")

        # --- پایان پردازش ---
        final_msg = f" پردازش کامل شد. {processed_count} نماد از {total_count} مورد بررسی قرار گرفت."
        logging.info(final_msg)
        if status_queue: status_queue.put(final_msg)

    except FileNotFoundError as e:
        logging.error(f"خطای فایل یافت نشد: {e}")
        if status_queue: status_queue.put(f"خطا: فایل یا پوشه ضروری یافت نشد: {e}")
    except ValueError as e:
        logging.error(f"خطای مقدار ورودی: {e}")
        if status_queue: status_queue.put(f"خطا: ورودی نامعتبر: {e}")
    except sqlite3.Error as e:
         logging.error(f"خطای پایگاه داده در سطح پردازش اصلی: {e}", exc_info=True)
         if status_queue: status_queue.put(f"خطای پایگاه داده: {e}. به لاگ‌ها مراجعه کنید.")
    except Exception as e:
        # Catch-all for any other unexpected error during setup or orchestration
        logging.error(f"خطای پیش‌بینی نشده در اجرای پردازش: {e}", exc_info=True)
        if status_queue:
            status_queue.put(f"خطای سیستمی: {e}")


# === رابط کاربری گرافیکی (GUI) ===

class FinancialDataGUI:
    def __init__(self, master):
        self.master = master
        master.title("پردازشگر داده‌های مالی کدال - نسخه ۲")
        master.geometry("650x550") # Slightly wider

        # --- Style ---
        self.style = ttk.Style()
        try:
            # Try themes for a better look
            available_themes = self.style.theme_names()
            logging.debug(f"Available themes: {available_themes}")
            if 'vista' in available_themes:
                self.style.theme_use('vista')
            elif 'clam' in available_themes:
                self.style.theme_use('clam')
            # Configure default font if needed, especially for Persian
            # self.style.configure('.', font=('Tahoma', 10))
        except tk.TclError:
            logging.warning("ttk themes not available or failed to apply.")

        # --- Variables ---
        self.base_dir = tk.StringVar(value=os.path.abspath("C:/Users/Administrator/Documents/codal_reportsoutputs")) # Use absolute path
        self.companies_json = tk.StringVar(value=os.path.abspath("../configs/companies.json")) # Use absolute path
        self.target_symbol = tk.StringVar()
        self.target_industry = tk.StringVar()
        self.overwrite_var = tk.BooleanVar(value=False)
        self.status_queue = queue.Queue()
        self.processing_thread = None # To keep track of the worker thread

        # --- Layout Frames ---
        # Pad ensures spacing around the frame, padx/pady inside the frame
        input_frame = ttk.Frame(master, padding="10 10 10 5")
        input_frame.pack(fill=tk.X, padx=5, pady=2)

        target_frame = ttk.Frame(master, padding="10 5 10 5")
        target_frame.pack(fill=tk.X, padx=5, pady=2)

        action_frame = ttk.Frame(master, padding="10 5 10 5")
        action_frame.pack(fill=tk.X, padx=5, pady=2)

        status_frame = ttk.LabelFrame(master, text=" وضعیت و پیام‌ها ", padding="10 5 10 10") # Use LabelFrame
        status_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # --- Input Fields ---
        ttk.Label(input_frame, text="پوشه گزارش‌ها:").grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)
        self.dir_entry = ttk.Entry(input_frame, textvariable=self.base_dir, width=60) # Wider entry
        self.dir_entry.grid(row=0, column=1, padx=5, pady=5, sticky=tk.EW)
        self.dir_button = ttk.Button(input_frame, text="انتخاب...", command=self.browse_dir)
        self.dir_button.grid(row=0, column=2, padx=5, pady=5)

        ttk.Label(input_frame, text="فایل شرکت‌ها (JSON):").grid(row=1, column=0, padx=5, pady=5, sticky=tk.W)
        self.json_entry = ttk.Entry(input_frame, textvariable=self.companies_json, width=60)
        self.json_entry.grid(row=1, column=1, padx=5, pady=5, sticky=tk.EW)
        self.json_button = ttk.Button(input_frame, text="انتخاب...", command=self.browse_json)
        ../configs/self.json_button.grid(row=1, column=2, padx=5, pady=5)

        input_frame.columnconfigure(1, weight=1) # Make entry field expandable

        # --- Target Fields ---
        ttk.Label(target_frame, text="نماد خاص (اختیاری):").grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)
        self.symbol_entry = ttk.Entry(target_frame, textvariable=self.target_symbol, width=15)
        self.symbol_entry.grid(row=0, column=1, padx=(0, 20), pady=5, sticky=tk.W) # Add padding after

        ttk.Label(target_frame, text="صنعت خاص (اختیاری):").grid(row=0, column=2, padx=5, pady=5, sticky=tk.W)
        self.industry_entry = ttk.Entry(target_frame, textvariable=self.target_industry, width=35) # Adjusted width
        self.industry_entry.grid(row=0, column=3, padx=5, pady=5, sticky=tk.EW)

        self.overwrite_check = ttk.Checkbutton(target_frame, text="بازنویسی داده‌های موجود (Overwrite)", variable=self.overwrite_var)
        self.overwrite_check.grid(row=1, column=0, columnspan=4, padx=5, pady=10, sticky=tk.W)

        target_frame.columnconfigure(3, weight=1) # Make industry entry expandable

        # --- Action Buttons ---
        # Add padding between buttons
        self.run_symbol_button = ttk.Button(action_frame, text="پردازش نماد خاص", command=self.run_process_symbol)
        self.run_symbol_button.pack(side=tk.LEFT, padx=(0, 5), pady=5)

        self.run_industry_button = ttk.Button(action_frame, text="پردازش صنعت خاص", command=self.run_process_industry)
        self.run_industry_button.pack(side=tk.LEFT, padx=5, pady=5)

        self.run_all_button = ttk.Button(action_frame, text="پردازش همه", command=self.run_process_all)
        self.run_all_button.pack(side=tk.LEFT, padx=5, pady=5)

        # Add a separator before Exit button
        ttk.Separator(action_frame, orient=tk.VERTICAL).pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 5), pady=5)

        self.exit_button = ttk.Button(action_frame, text="خروج", command=self.safe_exit)
        self.exit_button.pack(side=tk.RIGHT, padx=(5, 0), pady=5)

        # --- Status Area ---
        self.status_text = scrolledtext.ScrolledText(status_frame, height=15, wrap=tk.WORD, state=tk.DISABLED, font=('Tahoma', 9)) # Slightly smaller font for logs
        self.status_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # --- Initial Setup ---
        self.log_status("آماده‌سازی برنامه...", clear=True)
        self.log_status(f"فایل لاگ: {os.path.abspath(log_filename)}", clear=False)
        self.log_status(f"فایل پایگاه داده: {DB_PATH}", clear=False)

        # Initialize DB and check status
        if init_db():
            self.log_status("پایگاه داده با موفقیت مقداردهی اولیه شد.", clear=False)
        else:
            self.log_status("خطای بحرانی: پایگاه داده مقداردهی اولیه نشد! لطفاً فایل لاگ را بررسی کنید.", clear=False)
            self.set_buttons_state(tk.DISABLED) # Disable actions if DB fails
            self.exit_button.config(state=tk.NORMAL) # Keep Exit enabled
            messagebox.showerror("خطای پایگاه داده", f"امکان مقداردهی اولیه پایگاه داده وجود ندارد.\nمسیر: {DB_PATH}\n\nلطفاً فایل لاگ ({log_filename}) را برای جزئیات بررسی کنید.\nبرنامه ممکن است به درستی کار نکند.")

        # Start queue listener
        self.master.after(100, self.process_queue)

    def log_status(self, message, clear=False):
        """Adds a message to the status text area and logs it."""
        try:
            self.status_text.config(state=tk.NORMAL)
            if clear:
                self.status_text.delete('1.0', tk.END)
            self.status_text.insert(tk.END, message + "\n")
            self.status_text.see(tk.END) # Scroll to the end
            self.status_text.config(state=tk.DISABLED)
            logging.info(f"GUI Status: {message}") # Also log GUI messages
        except tk.TclError as e:
            # Handle cases where the widget might be destroyed during shutdown
            logging.warning(f"Error updating status text (possibly during exit): {e}")


    def browse_dir(self):
        """Opens a directory browser."""
        # Use initialdir based on current entry, fallback to home if invalid
        initial_dir = self.base_dir.get()
        if not os.path.isdir(initial_dir):
             initial_dir = os.path.expanduser('~')

        dirname = filedialog.askdirectory(initialdir=initial_dir, title="پوشه گزارش‌ها را انتخاب کنید")
        if dirname:
            self.base_dir.set(os.path.abspath(dirname)) # Store absolute path

    def browse_json(self):
        """Opens a file browser for the JSON file."""
         # Use initialdir based on current entry's directory, fallback to home
        current_path = self.companies_json.get()
        initial_dir = os.path.dirname(current_path)
        if not os.path.isdir(initial_dir):
             initial_dir = os.path.expanduser('~')

        filename = filedialog.askopenfilename(
            initialdir=initial_dir,
            title="فایل ../configs/companies.json را انتخاب کنید",
            filetypes=(("JSON files", "*.json"), ("All files", "*.*"))
        )
        if filename:
            self.companies_json.set(os.path.abspath(filename)) # Store absolute path

    def set_buttons_state(self, state):
        """Enable or disable action buttons."""
        self.run_symbol_button.config(state=state)
        self.run_industry_button.config(state=state)
        self.run_all_button.config(state=state)
        # Keep Exit button always enabled? Maybe disable during critical ops? For now, keep enabled.
        # self.exit_button.config(state=state)

    def process_queue(self):
        """Processes messages from the status queue to update the GUI."""
        try:
            while True: # Process all messages currently in the queue
                msg = self.status_queue.get_nowait()
                self.log_status(msg, clear=False) # Append messages
        except queue.Empty:
            pass # No more messages
        except Exception as e:
            logging.error(f"Error processing status queue: {e}")
        finally:
            # Reschedule itself only if the master window still exists
            if self.master.winfo_exists():
                self.master.after(100, self.process_queue)

    def start_processing_thread(self, target_func, args_tuple):
        """Starts the processing in a separate thread if not already running."""
        if self.processing_thread and self.processing_thread.is_alive():
            messagebox.showwarning("پردازش در حال انجام", "یک عملیات پردازش دیگر در حال اجرا است. لطفاً منتظر بمانید.")
            return

        self.set_buttons_state(tk.DISABLED)
        self.log_status("شروع پردازش...", clear=True)
        logging.info("--- Threaded Processing Started ---")

        # Pass the status queue to the target function
        full_args = args_tuple[:-1] + (self.status_queue,) # Replace placeholder queue if needed

        # Create and start the thread
        self.processing_thread = threading.Thread(
            target=target_func,
            args=full_args, # Pass arguments correctly
            daemon=True # Allows GUI to exit even if thread hangs (use with caution)
        )
        self.processing_thread.start()

        # Check thread status periodically
        self.master.after(500, self.check_thread_status)

    def check_thread_status(self):
        """Checks if the processing thread is still running and re-enables buttons if finished."""
        if self.processing_thread: # Check if thread object exists
            if self.processing_thread.is_alive():
                # Still running, check again later
                 if self.master.winfo_exists(): # Check if window still exists
                    self.master.after(500, self.check_thread_status)
            else:
                # Thread finished
                logging.info("--- Threaded Processing Finished ---")
                self.log_status("پردازش خاتمه یافت.", clear=False)
                self.set_buttons_state(tk.NORMAL)
                self.processing_thread = None # Reset thread tracker
        else:
             # No active thread, ensure buttons are enabled (e.g., after an error before thread start)
             self.set_buttons_state(tk.NORMAL)


    def run_process_symbol(self):
        symbol = self.target_symbol.get().strip().upper()
        if not symbol:
            messagebox.showwarning("ورودی نامعتبر", "لطفا نام نماد مورد نظر را وارد کنید.")
            return
        # Validate paths before starting thread
        if not os.path.isdir(self.base_dir.get()) or not os.path.isfile(self.companies_json.get()):
             messagebox.showerror("مسیر نامعتبر", "لطفاً مسیرهای معتبر برای پوشه گزارش‌ها و فایل JSON شرکت‌ها را انتخاب کنید.")
             return

        self.start_processing_thread(
            run_processing,
            (self.base_dir.get(), self.companies_json.get(), symbol, None, self.overwrite_var.get(), self.status_queue) # Pass queue
        )

    def run_process_industry(self):
        industry = self.target_industry.get().strip()
        if not industry:
            messagebox.showwarning("ورودی نامعتبر", "لطفا نام صنعت مورد نظر را وارد کنید.")
            return
        # Validate paths before starting thread
        if not os.path.isdir(self.base_dir.get()) or not os.path.isfile(self.companies_json.get()):
             messagebox.showerror("مسیر نامعتبر", "لطفاً مسیرهای معتبر برای پوشه گزارش‌ها و فایل JSON شرکت‌ها را انتخاب کنید.")
             return

        self.start_processing_thread(
            run_processing,
            (self.base_dir.get(), self.companies_json.get(), None, industry, self.overwrite_var.get(), self.status_queue) # Pass queue
        )

    def run_process_all(self):
        # Validate paths before starting thread
        if not os.path.isdir(self.base_dir.get()) or not os.path.isfile(self.companies_json.get()):
             messagebox.showerror("مسیر نامعتبر", "لطفاً مسیرهای معتبر برای پوشه گزارش‌ها و فایل JSON شرکت‌ها را انتخاب کنید.")
             return

        # Ask for confirmation if overwrite is checked for "Process All"
        if self.overwrite_var.get():
            if not messagebox.askyesno("تایید بازنویسی کلی", "هشدار جدی!\n\nشما گزینه 'بازنویسی' را برای 'پردازش همه' انتخاب کرده‌اید.\nاین عمل **تمام داده‌های موجود** در پایگاه داده را حذف و با داده‌های جدید جایگزین می‌کند.\n\nآیا ۱۰۰٪ مطمئن هستید که می‌خواهید ادامه دهید؟", icon='warning'):
                self.log_status("عملیات بازنویسی کلی توسط کاربر لغو شد.", clear=False)
                return # User cancelled

        self.start_processing_thread(
            run_processing,
            (self.base_dir.get(), self.companies_json.get(), None, None, self.overwrite_var.get(), self.status_queue) # Pass queue
        )

    def safe_exit(self):
        """Handles application exit gracefully."""
        if self.processing_thread and self.processing_thread.is_alive():
            if messagebox.askyesno("خروج", "پردازش هنوز در حال انجام است. آیا مطمئن هستید که می‌خواهید خارج شوید؟\n(این کار ممکن است باعث ناقص ماندن داده‌ها شود)", icon='warning'):
                 logging.warning("کاربر در حین پردازش درخواست خروج داد.")
                 self.master.destroy() # Force close
            else:
                return # Don't exit yet
        else:
            logging.info("--- پایان اجرای برنامه ---")
            self.master.destroy()


if __name__ == '__main__':
    # --- راه‌اندازی GUI ---
    root = tk.Tk()
    app = FinancialDataGUI(root)
    # Set window close protocol
    root.protocol("WM_DELETE_WINDOW", app.safe_exit)
    root.mainloop()