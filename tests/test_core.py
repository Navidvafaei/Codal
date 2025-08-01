# from flask import Flask, request, jsonify, send_file
# from pathlib import Path
# import os
# from test2 import group_analysis
# from main_processing_file import main  # فایل پردازش اصلی خودت



# app = Flask(__name__)

# # تنظیمات مسیرها
# BASE_DIR = Path(__file__).parent
# OUTPUT_DIR = BASE_DIR / 'output'
# CHARTS_DIR = BASE_DIR / 'charts'
# OUTPUT_EXCEL = OUTPUT_DIR / '../output/financial_report_professional.xlsx'

# # ایجاد دایرکتوری‌های مورد نیاز
# OUTPUT_DIR.mkdir(exist_ok=True)
# CHARTS_DIR.mkdir(exist_ok=True)

# @app.route('/process', methods=['POST'])
# def process():
#     """پردازش درخواست و تولید گزارش"""
#     data = request.get_json()
#     symbol = data.get('symbol', '').strip().upper()
#     analysis_type = data.get('type', 'individual')

#     if not symbol:
#         return jsonify({'error': '❗ نماد ارسال نشده است.'}), 400

#     try:
#         # انتخاب تابع پردازش
#         if analysis_type == 'group':
#             summary_text, chart_paths = group_analysis(symbol)
#             chart_file = chart_paths.get('growth', '')
#         else:
#             summary_text, chart_paths = main(symbol)
#             chart_file = chart_paths.get('yearly', '')

#         # بررسی وجود فایل اکسل
#         excel_exists = os.path.exists(OUTPUT_EXCEL)
        
#         response = {
#             'summary_text': summary_text,
#             'chart_file': os.path.basename(chart_file) if chart_file else None,
#             'excel_file': OUTPUT_EXCEL.name if excel_exists else None
#         }

#         return jsonify(response), 200

#     except Exception as e:
#         app.logger.error(f"Error processing {symbol}: {str(e)}")
#         return jsonify({'error': f' خطای داخلی سرور: {str(e)}'}), 500

# @app.route('/chart/<filename>', methods=['GET'])
# def get_chart(filename):
#     """ارسال فایل نمودار"""
#     chart_path = CHARTS_DIR / filename
#     if not chart_path.exists():
#         return jsonify({'error': '❗ فایل نمودار پیدا نشد.'}), 404
#     return send_file(chart_path, mimetype='image/png')

# @app.route('/excel/<filename>', methods=['GET'])
# def get_excel(filename):
#     """ارسال فایل اکسل"""
#     excel_path = OUTPUT_DIR / filename
#     if not excel_path.exists():
#         return jsonify({'error': '❗ فایل اکسل پیدا نشد.'}), 404
#     return send_file(
#         excel_path,
#         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
#         as_attachment=True
#     )

# if __name__ == '__main__':
#     app.run(host='0.0.0.0', port=5000, threaded=True)

import streamlit as st
import os
import pandas as pd

st.title("Data Verification Dashboard")

folder = st.text_input(r"C:\Users\Administrator\Documents\codal_reportsoutputs\فلزات اساسی\reports_فغدیر:")

if folder and os.path.exists(folder):
    files = [f for f in os.listdir(folder) if f.endswith(".csv") or f.endswith(".xlsx")]
    st.write(f"Found {len(files)} data files.")

    selected_file = st.selectbox("Select a file to preview:", files)

    if selected_file:
        file_path = os.path.join(folder, selected_file)
        if selected_file.endswith(".csv"):
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)

        st.write(f"Preview of {selected_file}:")
        st.dataframe(df.head(20))

        st.write(f"Number of rows: {len(df)}")
else:
    st.write("Please enter a valid folder path.")


