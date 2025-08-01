import os

# مسیر فولدر اصلی
folder_path = r'C:\Users\Administrator\Documents\codal_reportsoutputs'
# مسیر فایل خروجی
output_file = r'C:\Users\Administrator\Documents\codal_reportsoutputs\output.txt'

with open(output_file, 'w', encoding='utf-8') as f:
    for item in os.listdir(folder_path):
        item_path = os.path.join(folder_path, item)
        f.write(item + '\n')
        if os.path.isdir(item_path):
            for sub_item in os.listdir(item_path):
                sub_item_path = os.path.join(item_path, sub_item)
                f.write('    ' + sub_item + '\n')  # یک level پایین‌تر
                if os.path.isdir(sub_item_path):
                    for sub_sub_item in os.listdir(sub_item_path):
                        f.write('        ' + sub_sub_item + '\n')  # دو level پایین‌تر

print("تمام نام‌ها (شامل دو سطح پایین‌تر) در فایل output.txt ذخیره شد.")
