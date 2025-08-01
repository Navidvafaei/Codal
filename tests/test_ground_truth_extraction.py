import os
import sys
import json
import pytest
import re
import sys, os; sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))); import extract_tapico_yearly

# Fixture: list all Excel files in ground_truth/clean/
@pytest.fixture
def excel_files():
    gt_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'ground_truth', 'clean'))
    print("Fixture 'excel_files' dir (abs):", gt_dir)
    files = [f for f in os.listdir(gt_dir) if f.endswith('.xlsx')]
    print("Fixture 'excel_files' found files:", files)
    return files

def _test_one_excel(excel_file):
    """Helper function (not a test) to test extraction for a single Excel file."""
    log_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'output', 'test_extraction_log.txt'))
    def log(msg):
         with open(log_path, 'a', encoding='utf-8') as f:
             f.write(msg + '\n')
    symbol = re.sub(r'سود و زیان\s+(\w+)\.xlsx', r'\1', excel_file).strip()
    # Read industry mapping (symbols_by_industry.txt) to determine the industry folder for symbol
    ind_mapping_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'configs', 'symbols_by_industry.txt'))
    ind_folder = None
    with open(ind_mapping_path, 'r', encoding='utf-8') as f:
         lines = f.readlines()
         current_industry = None
         symbols_in_industry = set()
         for line in lines:
             line = line.strip()
             if line.startswith('#'):
                 current_industry = line.lstrip('#').strip()
                 symbols_in_industry = set()
                 continue
             if current_industry:
                 # هر خط می‌تواند چند نماد داشته باشد
                 for sym in line.split():
                     symbols_in_industry.add(sym)
                 if symbol in symbols_in_industry:
                     ind_folder = current_industry
                     break
         # اگر پیدا نشد، ind_folder همان None می‌ماند
    if ind_folder is None:
         log(f"WARNING: Symbol {symbol} not found in industry mapping (file: {ind_mapping_path}). Skipping.")
         return False
    # Search for yearly dir inside the industry folder (e.g. ../codal_reportsoutputs/استخراج کانه‌های فلزی/reports_اپال/yearly)
    codal_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'codal_reportsoutputs'))
    yearly_dir = os.path.join(codal_root, ind_folder, f"reports_{symbol}", 'yearly')
    if not os.path.exists(yearly_dir):
         log(f"NO HTML DIR for {symbol} (expected: {yearly_dir} (industry folder: {ind_folder})")
         return False
    html_files = [ f for f in os.listdir(yearly_dir) if f.endswith('.html') ]
    if not html_files:
         log(f"NO HTML FILES for {symbol} in {yearly_dir} (industry folder: {ind_folder})")
         return False
    # Define paths for ground truth and extracted data
    gt_clean_file = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'ground_truth', 'clean', excel_file))
    if not os.path.exists(gt_clean_file):
         log(f"NO GROUND TRUTH FILE for {symbol} (expected: {gt_clean_file})")
         return False
    import extract_tapico_yearly
    old_gt, old_yd = extract_tapico_yearly.GT_CLEAN_FILE, extract_tapico_yearly.YEARLY_DIR
    extract_tapico_yearly.GT_CLEAN_FILE = gt_clean_file
    extract_tapico_yearly.YEARLY_DIR = yearly_dir
    gt_json = extract_tapico_yearly.extract_yearly_from_clean_excel()
    html_json = extract_tapico_yearly.extract_yearly_from_htmls()
    extract_tapico_yearly.GT_CLEAN_FILE, extract_tapico_yearly.YEARLY_DIR = old_gt, old_yd
    gt_by_year = {entry['year']: entry for entry in gt_json}
    html_by_year = {entry['year']: entry for entry in html_json}
    common_years = set(gt_by_year.keys()) & set(html_by_year.keys())
    if not common_years:
        log(f"NO COMMON YEARS for {symbol} (gt: {list(gt_by_year.keys())}, html: {list(html_by_year.keys())})")
        return False
    all_ok = True
    for year in common_years:
        gt_entry, html_entry = gt_by_year[year], html_by_year[year]
        for metric in ('revenue', 'net_profit', 'eps'):
            gt_val, html_val = gt_entry.get(metric, 0), html_entry.get(metric, 0)
            if gt_val is None or html_val is None:
                log(f"MISSING VALUE {symbol} {year} {metric}: gt={gt_val}, html={html_val}")
                all_ok = False
                continue
            try:
                gt_num = float(gt_val)
                html_num = float(html_val)
            except Exception as e:
                log(f"INVALID VALUE {symbol} {year} {metric}: gt={gt_val} ({type(gt_val)}), html={html_val} ({type(html_val)})")
                all_ok = False
                continue
            if abs(gt_num - html_num) > 1:
                log(f"MISMATCH {symbol} {year} {metric}: gt={gt_num}, html={html_num}")
                all_ok = False
    if all_ok:
        log(f"OK: {symbol} extraction matches ground truth.")
    return all_ok

def test_extraction_matches_ground_truth(excel_files):
    """Loop over all Excel files (from fixture) and run test_one_excel for each."""
    # Clear log file at start
    log_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'output', 'test_extraction_log.txt'))
    with open(log_path, 'w', encoding='utf-8') as f:
        f.write('')
    for excel_file in excel_files:
        _test_one_excel(excel_file) 