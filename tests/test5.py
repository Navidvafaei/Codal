import sqlite3
import pandas as pd
import os
import matplotlib.pyplot as plt
import plotly.express as px


DB_PATH = r'C:\Users\Administrator\Documents\codal_scrapper\src\db\financial_data4.db'
OUTPUT_CSV = 'data_quality_report.csv'
OUTPUT_CSV_WITH_INDUSTRY = 'data_quality_with_industry.csv'
OUTPUT_PLOT = 'industry_issues_plot.png'

def check_database_integrity():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute('PRAGMA integrity_check')
        result = cursor.fetchone()
        conn.close()
        return result[0] == 'ok', result[0]
    except sqlite3.Error as e:
        return False, str(e)

def get_unique_symbols():
    conn = sqlite3.connect(DB_PATH)
    query = "SELECT DISTINCT symbol FROM reports"
    symbols = pd.read_sql_query(query, conn)['symbol'].tolist()
    conn.close()
    return symbols

def fetch_all_data(symbol):
    conn = sqlite3.connect(DB_PATH)
    query = """
    SELECT symbol, industry, year, quarter, month, revenue, cost, net_profit, sales_amount
    FROM reports
    WHERE symbol = ?
    ORDER BY year, quarter, month
    """
    df = pd.read_sql_query(query, conn, params=(symbol,))
    conn.close()
    return df

# def validate_yearly_data(df_yearly, symbol):
#     issues = []
#     if df_yearly.empty:
#         issues.append((symbol, None, "هیچ داده سالانه‌ای یافت نشد"))
#         return issues

#     for col in ['revenue', 'cost', 'net_profit']:
#         df_yearly[col] = pd.to_numeric(df_yearly[col], errors='coerce')

#     num_missing_revenue = df_yearly['revenue'].isna().sum() + (df_yearly['revenue'] < 0).sum()
#     num_missing_cost = df_yearly['cost'].isna().sum() + (df_yearly['cost'] < 0).sum()
#     if num_missing_revenue > 5 or num_missing_cost > 5:
#         issues.append((symbol, None, f"مشکل کیفیت داده: {num_missing_revenue} ورودی نامعتبر درآمد، {num_missing_cost} ورودی نامعتبر هزینه"))
#         return issues

#     for _, row in df_yearly.iterrows():
#         year = row['year']
#         revenue = row['revenue']
#         cost = row['cost']
#         net_profit = row['net_profit']

#         if pd.isna(revenue) or revenue < 0:
#             issues.append((symbol, year, f"درآمد نامعتبر ({revenue})"))
#         if pd.isna(cost) or cost < 0:
#             issues.append((symbol, year, f"هزینه نامعتبر ({cost})"))
#         if pd.isna(net_profit):
#             issues.append((symbol, year, "سود خالص غایب"))
#         if revenue > 0 and net_profit > revenue:
#             issues.append((symbol, year, f"سود خالص ({net_profit}) بیشتر از درآمد ({revenue}) است"))

#     df_yearly = df_yearly.sort_values('year')
#     df_yearly['revenue_growth'] = df_yearly['revenue'].pct_change() * 100
#     df_yearly['profit_growth'] = df_yearly['net_profit'].pct_change() * 100

#     for _, row in df_yearly.iterrows():
#         year = row['year']
#         rev_growth = row['revenue_growth']
#         prof_growth = row['profit_growth']

#         if pd.notna(rev_growth):
#             if rev_growth > 500:
#                 issues.append((symbol, year, f"رشد غیرمعمول درآمد ({rev_growth:.2f}%)"))
#             elif rev_growth < -100:
#                 issues.append((symbol, year, f"کاهش شدید درآمد ({rev_growth:.2f}%)"))
#         if pd.notna(prof_growth):
#             if prof_growth > 1000:
#                 issues.append((symbol, year, f"رشد غیرمعمول سود ({prof_growth:.2f}%)"))
#             elif prof_growth < -1000:
#                 issues.append((symbol, year, f"کاهش شدید سود ({prof_growth:.2f}%)"))

#     return issues
def validate_yearly_data(df_yearly, symbol):
    issues = []
    if df_yearly.empty:
        issues.append((symbol, None, "هیچ داده سالانه‌ای یافت نشد"))
        return issues

    for col in ['revenue', 'cost', 'net_profit']:
        df_yearly[col] = pd.to_numeric(df_yearly[col], errors='coerce')

    num_missing_revenue = df_yearly['revenue'].isna().sum() + (df_yearly['revenue'] < 0).sum()
    num_missing_cost = df_yearly['cost'].isna().sum()
    if num_missing_revenue > 5 or num_missing_cost > 5:
        issues.append((symbol, None, f"مشکل کیفیت داده: {num_missing_revenue} ورودی نامعتبر درآمد، {num_missing_cost} ورودی نامعتبر هزینه"))

    for _, row in df_yearly.iterrows():
        year = row['year']
        revenue = row['revenue']
        cost = row['cost']
        net_profit = row['net_profit']

        if pd.isna(revenue) or revenue < 0:
            issues.append((symbol, year, f"درآمد نامعتبر ({revenue})"))
        if pd.isna(cost):  # فقط بررسی غیربودن مقدار، نه منفی بودن
            issues.append((symbol, year, "هزینه غایب"))
        if pd.isna(net_profit):
            issues.append((symbol, year, "سود خالص غایب"))
        if revenue > 0 and net_profit > revenue:
            issues.append((symbol, year, f"سود خالص ({net_profit}) بیشتر از درآمد ({revenue}) است"))

    df_yearly = df_yearly.sort_values('year')
    df_yearly['revenue_growth'] = df_yearly['revenue'].pct_change() * 100
    df_yearly['profit_growth'] = df_yearly['net_profit'].pct_change() * 100

    for _, row in df_yearly.iterrows():
        year = row['year']
        rev_growth = row['revenue_growth']
        prof_growth = row['profit_growth']

        if pd.notna(rev_growth):
            if rev_growth > 500:
                issues.append((symbol, year, f"رشد غیرمعمول درآمد ({rev_growth:.2f}%)"))
            elif rev_growth < -100:
                issues.append((symbol, year, f"کاهش شدید درآمد ({rev_growth:.2f}%)"))
        if pd.notna(prof_growth):
            if prof_growth > 1000:
                issues.append((symbol, year, f"رشد غیرمعمول سود ({prof_growth:.2f}%)"))
            elif prof_growth < -1000:
                issues.append((symbol, year, f"کاهش شدید سود ({prof_growth:.2f}%)"))

    for col in ['revenue', 'cost', 'net_profit']:
        zero_count = (df_yearly[col] == 0).sum()
        if zero_count > 0:
            issues.append((symbol, None, f"{zero_count} مقدار صفر در ستون {col} وجود دارد"))

        if df_yearly[col].isna().sum() + zero_count == len(df_yearly):
            issues.append((symbol, None, f"ستون {col} تقریباً بی‌استفاده است (همه صفر یا NaN)"))

    return issues


# def validate_quarterly_data(df_quarterly, symbol):
#     issues = []
#     if df_quarterly.empty:
#         return issues

#     for col in ['revenue', 'cost', 'net_profit']:
#         df_quarterly[col] = pd.to_numeric(df_quarterly[col], errors='coerce')

#     for _, row in df_quarterly.iterrows():
#         year = row['year']
#         quarter = row['quarter']
#         revenue = row['revenue']
#         cost = row['cost']
#         net_profit = row['net_profit']

#         if pd.isna(revenue) or revenue < 0:
#             issues.append((symbol, year, f"فصل {quarter}: درآمد نامعتبر ({revenue})"))
#         if pd.isna(cost) or cost < 0:
#             issues.append((symbol, year, f"فصل {quarter}: هزینه نامعتبر ({cost})"))
#         if pd.isna(net_profit):
#             issues.append((symbol, year, f"فصل {quarter}: سود خالص غایب"))
#         if revenue > 0 and net_profit > revenue:
#             issues.append((symbol, year, f"فصل {quarter}: سود خالص ({net_profit}) بیشتر از درآمد ({revenue}) است"))

#     return issues

def validate_quarterly_data(df_quarterly, symbol):
    issues = []
    if df_quarterly.empty:
        return issues

    for col in ['revenue', 'cost', 'net_profit']:
        df_quarterly[col] = pd.to_numeric(df_quarterly[col], errors='coerce')

    for _, row in df_quarterly.iterrows():
        year = row['year']
        quarter = row['quarter']
        revenue = row['revenue']
        cost = row['cost']
        net_profit = row['net_profit']

        if pd.isna(revenue) or revenue < 0:
            issues.append((symbol, year, f"فصل {quarter}: درآمد نامعتبر ({revenue})"))
        if pd.isna(cost):
            issues.append((symbol, year, f"فصل {quarter}: هزینه غایب"))
        if pd.isna(net_profit):
            issues.append((symbol, year, f"فصل {quarter}: سود خالص غایب"))
        if revenue > 0 and net_profit > revenue:
            issues.append((symbol, year, f"فصل {quarter}: سود خالص ({net_profit}) بیشتر از درآمد ({revenue}) است"))

    df_quarterly = df_quarterly.sort_values(['year', 'quarter'])
    df_quarterly['revenue_growth'] = df_quarterly['revenue'].pct_change() * 100
    df_quarterly['profit_growth'] = df_quarterly['net_profit'].pct_change() * 100

    for _, row in df_quarterly.iterrows():
        year = row['year']
        quarter = row['quarter']
        rev_growth = row['revenue_growth']
        prof_growth = row['profit_growth']

        if pd.notna(rev_growth):
            if rev_growth > 500:
                issues.append((symbol, year, f"فصل {quarter}: رشد غیرمعمول درآمد ({rev_growth:.2f}%)"))
            elif rev_growth < -100:
                issues.append((symbol, year, f"فصل {quarter}: کاهش شدید درآمد ({rev_growth:.2f}%)"))
        if pd.notna(prof_growth):
            if prof_growth > 1000:
                issues.append((symbol, year, f"فصل {quarter}: رشد غیرمعمول سود ({prof_growth:.2f}%)"))
            elif prof_growth < -1000:
                issues.append((symbol, year, f"فصل {quarter}: کاهش شدید سود ({prof_growth:.2f}%)"))

    for col in ['revenue', 'cost', 'net_profit']:
        zero_count = (df_quarterly[col] == 0).sum()
        if zero_count > 0:
            issues.append((symbol, None, f"{zero_count} مقدار صفر در ستون {col} فصلی وجود دارد"))

        if df_quarterly[col].isna().sum() + zero_count == len(df_quarterly):
            issues.append((symbol, None, f"ستون {col} فصلی تقریباً بی‌استفاده است (همه صفر یا NaN)"))

    return issues


# def validate_monthly_data(df_monthly, symbol):
#     issues = []
#     if df_monthly.empty:
#         return issues

#     df_monthly['sales_amount'] = pd.to_numeric(df_monthly['sales_amount'], errors='coerce')

#     for _, row in df_monthly.iterrows():
#         year = row['year']
#         month = row['month']
#         sales_amount = row['sales_amount']

#         if pd.isna(sales_amount) or sales_amount < 0:
#             issues.append((symbol, year, f"ماه {month}: مقدار فروش نامعتبر ({sales_amount})"))

#     return issues

def validate_monthly_data(df_monthly, symbol):
    issues = []
    if df_monthly.empty:
        return issues

    df_monthly['sales_amount'] = pd.to_numeric(df_monthly['sales_amount'], errors='coerce')

    for _, row in df_monthly.iterrows():
        year = row['year']
        month = row['month']
        sales_amount = row['sales_amount']

        if pd.isna(sales_amount) or sales_amount < 0:
            issues.append((symbol, year, f"ماه {month}: مقدار فروش نامعتبر ({sales_amount})"))
        elif sales_amount == 0:
            issues.append((symbol, year, f"ماه {month}: مقدار فروش صفر"))

    zero_count = (df_monthly['sales_amount'] == 0).sum()
    all_zero_or_nan = df_monthly['sales_amount'].isna().sum() + zero_count == len(df_monthly)
    if all_zero_or_nan:
        issues.append((symbol, None, f"ستون sales_amount ماهانه تقریباً بی‌ارزش است (همه صفر یا NaN)"))

    return issues


def attach_industry_and_plot():
    """افزودن ستون صنعت به CSV و رسم نمودار با Plotly"""
    # 1. خواندن گزارش خطا
    df = pd.read_csv(OUTPUT_CSV)

    # 2. استخراج نماد ↔ صنعت از دیتابیس
    conn = sqlite3.connect(DB_PATH)
    industry_map = pd.read_sql_query("SELECT DISTINCT symbol, industry FROM reports", conn)
    conn.close()

    # 3. الحاق صنعت به گزارش
    df = pd.merge(df, industry_map, on='symbol', how='left')
    df.to_csv(OUTPUT_CSV_WITH_INDUSTRY, index=False, encoding='utf-8-sig')
    print(f"[✅] فایل نهایی با ستون صنعت ذخیره شد: {OUTPUT_CSV_WITH_INDUSTRY}")

    # 4. تحلیل تعداد خطا به تفکیک صنعت
    counts = df['industry'].value_counts().reset_index()
    counts.columns = ['industry', 'error_count']

    # 5. رسم نمودار با Plotly
    fig = px.bar(
        counts,
        x='industry',
        y='error_count',
        title='تعداد خطاها به تفکیک صنعت',
        labels={'industry': 'صنعت', 'error_count': 'تعداد خطاها'},
        text='error_count'
    )
    fig.update_traces(textposition='outside')
    fig.update_layout(xaxis_tickangle=-45)

    # 6. ذخیره و نمایش
    fig.write_image(OUTPUT_PLOT.replace('.png', '.svg'))  # یا .png
    fig.write_html("industry_issues_plot.html")
    fig.show()
    print(f"[📊] نمودار با Plotly ساخته و ذخیره شد (SVG + HTML)")


def main():
    is_valid, integrity_result = check_database_integrity()
    if not is_valid:
        print(f"مشکل یکپارچگی دیتابیس: {integrity_result}")
        return

    print("یکپارچگی دیتابیس تأیید شد. شروع اعتبارسنجی داده‌ها...")

    symbols = get_unique_symbols()
    total_symbols = len(symbols)
    all_issues = []

    for i, symbol in enumerate(symbols, 1):
        print(f"پردازش نماد {i}/{total_symbols}: {symbol}")
        df = fetch_all_data(symbol)

        df_yearly = df[(df['quarter'].isna()) & (df['month'].isna())]
        df_quarterly = df[(df['quarter'].notna()) & (df['month'].isna())]
        df_monthly = df[(df['month'].notna()) & (df['quarter'].isna())]

        yearly_issues = validate_yearly_data(df_yearly, symbol)
        quarterly_issues = validate_quarterly_data(df_quarterly, symbol)
        monthly_issues = validate_monthly_data(df_monthly, symbol)

        all_issues.extend(yearly_issues + quarterly_issues + monthly_issues)

    if all_issues:
        issues_df = pd.DataFrame(all_issues, columns=['symbol', 'year', 'issue'])
        issues_df.to_csv(OUTPUT_CSV, index=False, encoding='utf-8-sig')
        print(f"📄 فایل خطاها در {os.path.abspath(OUTPUT_CSV)} ذخیره شد")
        attach_industry_and_plot()
    else:
        print("هیچ مشکلی یافت نشد.")

if __name__ == "__main__":
    main()
