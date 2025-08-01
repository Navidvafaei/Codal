# -*- coding: utf-8 -*-
import os
import sqlite3
import warnings
import math
from typing import Tuple, Dict
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill, Font, Border, Side
from openpyxl.drawing.image import Image

# تنظیمات ثابت‌ها
DB_PATH = '../db/financial_data.db'
CHART_DIR = 'charts'
OUTPUT_PATH = '../output/financial_report_professional.xlsx'

COLOR_HEADER = 'FF4472C4'
COLOR_EVEN = 'FFD9E1F2'
COLOR_ODD = 'FFFFFFFF'

FONT_PERSIAN = 'B Nazanin'
FONT_PERSIAN_BOLD = 'B Nazanin Bold'

dollar_rates = {
    1403: 450000, 1402: 380000, 1401: 250000, 1400: 210000, 1399: 170000,
    1398: 110000, 1397: 70000, 1396: 35000, 1395: 31000, 1394: 28500,
    1393: 26500, 1392: 24500, 1391: 18000, 1390: 12260
}

persian_names = {
    'symbol': 'نماد', 'industry': 'صنعت', 'year': 'سال', 'month': 'ماه',
    'revenue': 'درآمد تجمعی (م.ر)', 'monthly_sales': 'فروش ماهانه (م.ر)',
    'cost': 'بهای تمام شده (م.ر)', 'net_profit': 'سود خالص (م.ر)',
    'exchange_rate': 'نرخ دلار (ریال)', 'cost_ratio': 'نسبت بهای تمام شده (%)',
    'profit_margin': 'حاشیه سود خالص (%)', 'revenue_usd': 'درآمد دلاری (م.دلار)',
    'revenue_growth': 'رشد درآمد (%)', 'profit_growth': 'رشد سود خالص (%)',
    'revenue_usd_growth': 'رشد درآمد دلاری (%)'
}

# --- توابع کمکی ---
def format_with_comma(x):
    try:
        if pd.isna(x): return 'N/A'
        num = int(float(x))
        return '{:,.0f}'.format(num)
    except (ValueError, TypeError): return str(x)

def format_percentage(x):
    try:
        if pd.isna(x): return 'N/A'
        return f"{float(x):.2f}%"
    except (ValueError, TypeError): return str(x)

def safe_float(value):
    if pd.isna(value): return None
    if isinstance(value, str):
        cleaned_value = ''.join(filter(lambda char: char.isdigit() or char == '.' or char == '-', str(value)))
        if not cleaned_value or cleaned_value == '-': return None
        try: return float(cleaned_value)
        except ValueError: return None
    elif isinstance(value, (int, float)): return float(value)
    return None

# --- توابع اصلی ---
def fetch_data(db_path, symbol=None, industry=None):
    conn = sqlite3.connect(db_path)
    conditions, params = [], {}
    if symbol: 
        conditions.append("symbol = :symbol")
        params['symbol'] = symbol
    if industry: 
        conditions.append("industry = :industry")
        params['industry'] = industry
        
    condition_str = ' AND '.join(conditions) if conditions else '1=1'
    
    queries = {
        'yearly': f'''SELECT symbol, industry, year, revenue, cost, net_profit 
                     FROM reports 
                     WHERE year != 0 AND quarter IS NULL AND month IS NULL AND {condition_str}''',
        'quarterly': f'''SELECT symbol, industry, year, quarter, revenue, cost, net_profit 
                        FROM reports 
                        WHERE year != 0 AND quarter IS NOT NULL AND month IS NULL AND {condition_str}''',
        'monthly': f'''SELECT symbol, industry, year, month, sales_amount AS revenue 
                      FROM reports 
                      WHERE year != 0 AND month IS NOT NULL AND {condition_str}'''
    }
    
    dfs = {}
    try:
        for name, query in queries.items():
            try: 
                dfs[name] = pd.read_sql_query(query, conn, params=params)
            except pd.io.sql.DatabaseError as e:
                print(f" خطای SQL '{name}': {e}")
                dfs[name] = pd.DataFrame()
    finally: 
        conn.close()
    
    return dfs.get('yearly', pd.DataFrame()), dfs.get('quarterly', pd.DataFrame()), dfs.get('monthly', pd.DataFrame())

# def calculate_yearly_metrics(df):
#     if df.empty: return df.copy()
    
#     df_calc = df.copy()
#     numeric_cols = ['revenue', 'cost', 'net_profit', 'year']
    
#     for col in numeric_cols:
#         if col in df_calc.columns:
#             df_calc[col] = pd.to_numeric(df_calc[col], errors='coerce')
    
#     df_calc['year'] = df_calc['year'].astype('Int64')
#     df_calc.dropna(subset=['year', 'revenue'], inplace=True)
    
#     if df_calc.empty: return df_calc
    
#     # محاسبه متریک‌ها
#     df_calc['exchange_rate'] = df_calc['year'].map(dollar_rates)
#     df_calc['cost_ratio'] = (df_calc['cost'] / df_calc['revenue'].replace(0, pd.NA)).fillna(0) * 100
#     df_calc['profit_margin'] = (df_calc['net_profit'] / df_calc['revenue'].replace(0, pd.NA)).fillna(0) * 100
#     df_calc['revenue_usd'] = df_calc.apply(
#         lambda row: (row['revenue'] / row['exchange_rate']) * 1_000_000 
#         if pd.notna(row['exchange_rate']) and row['exchange_rate'] != 0 and pd.notna(row['revenue']) 
#         else pd.NA, axis=1
#     )
    
#     df_calc.sort_values(['symbol', 'year'], inplace=True)
    
#     # محاسبه رشدها
#     growth_metrics = ['revenue', 'net_profit', 'revenue_usd']
#     for metric in growth_metrics:
#         if metric in df_calc.columns:
#             df_calc[f'{metric}_growth'] = df_calc.groupby('symbol')[metric].pct_change().fillna(0) * 100
    
#     # گرد کردن اعداد
#     numeric_cols = df_calc.select_dtypes(include='number').columns.difference(['year'])
#     df_calc[numeric_cols] = df_calc[numeric_cols].round(2)
    
#     return df_calc

# def calculate_cagr(df, metric):
#     if df.empty or metric not in df.columns:
#         return None
        
#     df = df.dropna(subset=[metric, 'year']).sort_values('year')
#     df = df[pd.to_numeric(df[metric], errors='coerce') > 0]
    
#     if len(df) < 2:
#         return None
    
#     start_value = df[metric].iloc[0]
#     end_value = df[metric].iloc[-1]
#     start_year = df['year'].iloc[0]
#     end_year = df['year'].iloc[-1]
#     num_years = end_year - start_year
    
#     if num_years <= 0 or start_value <= 0:
#         return None
    
#     try:
#         cagr = ((end_value / start_value) ** (1 / num_years)) - 1
#         return round(cagr * 100, 2)
#     except (ZeroDivisionError, ValueError, OverflowError):
#         return None

# def generate_yearly_chart(df, symbol):
#     """تولید نمودار سالانه برای یک نماد"""
#     if df.empty or 'year' not in df.columns:
#         return None
    
#     os.makedirs(CHART_DIR, exist_ok=True)
#     df = df.sort_values('year')
    
#     plt.figure(figsize=(12, 6))
    
#     # نمودار درآمد و سود
#     plt.subplot(1, 2, 1)
#     plt.plot(df['year'], df['revenue'], 'b-o', label='درآمد')
#     plt.plot(df['year'], df['net_profit'], 'g--s', label='سود خالص')
#     plt.title(f'روند درآمد و سود {symbol}')
#     plt.xlabel('سال')
#     plt.ylabel('مقدار (میلیارد ریال)')
#     plt.legend()
#     plt.grid(True)
    
#     # نمودار حاشیه سود
#     plt.subplot(1, 2, 2)
#     plt.bar(df['year'], df['profit_margin'], color='orange', alpha=0.7)
#     plt.title(f'حاشیه سود خالص {symbol}')
#     plt.xlabel('سال')
#     plt.ylabel('درصد (%)')
#     plt.grid(axis='y')
    
#     plt.tight_layout()
#     chart_path = os.path.join(CHART_DIR, f'{symbol}_yearly.png')
#     plt.savefig(chart_path, dpi=150, bbox_inches='tight')
#     plt.close()
    
#     return chart_path

# def generate_excel_report(df, symbol):
#     """تولید گزارش اکسل حرفه‌ای"""
#     if df.empty:
#         return None
    
#     # ایجاد فایل اکسل
#     writer = pd.ExcelWriter(OUTPUT_PATH, engine='openpyxl')
#     df.to_excel(writer, sheet_name='گزارش مالی', index=False)
    
#     workbook = writer.book
#     worksheet = writer.sheets['گزارش مالی']
    
#     # تنظیم استایل‌ها
#     header_fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type='solid')
#     header_font = Font(name=FONT_PERSIAN_BOLD, color='FFFFFF', bold=True)
#     even_fill = PatternFill(start_color=COLOR_EVEN, end_color=COLOR_EVEN, fill_type='solid')
#     odd_fill = PatternFill(start_color=COLOR_ODD, end_color=COLOR_ODD, fill_type='solid')
#     border = Border(left=Side(style='thin'), right=Side(style='thin'), 
#                    top=Side(style='thin'), bottom=Side(style='thin'))
#     center_alignment = Alignment(horizontal='center', vertical='center')
    
#     # اعمال استایل به هدر
#     for cell in worksheet[1]:
#         cell.fill = header_fill
#         cell.font = header_font
#         cell.alignment = center_alignment
#         cell.border = border
    
#     # اعمال استایل به سطرها
#     for row in worksheet.iter_rows(min_row=2):
#         for cell in row:
#             cell.border = border
#             cell.alignment = center_alignment
#             if cell.row % 2 == 0:
#                 cell.fill = even_fill
#             else:
#                 cell.fill = odd_fill
    
#     # تنظیم عرض ستون‌ها
#     for col in worksheet.columns:
#         max_length = max(len(str(cell.value)) for cell in col)
#         adjusted_width = (max_length + 2) * 1.2
#         worksheet.column_dimensions[col[0].column_letter].width = adjusted_width
    
#     # اضافه کردن نمودار به اکسل
#     chart_path = generate_yearly_chart(df, symbol)
#     if chart_path and os.path.exists(chart_path):
#         img = Image(chart_path)
#         img.width = 600
#         img.height = 300
#         worksheet.add_image(img, f'H{len(df)+3}')
    
#     writer.close()
#     return OUTPUT_PATH

# def generate_summary(df, symbol):
#     """تولید خلاصه تحلیلی"""
#     if df.empty:
#         return f" داده‌ای برای نماد {symbol} یافت نشد"
    
#     latest_year = df['year'].max()
#     latest_data = df[df['year'] == latest_year].iloc[0]
    
#     cagr_revenue = calculate_cagr(df, 'revenue')
#     cagr_profit = calculate_cagr(df, 'net_profit')
    
#     summary = f"""
# 📊 *تحلیل مالی {symbol}*

# 🔹 آخرین سال گزارش: {latest_year}
# 🔹 درآمد: {format_with_comma(latest_data['revenue'])} میلیارد ریال
# 🔹 سود خالص: {format_with_comma(latest_data['net_profit'])} میلیارد ریال
# 🔹 حاشیه سود: {format_percentage(latest_data['profit_margin'])}
# 🔹 رشد مرکب درآمد (CAGR): {format_percentage(cagr_revenue) if cagr_revenue else 'N/A'}
# 🔹 رشد مرکب سود (CAGR): {format_percentage(cagr_profit) if cagr_profit else 'N/A'}

# 📈 *نمودارهای تحلیلی در ادامه ارسال می‌شوند*
# """
#     return summary

# def main(symbol: str) -> Tuple[str, Dict[str, str]]:
#     """تابع اصلی برای تحلیل فردی نماد"""
#     # دریافت داده‌ها
#     df_yearly, _, _ = fetch_data(DB_PATH, symbol=symbol)
    
#     if df_yearly.empty:
#         return f" داده‌ای برای نماد {symbol} یافت نشد", {}
    
#     # محاسبه متریک‌ها
#     df_calc = calculate_yearly_metrics(df_yearly)
    
#     # تولید گزارش
#     summary_text = generate_summary(df_calc, symbol)
    
#     # تولید نمودار
#     chart_path = generate_yearly_chart(df_calc, symbol)
#     chart_paths = {'yearly': chart_path} if chart_path else {}
    
#     # تولید فایل اکسل
#     generate_excel_report(df_calc, symbol)
    
#     return summary_text, chart_paths

# def group_analysis(symbol: str) -> Tuple[str, Dict[str, str]]:
#     """
#     تحلیل گروهی یک نماد با بررسی صنعت مربوطه
    
#     پارامترها:
#         symbol: نماد مورد نظر
        
#     خروجی:
#         tuple شامل:
#         - گزارش متنی تحلیل صنعت
#         - مسیرهای فایل‌های نمودار
#     """
#     # دریافت داده‌های نماد و صنعت آن
#     df_yearly, _, _ = fetch_data(DB_PATH, symbol=symbol)
    
#     if df_yearly.empty:
#         return f" داده‌ای برای نماد {symbol} یافت نشد", {}

#     # استخراج نام صنعت
#     industry = df_yearly['industry'].iloc[0] if 'industry' in df_yearly.columns else "نامشخص"
    
#     # دریافت داده‌های تمام نمادهای صنعت
#     df_industry_yearly, _, _ = fetch_data(DB_PATH, industry=industry)
    
#     if df_industry_yearly.empty:
#         return f" داده‌ای برای صنعت {industry} یافت نشد", {}

#     # محاسبه متریک‌ها برای تمام نمادهای صنعت
#     df_industry_calc = calculate_yearly_metrics(df_industry_yearly)
    
#     # محاسبه میانگین رشد صنعت
#     industry_avg_growth = df_industry_calc['revenue_growth'].mean()
    
#     # محاسبه CAGR صنعت
#     industry_cagr = calculate_cagr(df_industry_calc, 'revenue')
    
#     # یافتن برترین نمادهای صنعت
#     top_symbols = df_industry_calc.sort_values('revenue_growth', ascending=False).head(3)
    
#     # تولید گزارش متنی
#     report = generate_industry_report(industry, industry_avg_growth, industry_cagr, top_symbols, symbol)
    
#     # تولید نمودارهای صنعت
#     chart_paths = generate_industry_charts(df_industry_calc, industry, symbol)
    
#     return report, chart_paths

# def generate_industry_report(industry: str, avg_growth: float, cagr: float, 
#                            top_symbols: pd.DataFrame, target_symbol: str) -> str:
#     """تولید گزارش متنی تحلیل صنعت"""
#     report = f"""
# 📊 *تحلیل صنعت {industry}*

# 🔹 میانگین رشد سالانه صنعت: {avg_growth:.2f}%
# 🔹 نرخ رشد مرکب (CAGR) صنعت: {cagr:.2f}% در 10 سال گذشته

# 🏆 *برترین نمادهای صنعت از نظر رشد درآمد:*
# """
#     for idx, row in top_symbols.iterrows():
#         symbol_mark = "⭐" if row['symbol'] == target_symbol else ""
#         report += f"\n{symbol_mark} {row['symbol']}: رشد {row['revenue_growth']:.2f}% (حاشیه سود: {row['profit_margin']:.2f}%) {symbol_mark}"
    
#     report += "\n\n📈 *نمودارهای تحلیلی صنعت در ادامه ارسال می‌شوند*"
#     return report

# def generate_industry_charts(df_industry: pd.DataFrame, industry: str, target_symbol: str) -> Dict[str, str]:
#     """تولید نمودارهای تحلیل صنعت"""
#     chart_paths = {}
#     os.makedirs(CHART_DIR, exist_ok=True)
    
#     # نمودار مقایسه رشد نمادهای صنعت
#     plt.figure(figsize=(14, 7))
#     df_sorted = df_industry.sort_values('revenue_growth', ascending=False).head(10)
    
#     colors = ['green' if sym == target_symbol else 'blue' for sym in df_sorted['symbol']]
#     bars = plt.bar(df_sorted['symbol'], df_sorted['revenue_growth'], color=colors)
    
#     plt.title(f'مقایسه رشد درآمد نمادهای صنعت {industry}')
#     plt.ylabel('رشد درآمد (%)')
#     plt.xlabel('نماد')
#     plt.xticks(rotation=45)
#     plt.grid(axis='y', linestyle='--', alpha=0.7)
    
#     growth_chart_path = os.path.join(CHART_DIR, f'{industry}../output/_growth_comparison.png')
#     plt.tight_layout()
#     plt.savefig(growth_chart_path, dpi=150, bbox_inches='tight')
#     plt.close()
#     chart_paths['growth_comparison'] = growth_chart_path
    
#     # نمودار توزیع حاشیه سود در صنعت
#     plt.figure(figsize=(12, 6))
#     plt.hist(df_industry['profit_margin'].dropna(), bins=15, color='purple', alpha=0.7)
#     plt.axvline(x=df_industry[df_industry['symbol'] == target_symbol]['profit_margin'].mean(), 
#                 color='red', linestyle='--', linewidth=2, label=f'نماد {target_symbol}')
#     plt.title(f'توزیع حاشیه سود در صنعت {industry}')
#     plt.xlabel('حاشیه سود (%)')
#     plt.ylabel('تعداد نمادها')
#     plt.legend()
#     plt.grid(axis='y', alpha=0.5)
    
#     margin_chart_path = os.path.join(CHART_DIR, f'{industry}../output/_margin_distribution.png')
#     plt.tight_layout()
#     plt.savefig(margin_chart_path, dpi=150, bbox_inches='tight')
#     plt.close()
#     chart_paths['margin_distribution'] = margin_chart_path
    
#     return chart_paths


# -*- coding: utf-8 -*-
import os
import sqlite3
import warnings
import math
from typing import Tuple, Dict
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill, Font, Border, Side
from openpyxl.drawing.image import Image

# تنظیمات ثابت‌ها
DB_PATH = '../db/financial_data.db'
CHART_DIR = 'charts'
OUTPUT_DIR = 'output'
OUTPUT_PATH = os.path.join(OUTPUT_DIR, '../output/financial_report_professional.xlsx')

# ... (بقیه تنظیمات ثابت مانند قبل)

def calculate_yearly_metrics(df):
    if df.empty: 
        return df.copy()
    
    df_calc = df.copy()
    
    # تبدیل ستون‌های عددی و حذف مقادیر نامعتبر
    numeric_cols = ['revenue', 'cost', 'net_profit', 'year']
    for col in numeric_cols:
        if col in df_calc.columns:
            df_calc[col] = pd.to_numeric(df_calc[col], errors='coerce')
    
    df_calc = df_calc.dropna(subset=['year', 'revenue'])
    df_calc = df_calc.replace([np.inf, -np.inf], np.nan).dropna()
    
    if df_calc.empty:
        return df_calc
    
    # محاسبه متریک‌ها با فیلتر مقادیر نامتناهی
    df_calc['exchange_rate'] = df_calc['year'].map(dollar_rates)
    df_calc['cost_ratio'] = df_calc.apply(
        lambda row: (row['cost'] / row['revenue']) * 100 
        if pd.notna(row['cost']) and pd.notna(row['revenue']) and row['revenue'] != 0 
        else 0, axis=1
    )
    
    df_calc['profit_margin'] = df_calc.apply(
        lambda row: (row['net_profit'] / row['revenue']) * 100 
        if pd.notna(row['net_profit']) and pd.notna(row['revenue']) and row['revenue'] != 0 
        else 0, axis=1
    )
    
    df_calc['revenue_usd'] = df_calc.apply(
        lambda row: (row['revenue'] / row['exchange_rate']) * 1_000_000 
        if pd.notna(row['exchange_rate']) and row['exchange_rate'] != 0 and pd.notna(row['revenue']) 
        else pd.NA, axis=1
    )
    
    # محاسبه رشدها با فیلتر مقادیر نامتناهی
    df_calc = df_calc.sort_values(['symbol', 'year'])
    metrics = ['revenue', 'net_profit', 'revenue_usd']
    
    for metric in metrics:
        if metric in df_calc.columns:
            df_calc[f'{metric}_growth'] = df_calc.groupby('symbol')[metric].transform(
                lambda x: x.pct_change().replace([np.inf, -np.inf], np.nan)
            ).fillna(0) * 100
    
    return df_calc
def header_style(worksheet):
    """استایل دهی به هدر جدول در اکسل"""
    header_fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type='solid')
    header_font = Font(name=FONT_PERSIAN_BOLD, color='FFFFFF', bold=True)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.border = border
        cell.alignment = Alignment(horizontal='center', vertical='center')

def apply_data_styles(worksheet, num_rows):
    """استایل دهی به داده‌های جدول در اکسل"""
    even_fill = PatternFill(start_color=COLOR_EVEN, end_color=COLOR_EVEN, fill_type='solid')
    odd_fill = PatternFill(start_color=COLOR_ODD, end_color=COLOR_ODD, fill_type='solid')
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    for row in worksheet.iter_rows(min_row=2, max_row=num_rows+1):
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(horizontal='center', vertical='center')
            if cell.row % 2 == 0:
                cell.fill = even_fill
            else:
                cell.fill = odd_fill

def generate_excel_report(df, symbol):
    """تولید گزارش اکسل با فرمت حرفه‌ای"""
    if df.empty:
        return None
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    try:
        # ایجاد DataFrame برای اکسل
        excel_df = df.copy()
        excel_df['year'] = excel_df['year'].astype(str)
        
        # ایجاد فایل اکسل
        writer = pd.ExcelWriter(OUTPUT_PATH, engine='openpyxl')
        excel_df.to_excel(writer, sheet_name='گزارش مالی', index=False)
        
        workbook = writer.book
        worksheet = writer.sheets['گزارش مالی']
        
        # تنظیم استایل‌ها
        header_style(worksheet)
        apply_data_styles(worksheet, len(excel_df))
        
        # تنظیم عرض ستون‌ها
        for col in worksheet.columns:
            max_length = max(
                len(str(cell.value)) if cell.value else 0 
                for cell in col
            )
            adjusted_width = (max_length + 2) * 1.2
            worksheet.column_dimensions[col[0].column_letter].width = adjusted_width
        
        # ذخیره و بستن فایل
        writer.close()
        
        return OUTPUT_PATH
    except Exception as e:
        print(f"خطا در تولید فایل اکسل: {str(e)}")
        return None

def group_analysis(symbol: str) -> Tuple[str, Dict[str, str]]:
    """
    تحلیل گروهی بهبود یافته با فیلتر نمادهای با رشد نامتناهی
    """
    # دریافت داده‌های نماد و صنعت
    df_yearly, _, _ = fetch_data(DB_PATH, symbol=symbol)
    
    if df_yearly.empty:
        return f" داده‌ای برای نماد {symbol} یافت نشد", {}

    industry = df_yearly['industry'].iloc[0] if 'industry' in df_yearly.columns else "نامشخص"
    
    # دریافت و فیلتر داده‌های صنعت
    df_industry, _, _ = fetch_data(DB_PATH, industry=industry)
    df_industry = calculate_yearly_metrics(df_industry)
    
    if df_industry.empty:
        return f" داده‌ای برای صنعت {industry} یافت نشد", {}

    # فیلتر نمادهای با رشد نامعقول (بیش از 1000% یا کمتر از -100%)
    valid_symbols = df_industry.groupby('symbol').filter(
        lambda x: x['revenue_growth'].abs().max() <= 1000
    )['symbol'].unique()
    
    df_industry = df_industry[df_industry['symbol'].isin(valid_symbols)]
    
    # محاسبات صنعت
    industry_stats = df_industry.groupby('year').agg({
        'revenue': 'mean',
        'revenue_growth': 'mean',
        'profit_margin': 'mean'
    }).reset_index()
    
    # رتبه‌بندی بهبود یافته
    symbol_rank = df_industry.groupby('symbol').agg({
        'revenue_growth': 'mean',
        'profit_margin': 'mean'
    }).reset_index()
    
    symbol_rank['combined_score'] = (
        0.6 * symbol_rank['revenue_growth'] + 
        0.4 * symbol_rank['profit_margin']
    )
    symbol_rank = symbol_rank.sort_values('combined_score', ascending=False)
    
    # تولید گزارش
    report = generate_enhanced_industry_report(
        industry, 
        industry_stats, 
        symbol_rank, 
        symbol
    )
    
    # تولید نمودارها
    chart_paths = generate_enhanced_industry_charts(
        df_industry, 
        industry_stats, 
        industry, 
        symbol
    )
    
    return report, chart_paths

def generate_enhanced_industry_report(industry, stats, ranking, target_symbol):
    """گزارش متنی بهبود یافته برای تحلیل گروهی"""
    target_rank = ranking[ranking['symbol'] == target_symbol].index[0] + 1
    top_symbols = ranking.head(3)
    
    report = f"""
📊 *تحلیل پیشرفته صنعت {industry}*

🔹 رتبه نماد شما: {target_rank} از {len(ranking)}
🔹 میانگین رشد صنعت: {stats['revenue_growth'].mean():.2f}%
🔹 میانگین حاشیه سود: {stats['profit_margin'].mean():.2f}%

🏆 *نمادهای برتر صنعت:*
"""
    for idx, row in top_symbols.iterrows():
        symbol_mark = "👉" if row['symbol'] == target_symbol else ""
        report += (
            f"\n{symbol_mark} {row['symbol']}: "
            f"رشد {row['revenue_growth']:.2f}% - "
            f"سود {row['profit_margin']:.2f}% {symbol_mark}"
        )
    
    report += "\n\n📈 *نمودارهای تحلیلی در ادامه ارسال می‌شوند*"
    return report

def generate_enhanced_industry_charts(df, stats, industry, target_symbol):
    """نمودارهای بهبود یافته تحلیل گروهی"""
    chart_paths = {}
    os.makedirs(CHART_DIR, exist_ok=True)
    
    # نمودار 1: مقایسه رشد نمادها
    plt.figure(figsize=(14, 7))
    top_symbols = df.groupby('symbol')['revenue_growth'].mean().nlargest(10).index
    df_top = df[df['symbol'].isin(top_symbols)]
    
    for sym in df_top['symbol'].unique():
        sym_data = df_top[df_top['symbol'] == sym]
        color = 'green' if sym == target_symbol else 'blue'
        plt.plot(sym_data['year'], sym_data['revenue_growth'], 
                'o-' if sym == target_symbol else 's--', 
                color=color, label=sym)
    
    plt.title(f'مقایسه رشد سالانه نمادهای برتر صنعت {industry}')
    plt.xlabel('سال')
    plt.ylabel('رشد درآمد (%)')
    plt.legend()
    plt.grid(True)
    
    growth_path = os.path.join(CHART_DIR, f'{industry}_growth_compare.png')
    plt.savefig(growth_path, dpi=150, bbox_inches='tight')
    plt.close()
    chart_paths['growth'] = growth_path
    
    # نمودار 2: روند صنعت
    plt.figure(figsize=(12, 6))
    plt.plot(stats['year'], stats['revenue_growth'], 'b-o', label='رشد درآمد')
    plt.plot(stats['year'], stats['profit_margin'], 'g--s', label='حاشیه سود')
    plt.title(f'روند صنعت {industry}')
    plt.xlabel('سال')
    plt.ylabel('درصد (%)')
    plt.legend()
    plt.grid(True)
    
    trend_path = os.path.join(CHART_DIR, f'{industry}../output/_trend.png')
    plt.savefig(trend_path, dpi=150, bbox_inches='tight')
    plt.close()
    chart_paths['trend'] = trend_path
    
    return chart_paths

