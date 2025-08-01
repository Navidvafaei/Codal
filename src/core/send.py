# from flask import Flask, request, jsonify, send_file
# import os
# from main_processing_file import main  # فایل پردازش اصلی خودت

# app = Flask(__name__)

# OUTPUT_FILE = r'C:\Users\Administrator\Documents\codal_scrapper\src\core\output\financial_report_professional.xlsx'

# @app.route('/process', methods=['POST'])
# def process():
#     data = request.get_json()
#     symbol = data.get('symbol')

#     if not symbol:
#         return jsonify({'error': '❗ نماد ارسال نشده است.'}), 400

#     try:
#         summary_text, chart_paths = main(symbol)

#         if not summary_text:
#             return jsonify({'error': '❗ خطا در پردازش داده‌ها.'}), 500

#         response = {'summary_text': summary_text}

#         # اضافه کردن نمودار اگر وجود داشت
#         if chart_paths.get('yearly'):
#             chart_file_name = os.path.basename(chart_paths['yearly'])
#             response['chart_file'] = chart_file_name

#         # فقط اگر گزارش موفقیت‌آمیز بود اکسل بفرست
#         if summary_text and not summary_text.startswith(''):
#             if os.path.exists(OUTPUT_FILE):
#                 response['excel_file'] = OUTPUT_FILE

#         return jsonify(response), 200

#     except Exception as e:
#         return jsonify({'error': f' خطای داخلی سرور: {str(e)}'}), 500

# @app.route('/chart/<filename>', methods=['GET'])
# def get_chart(filename):
#     chart_path = os.path.join('charts', filename)
#     if not os.path.exists(chart_path):
#         return jsonify({'error': '❗ فایل نمودار پیدا نشد.'}), 404

#     return send_file(chart_path, mimetype='image/png')

# @app.route('/excel/<filename>', methods=['GET'])
# def get_excel(filename):
#     excel_path = filename
#     if not os.path.exists(excel_path):
#         return jsonify({'error': '❗ فایل اکسل پیدا نشد.'}), 404

#     return send_file(excel_path, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# if __name__ == '__main__':
#     app.run(host='0.0.0.0', port=5000, threaded=True)
from flask import Flask, request, jsonify, send_file
import os
import time
from main_processing_file import main

app = Flask(__name__)

OUTPUT_DIR = r'C:\Users\Administrator\Documents\codal_scrapper\src\core\output'
CHART_DIR = r'C:\Users\Administrator\Documents\codal_scrapper\src\charts'

@app.route('/process', methods=['POST'])
def process():
    start_time = time.time()
    data = request.get_json()
    symbol = data.get('symbol')

    if not symbol:
        return jsonify({'error': '❗ نماد ارسال نشده است.'}), 400

    try:
        summary_text, chart_paths, output_filename = main(symbol)
        response = {}

        # ⬅️ همیشه summary_text بده حتی اگر هیچ فایل خروجی تولید نشد
        response['summary_text'] = summary_text

        # ⬅️ چارت فقط اگر مسیر و فایلش موجود بود
        if chart_paths.get('yearly'):
            chart_file_path = chart_paths['yearly']
            if os.path.exists(chart_file_path):
                response['chart_file'] = os.path.basename(chart_file_path)
                print(f"✅ نمودار ارسال می‌شود: {response['chart_file']}")
            else:
                print("⚠️ مسیر چارت داده شده ولی فایل موجود نیست.")

        # ⬅️ اکسل فقط اگر ساخته شده و بعد از start_time باشه
        if output_filename:
            output_path = os.path.join(OUTPUT_DIR, output_filename)
            if os.path.exists(output_path):
                last_modified = os.path.getmtime(output_path)
                if last_modified > start_time:
                    response['excel_file'] = output_filename
                    print(f"✅ فایل اکسل جدید: {output_filename}")
                else:
                    print("⚠️ فایل اکسل قدیمی است. ارسال نمی‌شود.")
            else:
                print("⚠️ فایل اکسل با نام داده‌شده پیدا نشد.")
        else:
            print("ℹ️ هیچ فایل اکسل تولید نشده است.")

        return jsonify(response), 200

    except Exception as e:
        print(f"❌ خطای واقعی در سرور: {e}")
        return jsonify({'error': f'❗ خطای داخلی سرور: {str(e)}'}), 500


@app.route('/chart/<filename>', methods=['GET'])
def get_chart(filename):
    chart_path = os.path.join(CHART_DIR, filename)
    if not os.path.exists(chart_path):
        return jsonify({'error': '❗ فایل نمودار پیدا نشد.'}), 404
    return send_file(chart_path, mimetype='image/png')


@app.route('/excel/<filename>', methods=['GET'])
def get_excel(filename):
    excel_path = os.path.join(OUTPUT_DIR, filename)
    if not os.path.exists(excel_path):
        return jsonify({'error': '❗ فایل اکسل پیدا نشد.'}), 404
    return send_file(excel_path, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)
