import sys
sys.stdout.reconfigure(encoding="utf-8")
import os
import pandas as pd
import logging

def persian_number(value):
    persian_digits = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
    try:
        return str(value).translate(persian_digits)
    except:
        return str(value)

def normalize_column_name(col):
    return col.replace('\u200c', '').strip()

def parse_number(value):
    if pd.isna(value) or value in ['', '--', '0', None]:
        return 0
    try:
        value = str(value).replace(',', '').replace('٬', '').strip()
        if '%' in value or '٪' in value:
            value = value.replace('%', '').replace('٪', '')
            return float(value) / 100
        return float(value)
    except (ValueError, TypeError):
        logging.warning(f"مقدار نامعتبر برای تبدیل به عدد: '{value}'")
        return 0

def merge_and_format_excel(base_dir, symbol, selected_columns):
    monthly_file = os.path.join(base_dir, "monthly", "../output/monthly_sales_summary.xlsx")
    quarterly_file = os.path.join(base_dir, "quarterly", "../output/quarterly../output/_financial_summary.xlsx")
    yearly_file = os.path.join(base_dir, "yearly", "../output/yearly../output/_financial_summary.xlsx")
    output_path = os.path.join(base_dir, f"{symbol}../output/_financial_summary.xlsx")

    try:
        df_yearly = pd.read_excel(yearly_file) if os.path.exists(yearly_file) else pd.DataFrame()
        df_monthly = pd.read_excel(monthly_file) if os.path.exists(monthly_file) else pd.DataFrame()
        df_quarterly = pd.read_excel(quarterly_file) if os.path.exists(quarterly_file) else pd.DataFrame()
    except Exception as e:
        logging.error(f"خطا در خواندن فایل‌ها: {e}")
        return None

    percent_columns = ['رشد درآمد (%)', 'هزینه تولید به فروش (%)', 'حاشیه سود خالص (%)', 'رشد دلاری (%)', 'رشد فروش ریالی (%)']
    text_columns = ['فصل', 'ماه', 'دوره', 'عنوان فصل', 'نام ماه']
    numeric_force_columns = ['درآمد', 'نرخ دلار', 'رشد دلاری (%)', 'رشد فروش ریالی (%)', 'میزان فروش دلاری', 'میزان فروش ماهانه']

    for df in [df_yearly, df_monthly, df_quarterly]:
        if not df.empty:
            df.columns = [normalize_column_name(c) for c in df.columns]
            if 'year' in [c.lower() for c in df.columns]:
                df.rename(columns={c: 'سال' for c in df.columns if c.lower() == 'year'}, inplace=True)
            for col in df.columns:
                if col not in text_columns:
                    df[col] = df[col].apply(parse_number)

    if not df_monthly.empty:
        columns_to_remove = ['جمع مبلغ فروش اصلاحشده', 'دوره']
        df_monthly = df_monthly.drop(columns=[col for col in columns_to_remove if col in df_monthly.columns])
            # حذف ماه‌های تکراری برای هر سال، فقط اولین مورد نگه داشته می‌شود
        if 'سال' in df_monthly.columns and 'ماه' in df_monthly.columns:
            df_monthly = df_monthly.drop_duplicates(subset=['سال', 'ماه'], keep='first')
        if 'جمع مبلغ فروش' in df_monthly.columns:
            df_monthly['میزان فروش ماهانه'] = 0
            for year in df_monthly['سال'].unique():
                df_year = df_monthly[df_monthly['سال'] == year].sort_values('ماه')
                prev_sales = 0
                for i, row in df_year.iterrows():
                    current_sales = row['جمع مبلغ فروش']
                    df_monthly.loc[row.name, 'میزان فروش ماهانه'] = max(current_sales - prev_sales, 0)
                    prev_sales = current_sales

        if 'میزان فروش دلاری' in df_monthly.columns:
            df_monthly.rename(columns={'میزان فروش دلاری': 'فروش دلاری (میلیون دلار)'}, inplace=True)

        df_monthly.sort_values(by=['سال', 'ماه'], ascending=[True, True], inplace=True)

    if not df_yearly.empty:
        df_yearly.sort_values(by=['سال'], ascending=True, inplace=True)

    with pd.ExcelWriter(output_path, engine='xlsxwriter') as writer:
        for df, name in zip([df_yearly, df_quarterly, df_monthly], ['Yearly', 'Quarterly', 'Monthly']):
            if not df.empty:
                df.to_excel(writer, sheet_name=name, index=False)
                workbook = writer.book
                worksheet = writer.sheets[name]
                worksheet.right_to_left()

                header_format = workbook.add_format({
                    'bold': True, 'align': 'center', 'valign': 'vcenter',
                    'bg_color': '#4472C4', 'font_color': 'white', 'border': 1
                })
                even_format = workbook.add_format({
                    'align': 'center', 'valign': 'vcenter', 'border': 1,
                    'bg_color': '#FFFFFF', 'num_format': '#,##0'
                })
                odd_format = workbook.add_format({
                    'align': 'center', 'valign': 'vcenter', 'border': 1,
                    'bg_color': '#D9EAD3', 'num_format': '#,##0'
                })
                percent_even_format = workbook.add_format({
                    'align': 'center', 'valign': 'vcenter', 'border': 1,
                    'bg_color': '#FFFFFF', 'num_format': '0.00%'
                })
                percent_odd_format = workbook.add_format({
                    'align': 'center', 'valign': 'vcenter', 'border': 1,
                    'bg_color': '#D9EAD3', 'num_format': '0.00%'
                })
                text_format = workbook.add_format({
                    'align': 'center', 'valign': 'vcenter', 'border': 1
                })

                for col_num, col_name in enumerate(df.columns):
                    worksheet.write(0, col_num, col_name, header_format)
                    worksheet.set_column(col_num, col_num, 20)

                for row_num, (_, row) in enumerate(df.iterrows(), start=1):
                    for col_num, col_name in enumerate(df.columns):
                        val = row[col_name]
                        is_even = (row_num % 2 == 0)

                        if col_name == 'ماه':
                            worksheet.write(row_num, col_num, persian_number(int(val)), text_format)
                        elif col_name in text_columns:
                            worksheet.write(row_num, col_num, persian_number(str(val)), text_format)
                        elif col_name in ['سال', 'سود هر سهم']:
                            worksheet.write(row_num, col_num, persian_number(int(val)), text_format)
                        elif col_name in percent_columns:
                            fmt = percent_even_format if is_even else percent_odd_format
                            if val > 1:
                                val = val / 100
                            worksheet.write(row_num, col_num, val, fmt)
                        elif col_name in numeric_force_columns:
                            fmt = even_format if is_even else odd_format
                            worksheet.write(row_num, col_num, val, fmt)
                        else:
                            fmt = even_format if is_even else odd_format
                            worksheet.write(row_num, col_num, persian_number(f"{val:,.0f}"), fmt)

                worksheet.write(len(df) + 2, 0, 'مبالغ به میلیون ریال-دلار است', text_format)

                # chart_start_row = max(len(df) + 5, 25)

                # if name == 'Monthly' and 'میزان فروش ماهانه' in df.columns:
                #     if df['میزان فروش ماهانه'].notna().sum() > 0:
                #         chart = workbook.add_chart({'type': 'column'})
                #         chart.add_series({
                #             'name': 'میزان فروش ماهانه',
                #             'categories': [name, 1, df.columns.get_loc('ماه'), len(df), df.columns.get_loc('ماه')],
                #             'values': [name, 1, df.columns.get_loc('میزان فروش ماهانه'), len(df), df.columns.get_loc('میزان فروش ماهانه')],
                #             'fill': {'color': '#4472C4'}
                #         })
                #         chart.set_title({'name': 'نمودار میزان فروش ماهانه'})
                #         chart.set_x_axis({'name': 'ماه'})
                #         chart.set_y_axis({'name': 'میزان فروش'})
                #         worksheet.insert_chart(f'B{chart_start_row}', chart)

                # if name == 'Yearly' and 'درآمد' in df.columns:
                #     if df['درآمد'].notna().sum() > 0:
                #         chart = workbook.add_chart({'type': 'line'})
                #         chart.add_series({
                #             'name': 'درآمد',
                #             'categories': [name, 1, df.columns.get_loc('سال'), len(df), df.columns.get_loc('سال')],
                #             'values': [name, 1, df.columns.get_loc('درآمد'), len(df), df.columns.get_loc('درآمد')],
                #             'line': {'color': 'green'}
                #         })
                #         chart.set_title({'name': 'نمودار درآمد سالانه'})
                #         chart.set_x_axis({'name': 'سال'})
                #         chart.set_y_axis({'name': 'درآمد'})
                #         worksheet.insert_chart(f'B{chart_start_row}', chart)

    return output_path