import os
import logging
import re
import urllib.parse
import pandas as pd
import json
import charset_normalizer
import sys
from datetime import datetime
from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium import webdriver # Import webdriver for type hinting

# Adjust sys.path to ensure utils and configs can be imported
# Assuming a structure like:
# project_root/ (e.g., codal_scrapper)
# ├── src/
# │   ├── configs/
# │   ├── reports/
# │   │   └── quarterly_report.py (this file)
# │   └── utils/
# └── ...
current_file_dir = os.path.dirname(__file__)
# Corrected path: '..' takes us to 'reports/', '..', '..' takes us to 'src/'
# From 'src/', the project root ('codal_scrapper') is one level up.
# So, from 'quarterly_report.py', we need to go up three levels to reach 'codal_scrapper'.
# Re-evaluating the path:
# current_file_dir = '.../codal_scrapper/src/reports'
# os.path.join(current_file_dir, '..')  -> '.../codal_scrapper/src/'
# os.path.join(current_file_dir, '..', '..') -> '.../codal_scrapper/'  <-- THIS IS THE PROJECT ROOT
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..')) # Corrected path to reach 'codal_scrapper' root
sys.path.insert(0, project_root_path)

# Import utility functions from src.utils and src.configs
try:
    from src.utils.utils import setup_logging, setup_driver, get_page, save_debug_info, normalize_text, parse_number, persian_number, load_report_metadata, save_report_metadata
    from src.configs.config import CHROMEDRIVER_PATH
except ModuleNotFoundError as e:
    print(f"ERROR: ModuleNotFoundError: {e}")
    print("Please check your project structure and ensure 'utils' and 'configs' directories exist directly under 'src'.")
    print(f"Expected project root: {project_root_path}")
    print("Also, ensure that 'src/__init__.py', 'src/utils/__init__.py' and 'src/configs/__init__.py' exist.")
    raise # Re-raise the exception after printing debug info

# --- Constants and Mappings ---
# Key mappings for standardizing financial metric names extracted from reports.
KEY_MAPPINGS = {
    'درآمدهاي عملياتي': 'درآمد',
    'بهاى تمام شده درآمدهاي عملياتي': 'بهای تمام شده',
    'سود(زيان) ناخالص': 'سود ناخالص',
    'سود(زيان) عملياتى': 'سود عملیاتی',
    'سود(زيان) عمليات در حال تداوم قبل از ماليات': 'سود قبل از مالیات',
    'هزينه ماليات بر درآمد': 'مالیات',
    'سود(زيان) خالص': 'سود خالص',
    'سود (زيان) خالص هر سهم – ريال': 'سود هر سهم'
}

# List of financial columns to be included in the final DataFrame.
FINANCIAL_COLUMNS = [
    'درآمد', 'بهای تمام شده', 'سود عملیاتی', 'سود قبل از مالیات', 'سود خالص', 'سود هر سهم'
]

# List of important labels to look for when extracting data.
IMPORTANT_LABELS = list(KEY_MAPPINGS.keys())

# --- Helper Functions ---

def build_direct_url(symbol: str, page_number: int = 1) -> str:
    """
    Constructs a direct URL for searching quarterly reports on Codal.ir.

    Args:
        symbol (str): The stock symbol.
        page_number (int): The page number of the search results.

    Returns:
        str: The constructed URL.
    """
    encoded_symbol = urllib.parse.quote(symbol.encode('utf-8'))
    # Special handling for "فغدير"
    company_name = "آهن و فولاد غدیر ایرانیان" if symbol == "فغدير" else symbol
    encoded_name = urllib.parse.quote(company_name.encode('utf-8'))
    
    base_url = "https://codal.ir/ReportList.aspx?search"
    params = {
        "Symbol": encoded_symbol,
        "LetterCode": "ن-10", # Specific letter code for quarterly reports
        "LetterType": "-1",
        "AuditorRef": "-1",
        "PageNumber": str(page_number),
        "Audited": "",
        "NotAudited": "",
        "IsNotAudited": "false",
        "Childs": "false",
        "Mains": "true",
        "Publisher": "false",
        "CompanyState": "1",
        "ReportingType": "1000000",
        "name": encoded_name,
        "Category": "-1",
        "CompanyType": "1",
        "Consolidatable": "",
        "NotConsolidatable": "",
        "Name": encoded_name,
        "IndustryGroup": "27" # Specific industry group
    }
    url = base_url + "&" + "&".join(f"{key}={value}" for key, value in params.items())
    logging.info(f"Direct URL constructed (page {page_number}): {url}")
    return url

def extract_year_period_from_title(title: str) -> tuple[int | None, int | None]:
    """
    Extracts year and financial period (e.g., 3, 6, 9 months) from a report title.

    Args:
        title (str): The title of the report.

    Returns:
        tuple[int | None, int | None]: A tuple containing the year and period as integers,
                                       or (None, None) if not found or period is not 3, 6, or 9.
    """
    year_match = re.search(r'(\d{4})/(\d{2})/\d{2}', title)
    period_match = re.search(r'(\d)\s*ماهه', title)
    if year_match and period_match:
        year = int(year_match.group(1))
        period = int(period_match.group(1))
        if period in [3, 6, 9]: # Only consider 3, 6, or 9-month reports
            return year, period
    return None, None

def season_name(quarter: int) -> str:
    """
    Converts a quarter number (3, 6, 9 months) to its Persian season name.

    Args:
        quarter (int): The quarter number (e.g., 3 for spring, 6 for summer).

    Returns:
        str: The Persian season name or a generic "فصلX" if not mapped.
    """
    mapping = {3: 'بهار', 6: 'تابستان', 9: 'پاییز'}
    return mapping.get(quarter, f'فصل{quarter}')

def filter_latest_reports(reports: list[dict]) -> list[dict]:
    """
    Filters a list of reports to keep only the latest version for each unique
    year-period combination, prioritizing amended reports.
    Currently filters only for year 1403.

    Args:
        reports (list[dict]): A list of report dictionaries, each with 'title' and 'href'.

    Returns:
        list[dict]: A list of the latest unique reports.
    """
    report_dict = {}
    for report in reports:
        title = report['title']
        year, period = extract_year_period_from_title(title)
        # Current logic only processes reports for year 1403
        if year is None or period is None or year != 1403:
            continue
        
        key = (year, period)
        is_amended = '(اصلاحیه)' in title
        
        if key not in report_dict:
            report_dict[key] = report
        else:
            if is_amended and '(اصلاحیه)' not in report_dict[key]['title']:
                report_dict[key] = report
            elif not is_amended and '(اصلاحیه)' in report_dict[key]['title']:
                continue
            else:
                report_dict[key] = report
    return list(report_dict.values())

def extract_from_datasource(content: str, filepath: str) -> dict | None:
    """
    Extracts financial data from a JavaScript 'datasource' variable found in HTML content.

    Args:
        content (str): The HTML content as a string.
        filepath (str): The path to the HTML file (for logging purposes).

    Returns:
        dict | None: A dictionary of extracted financial metrics, or None if extraction fails.
    """
    soup = BeautifulSoup(content, 'html.parser')
    datasource = None
    # Find the script tag containing the 'datasource' variable
    for tag in soup.find_all("script"):
        if "var datasource = " in tag.text:
            try:
                # Extract the JSON string from the script tag
                raw_data = tag.text.split("var datasource = ")[1].split("};")[0] + "}"
                datasource = json.loads(raw_data)
                logging.debug(f"Datasource found and parsed for {os.path.basename(filepath)}.")
                break
            except Exception as e:
                logging.warning(f"Error parsing datasource JSON in {os.path.basename(filepath)}: {e}")
                return None
    
    if not datasource:
        logging.debug(f"No 'datasource' variable found in {os.path.basename(filepath)}.")
        return None
    
    # Navigate to the 'Income Statement' sheet within the datasource
    sheets = datasource.get("sheets", [])
    income_statement = next((s for s in sheets if s.get("title_En", "").strip().lower() == "income statement"), None)
    if not income_statement:
        logging.warning(f"Income Statement sheet not found in datasource for {os.path.basename(filepath)}.")
        return None
    
    result = {}
    for table in income_statement.get("tables", []):
        cells = table.get("cells", [])
        label_map = {}
        # Map row codes to labels for easier lookup
        for cell in cells:
            if cell.get("columnCode") == 1: # Assuming labels are in the first column
                label = cell.get("value")
                if label in IMPORTANT_LABELS:
                    label_map[cell['rowCode']] = label
        
        # Extract values for important financial labels
        for label in IMPORTANT_LABELS:
            label_row = next((row_code for row_code in label_map if label_map[row_code] == label), None)
            if label_row:
                for cell in cells:
                    if cell.get("columnCode") == 2 and cell.get("rowCode") == label_row: # Assuming values are in the second column
                        value = cell.get("value")
                        if value and value != "--":
                            parsed_value = parse_number(value)
                            mapped_key = KEY_MAPPINGS.get(label)
                            if mapped_key and mapped_key not in result: # Avoid overwriting if already found
                                # Skip 'درآمد' if it's related to 'other' or 'investment' income
                                if mapped_key == 'درآمد' and re.search(r'سایر\s*درآمدهای?\s*(?:عملیاتی|غیر)?|درآمد\s*سرمایه\s*گذاری', label, re.IGNORECASE):
                                    continue
                                # Skip 'درآمد' if it's negative (likely an error in extraction context)
                                if mapped_key == 'درآمد' and parsed_value < 0:
                                    continue
                                result[mapped_key] = parsed_value
                        break # Move to next label after finding value
    
    if not result:
        logging.warning(f"No financial data extracted from datasource for {os.path.basename(filepath)}.")
        return None
    result['from'] = 'Datasource' # Indicate source of extraction
    logging.info(f"Successfully extracted data from datasource for {os.path.basename(filepath)}.")
    return result

def extract_from_html_tables(content: str, filepath: str) -> dict | None:
    """
    Extracts financial data from standard HTML tables within the content.

    Args:
        content (str): The HTML content as a string.
        filepath (str): The path to the HTML file (for logging purposes).

    Returns:
        dict | None: A dictionary of extracted financial metrics, or None if extraction fails.
    """
    soup = BeautifulSoup(content, 'html.parser')
    tables = soup.find_all('table')
    if not tables:
        logging.debug(f"No tables found in HTML content for {os.path.basename(filepath)}.")
        return None
    
    result = {}
    for table in tables:
        rows = table.find_all('tr')
        for row in rows:
            cols = row.find_all(['td', 'th'])
            if len(cols) < 2:
                continue # Skip rows with insufficient columns
            
            # Extract text from cells, excluding hidden ones
            texts = [normalize_text(' '.join(col.find_all(text=True, recursive=True))) for col in cols if not col.get('hidden')]
            if len(texts) < 2:
                continue
            
            label = texts[0] # First column is usually the label
            # Find the first non-empty, non-dash, numeric-looking value in subsequent columns
            value = next((t for t in texts[1:] if normalize_text(t).replace(' ', '') and t != '--' and re.match(r'^[\d,\(\)-]+$', normalize_text(t).replace(',', ''))), None)
            
            if not value:
                continue
            
            mapped_key = KEY_MAPPINGS.get(label)
            if mapped_key:
                # Skip 'درآمد' if it's related to 'other' or 'investment' income
                if mapped_key == 'درآمد' and re.search(r'سایر\s*درآمدهای?\s*(?:عملیاتی|غیر)?|درآمد\s*سرمایه\s*گذاری', label, re.IGNORECASE):
                    continue
                
                parsed_value = parse_number(value)
                # Skip 'درآمد' if it's negative
                if mapped_key == 'درآمد' and parsed_value < 0:
                    continue
                
                result[mapped_key] = parsed_value
    
    if not result:
        logging.warning(f"No financial data extracted from HTML tables for {os.path.basename(filepath)}.")
        return None
    result['from'] = 'HTML' # Indicate source of extraction
    logging.info(f"Successfully extracted data from HTML tables for {os.path.basename(filepath)}.")
    return result

def extract_financial_data(filepath: str) -> dict | None:
    """
    Extracts financial data from a given HTML file.
    It first attempts to decode the file with multiple encodings,
    then tries to extract data from a JavaScript datasource, and finally
    falls back to parsing standard HTML tables.

    Args:
        filepath (str): The full path to the HTML file.

    Returns:
        dict | None: A dictionary containing standardized financial metrics
                     ('سال', 'فصل', 'درآمد', etc.) if successful, otherwise None.
    """
    logging.info(f"Processing file for financial data extraction: {os.path.basename(filepath)}")
    
    try:
        # Read file with multiple encoding attempts
        raw_data = None
        for enc in ['utf-8', 'utf-8-sig', 'windows-1256', 'latin1']:
            try:
                with open(filepath, 'rb') as f: # Read as binary to detect encoding
                    raw_data = f.read()
                break
            except IOError:
                continue
        
        if raw_data is None:
            logging.error(f"Failed to read file {filepath} with any encoding.")
            return None

        detected = charset_normalizer.detect(raw_data)
        encoding = detected['encoding'] or 'utf-8' # Use detected encoding or default to utf-8
        content = raw_data.decode(encoding)
    except Exception as e:
        logging.error(f"Error opening or decoding file {filepath}: {e}", exc_info=True)
        return None
    
    # Extract year from filename
    year_match = re.search(r'(\d{4})', os.path.basename(filepath))
    year = int(year_match.group(1)) if year_match else 0
    
    # Extract quarter from content (e.g., "3 ماهه", "6 ماهه", "9 ماهه")
    period_match = re.search(r'(\d)\s*ماهه', content)
    quarter_name = ''
    if period_match:
        period = int(period_match.group(1))
        quarter_name = season_name(period) # Map period to season name
    
    # Try extracting from datasource first, then from HTML tables
    extracted_data = extract_from_datasource(content, filepath) or extract_from_html_tables(content, filepath)
    
    if not extracted_data:
        logging.warning(f"No financial data extracted from {os.path.basename(filepath)} using any method.")
        return None
    
    # Standardize the result dictionary
    standardized_result = {
        'سال': year,
        'فصل': quarter_name,
        'درآمد': extracted_data.get('درآمد', 0),
        'بهای تمام شده': extracted_data.get('بهای تمام شده', 0),
        'سود ناخالص': extracted_data.get('سود ناخالص', 0),
        'سود عملیاتی': extracted_data.get('سود عملیاتی', 0),
        'سود قبل از مالیات': extracted_data.get('سود قبل از مالیات', 0),
        'مالیات': extracted_data.get('مالیات', 0),
        'سود خالص': extracted_data.get('سود خالص', 0),
        'سود هر سهم': extracted_data.get('سود هر سهم', 0)
    }
    logging.info(f"Standardized data for {os.path.basename(filepath)}: {standardized_result}")
    return standardized_result

def download_report_content(driver: webdriver.Chrome, url: str, output_path: str, report_title: str, output_dir: str) -> bool:
    """
    Downloads the HTML content of a quarterly report.
    Only downloads reports explicitly tagged as "اطلاعات و صورت‌های مالی میاندوره‌ای".

    Args:
        driver (webdriver.Chrome): The Selenium WebDriver instance.
        url (str): The URL of the report to download.
        output_path (str): The full path where the HTML content will be saved.
        report_title (str): The title of the report.
        output_dir (str): The base output directory for saving debug info.

    Returns:
        bool: True if the content was successfully downloaded and saved, False otherwise.
    """
    if "اطلاعات و صورت‌های مالی میاندوره‌ای" not in report_title:
        logging.info(f"Report '{report_title}' does not contain 'اطلاعات و صورت‌های مالی میاندوره‌ای', skipping download.")
        return False
    
    try:
        logging.info(f"Downloading report content from: {url}")
        get_page(driver, url) # Navigate to the report page
        
        # Wait for a table element to be present
        WebDriverWait(driver, 90).until(  # Increased wait time to 90 seconds
            EC.presence_of_element_located((By.CSS_SELECTOR, "table:not(:empty)"))
        )
        
        html_content = driver.execute_script("return document.documentElement.outerHTML")
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        logging.info(f"Report content saved: {output_path}")
        save_debug_info(driver, output_dir, f"report_{os.path.basename(output_path)}")
        return True
    except Exception as e:
        logging.error(f"Error downloading report content from {url}: {e}", exc_info=True)
        save_debug_info(driver, output_dir, f"error_report_{os.path.basename(output_path)}")
        return False

def scrape_quarterly_reports(
    symbol: str,
    output_dir: str,
    selected_columns: list[str],
    min_year: int = 1403,
    retries: int = 3,
    force_download: bool = False,
    driver_instance: webdriver.Chrome | None = None # Optional existing driver
) -> bool:
    """
    Scrapes and processes quarterly reports for a given stock symbol.
    Downloads HTML files, extracts financial data, and saves to an Excel file.
    Can use an existing WebDriver instance or create a new one.

    Args:
        symbol (str): The stock symbol.
        output_dir (str): The directory to save HTML files, logs, and Excel output.
        selected_columns (list[str]): List of financial columns to include in the output Excel.
        min_year (int): The minimum year for reports to consider.
        retries (int): Number of retries for page loading.
        force_download (bool): If True, redownloads all reports regardless of metadata.
        driver_instance (webdriver.Chrome | None): An optional, pre-initialized WebDriver instance.

    Returns:
        bool: True if reports were successfully scraped and processed, False otherwise.
    """
    setup_logging(os.path.join(output_dir, 'quarterly_scraper.log'))
    os.makedirs(output_dir, exist_ok=True)
    
    local_driver = None
    driver = driver_instance
    
    metadata = load_report_metadata(symbol, output_dir, 'quarterly')
    results = []

    for attempt in range(retries):
        try:
            if driver is None:
                local_driver = setup_driver(CHROMEDRIVER_PATH)
                driver = local_driver
                logging.info("Quarterly scraper created its own WebDriver instance.")
            else:
                logging.info("Quarterly scraper using provided WebDriver instance.")

            report_data = []
            # Quarterly reports are often on the first page
            direct_url = build_direct_url(symbol, 1)
            logging.info(f"Loading page: {direct_url}")
            get_page(driver, direct_url)
            save_debug_info(driver, output_dir, "page_1")
            
            WebDriverWait(driver, 90).until( # Increased wait time to 90 seconds
                EC.presence_of_element_located((By.XPATH, "//table//tr[td]"))
            )
            
            # JavaScript to extract report titles and links
            script = """
                let links = [];
                document.querySelectorAll('table tr td a.letter-title, table tr td a.letter-Estimate').forEach(link => {
                    let title = link.innerText.trim();
                    let href = link.href;
                    if (title && href && title.includes('اطلاعات و صورت‌های مالی میاندوره‌ای') && 
                        (title.includes('۳ ماهه') || title.includes('۶ ماهه') || title.includes('۹ ماهه'))) {
                        links.push({href: href, title: title});
                    }
                });
                return links;
            """
            page_links = driver.execute_script(script)
            
            # Filter links by minimum year
            filtered_links = [
                link for link in page_links
                if re.search(r'(\d{4})', link['title']) and
                int(re.search(r'(\d{4})', link['title']).group(1)) >= min_year
            ]
            report_data.extend(filtered_links)
            
            links_file_path = os.path.join(output_dir, "quarterly_report_links.txt")
            with open(links_file_path, 'w', encoding='utf-8') as f:
                for data in report_data:
                    f.write(f"Title: {data['title']} | Link: {data['href']}\n")
            
            # Filter for the latest unique reports
            report_data = filter_latest_reports(report_data)
            logging.info(f"Number of final reports after filtering: {len(report_data)}")
            
            # Determine which reports need to be downloaded vs. already exist
            reports_to_download = []
            existing_reports_for_processing = []
            
            for r in report_data:
                if force_download or r['href'] not in metadata or \
                   (datetime.now() - datetime.strptime(metadata[r['href']]['download_date'], '%Y-%m-%d %H:%M:%S')).days >= 30:
                    reports_to_download.append(r)
                else:
                    existing_reports_for_processing.append({
                        'href': r['href'],
                        'title': r['title'],
                        'file_path': metadata[r['href']]['file_path']
                    })

            logging.info(f"New reports to download: {len(reports_to_download)}, Existing reports to process: {len(existing_reports_for_processing)}")
            
            # --- Download new reports and extract data ---
            for idx, report in enumerate(reports_to_download):
                safe_title = re.sub(r'[^\w\s-]', '', report['title']).replace(' ', '_')
                report_html_path = os.path.join(output_dir, 'quarterly', f"quarterly_report_{idx+1}_{safe_title}.html")
                
                if download_report_content(driver, report['href'], report_html_path, report['title'], output_dir):
                    result = extract_financial_data(report_html_path)
                    if result:
                        results.append(result)
                        logging.info(f"Data extracted for '{report['title']}': {result}")
                    else:
                        logging.warning(f"Failed to extract data for '{report['title']}'.")
                    
                    metadata[report['href']] = {
                        'title': report['title'],
                        'file_path': report_html_path,
                        'download_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                else:
                    logging.warning(f"Failed to download content for '{report['title']}'.")
            
            # --- Process existing reports ---
            for report in existing_reports_for_processing:
                result = extract_financial_data(report['file_path'])
                if result:
                    results.append(result)
                    logging.info(f"Data extracted from existing report '{report['title']}': {result}")
                else:
                    logging.warning(f"Failed to extract data from existing report '{report['title']}'.")
            
            # Save updated metadata
            save_report_metadata(symbol, output_dir, metadata, 'quarterly')
            logging.debug(f"Metadata saved with {len(metadata)} records.")
            
            if not results:
                logging.error("No data extracted for any quarterly report.")
                return False
            
            # Create DataFrame and save to Excel
            df = pd.DataFrame(results)
            # Filter columns based on selected_columns and ensure 'سال' and 'فصل' are always included
            columns_to_include = ['سال', 'فصل'] + [col for col in selected_columns if col in df.columns]
            df = df[columns_to_include].sort_values(['سال', 'فصل'], ascending=[False, False]).reset_index(drop=True)
            
            logging.info(f"Number of rows before dropping duplicates: {len(df)}")
            # Drop duplicates based on 'سال' and 'فصل' to ensure unique quarterly entries
            df = df.drop_duplicates(subset=['سال', 'فصل'], keep='first')
            logging.info(f"Number of rows after dropping duplicates: {len(df)}")
            
            # Apply Persian number formatting to numeric columns
            for col in columns_to_include:
                if col not in ['سال', 'فصل']:
                    df[col] = df[col].apply(lambda x: persian_number(x) if pd.notnull(x) else '')
            
            output_path = os.path.join(output_dir, 'quarterly_financial_summary.xlsx')
            with pd.ExcelWriter(output_path, engine='xlsxwriter') as writer:
                df.to_excel(writer, sheet_name='Quarterly Financials', index=False)
                
                # Apply Excel formatting
                workbook = writer.book
                worksheet = writer.sheets['Quarterly Financials']
                font_name = 'B Nazanin'
                
                header_format = workbook.add_format({
                    'font_name': font_name, 'font_size': 14, 'bold': True, 'text_wrap': True,
                    'align': 'center', 'valign': 'vcenter', 'bg_color': '#4A90E2', 'border': 2, 'font_color': '#FFFFFF'
                })
                cell_format = workbook.add_format({
                    'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'bg_color': '#FFFFFF'
                })
                cell_alternate_format = workbook.add_format({
                    'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'bg_color': '#C8E6C9'
                })
                year_format = workbook.add_format({
                    'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '0', 'bg_color': '#FFFFFF'
                })
                year_alternate_format = workbook.add_format({
                    'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '0', 'bg_color': '#C8E6C9'
                })
                
                worksheet.right_to_left()
                worksheet.freeze_panes(1, 0)
                
                column_widths = {
                    'سال': 8, 'فصل': 10, 'درآمد': 18, 'بهای تمام شده': 18, 'سود عملیاتی': 18,
                    'سود قبل از مالیات': 18, 'سود خالص': 18, 'سود هر سهم': 10
                }
                for col_num, col_name in enumerate(df.columns):
                    worksheet.set_column(col_num, col_num, column_widths.get(col_name, 18))
                
                for row_num in range(len(df) + 1):
                    worksheet.set_row(row_num, 25)
                
                for col_num, col_name in enumerate(df.columns):
                    worksheet.write(0, col_num, col_name, header_format)
                
                for row_num in range(1, len(df) + 1):
                    is_even_row = (row_num % 2 == 0)
                    for col_num, col_name in enumerate(df.columns):
                        value = df.iloc[row_num - 1, col_num]
                        fmt = year_alternate_format if is_even_row and col_name in ['سال', 'فصل'] \
                              else year_format if col_name in ['سال', 'فصل'] \
                              else cell_alternate_format if is_even_row \
                              else cell_format
                        worksheet.write(row_num, col_num, value, fmt)
            
            logging.info(f"Excel file saved: {output_path}")
            return True
        
        except Exception as e:
            logging.error(f"Attempt {attempt + 1} failed: {e}", exc_info=True)
            save_debug_info(driver, output_dir, f"error_attempt_{attempt + 1}")
            if attempt < retries - 1:
                continue
            return False
        finally:
            if local_driver:
                local_driver.quit()
                logging.info("Quarterly scraper closed its own WebDriver instance.")

