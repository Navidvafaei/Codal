import os
import logging
import re
import urllib.parse
import pandas as pd
import json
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
# │   │   └── monthly_report.py (this file)
# │   └── utils/
# └── ...
current_file_dir = os.path.dirname(__file__)
# Corrected path: '..' takes us to 'reports/', '..', '..' takes us to 'src/'
# From 'src/', the project root ('codal_scrapper') is one level up.
# So, from 'monthly_report.py', we need to go up three levels to reach 'codal_scrapper'.
# Re-evaluating the path:
# current_file_dir = '.../codal_scrapper/src/reports'
# os.path.join(current_file_dir, '..')  -> '.../codal_scrapper/src/'
# os.path.join(current_file_dir, '..', '..') -> '.../codal_scrapper/'  <-- THIS IS THE PROJECT ROOT
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..')) # Corrected path to reach 'codal_scrapper' root
sys.path.insert(0, project_root_path)

# Import utility functions from src.utils and src.configs
try:
    from src.utils.utils import setup_logging, setup_driver, get_page, save_debug_info, persian_number, load_report_metadata, save_report_metadata
    from src.configs.config import CHROMEDRIVER_PATH
except ModuleNotFoundError as e:
    print(f"ERROR: ModuleNotFoundError: {e}")
    print("Please check your project structure and ensure 'utils' and 'configs' directories exist directly under 'src'.")
    print(f"Expected project root: {project_root_path}")
    print("Also, ensure that 'src/__init__.py', 'src/utils/__init__.py' and 'src/configs/__init__.py' exist.")
    raise # Re-raise the exception after printing debug info

# --- Helper Functions ---

def build_direct_url(symbol: str, page_number: int = 1) -> str:
    """
    Constructs a direct URL for searching monthly reports on Codal.ir.

    Args:
        symbol (str): The stock symbol (e.g., "فسبزوار").
        page_number (int): The page number of the search results.

    Returns:
        str: The constructed URL.
    """
    encoded_symbol = urllib.parse.quote(symbol.encode('utf-8'))
    # Special handling for "فسبزوار" as its name might be different in URL params
    company_name = "پارس فولاد سبزوار" if symbol == "فسبزوار" else symbol
    encoded_name = urllib.parse.quote(company_name.encode('utf-8'))
    
    base_url = "https://codal.ir/ReportList.aspx?search"
    params = {
        "Symbol": encoded_symbol,
        "LetterType": "-1",
        "AuditorRef": "-1",
        "PageNumber": str(page_number),
        "Audited": "",
        "NotAudited": "false",
        "IsNotAudited": "false",
        "Childs": "false",
        "Mains": "true",
        "Publisher": "false",
        "CompanyState": "0",
        "ReportingType": "1000000",
        "Length": "1",
        "Category": "-1",
        "CompanyType": "1",
        "Consolidatable": "",
        "NotConsolidatable": "",
        "name": encoded_name, # Redundant but present in original URL structure
        "Name": encoded_name, # Redundant but present in original URL structure
        "IndustryGroup": "27" # Specific industry group, might need to be dynamic
    }
    url = base_url + "&" + "&".join(f"{key}={value}" for key, value in params.items())
    logging.info(f"Direct URL constructed (page {page_number}): {url}")
    return url

def extract_year_month_from_title(title: str) -> tuple[int | None, int | None]:
    """
    Extracts year and month from a report title string (e.g., "گزارش فعالیت ماهانه 1403/01/31").

    Args:
        title (str): The title of the report.

    Returns:
        tuple[int | None, int | None]: A tuple containing the year and month as integers,
                                       or (None, None) if not found.
    """
    year_match = re.search(r'(\d{4})/(\d{2})/\d{2}', title)
    if year_match:
        year = int(year_match.group(1))
        month = int(year_match.group(2))
        return year, month
    return None, None

def filter_latest_reports(reports: list[dict], max_reports: int = 25) -> list[dict]:
    """
    Filters a list of reports to keep only the latest version for each unique
    year-month period, prioritizing amended reports.

    Args:
        reports (list[dict]): A list of report dictionaries, each with 'title' and 'href'.
        max_reports (int): The maximum number of latest reports to return.

    Returns:
        list[dict]: A sorted list of the latest unique reports.
    """
    report_dict = {}
    for report in reports:
        title = report['title']
        year, month = extract_year_month_from_title(title)
        if year is None or month is None:
            logging.warning(f"Report title without valid date: {title}. Skipping.")
            continue
        
        key = (year, month)
        is_amended = '(اصلاحیه)' in title # Check for amendment tag
        
        if key not in report_dict:
            report_dict[key] = report
        else:
            # If an existing report for this period is not amended, but the new one is, replace it
            if is_amended and '(اصلاحیه)' not in report_dict[key]['title']:
                report_dict[key] = report
            # If both are amended or both are not, keep the one that was found later (or first, depending on iteration)
            # The current logic implicitly favors the one found later if they are of the same amendment status.
            # For a more robust check, one might compare full titles or download dates if available.
            # Here, we keep the one already in dict if the new one is not an amendment and the existing one is.
            elif not is_amended and '(اصلاحیه)' in report_dict[key]['title']:
                continue # Keep the existing amended report
            else:
                report_dict[key] = report # Replace with the new one if status is same or new is amended

    # Sort reports by year and month in descending order (latest first)
    sorted_reports = sorted(
        report_dict.values(),
        key=lambda x: extract_year_month_from_title(x['title']) or (0,0), # Handle None case from extract_year_month_from_title
        reverse=True
    )
    logging.info(f"Number of filtered reports: {len(sorted_reports)}")
    return sorted_reports[:max_reports]

def download_report_content(driver: webdriver.Chrome, url: str, output_path: str, report_title: str, output_dir: str) -> bool:
    """
    Downloads the HTML content of a monthly report.
    Only downloads reports explicitly tagged as "گزارش فعالیت ماهانه".

    Args:
        driver (webdriver.Chrome): The Selenium WebDriver instance.
        url (str): The URL of the report to download.
        output_path (str): The full path where the HTML content will be saved.
        report_title (str): The title of the report.
        output_dir (str): The base output directory for saving debug info.

    Returns:
        bool: True if the content was successfully downloaded and saved, False otherwise.
    """
    if "گزارش فعالیت ماهانه" not in report_title:
        logging.info(f"Report '{report_title}' does not contain 'گزارش فعالیت ماهانه', skipping download.")
        return False
    
    try:
        logging.info(f"Downloading report content from: {url}")
        get_page(driver, url) # Navigate to the report page
        
        # Wait for a table element to be present (indicating page content has loaded)
        WebDriverWait(driver, 90).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "table:not(:empty)"))
        )
        
        html_content = driver.execute_script("return document.documentElement.outerHTML") # Get full HTML
        os.makedirs(os.path.dirname(output_path), exist_ok=True) # Ensure output directory exists
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        logging.info(f"Report content saved: {output_path}")
        save_debug_info(driver, output_dir, f"report_{os.path.basename(output_path)}") # Save debug info
        return True
    except Exception as e:
        logging.error(f"Error downloading report content from {url}: {e}", exc_info=True)
        save_debug_info(driver, output_dir, f"error_report_{os.path.basename(output_path)}")
        return False

def extract_sales_from_html(filepath: str) -> dict | None:
    """
    Extracts sales data from an HTML file, prioritizing JavaScript datasource
    structure and falling back to classic HTML table parsing.

    Args:
        filepath (str): The full path to the HTML file.

    Returns:
        dict | None: A dictionary containing 'سال' (year), 'ماه' (month), and
                     'جمع مبلغ فروش' (total sales amount) if successful, else None.
    """
    try:
        # Attempt to read the HTML file with multiple encodings for robustness
        html = None
        for enc in ['utf-8', 'utf-8-sig', 'latin1']:
            try:
                with open(filepath, 'r', encoding=enc) as f:
                    html = f.read()
                logging.info(f"File '{os.path.basename(filepath)}' read successfully with encoding {enc}")
                break
            except UnicodeDecodeError:
                continue # Try next encoding
        
        if html is None:
            logging.error(f"Unable to read file '{os.path.basename(filepath)}' with any encoding.")
            return None

        result = {'file': filepath}
        
        # --- Method 1: Check for JavaScript datasource ---
        if 'var datasource' in html:
            logging.info("JavaScript datasource structure detected.")
            match = re.search(r'var\s+datasource\s*=\s*(\{.*?\});', html, re.DOTALL)
            if match:
                try:
                    json_str = match.group(1).strip()
                    if json_str.startswith('\ufeff'): # Remove BOM if present
                        json_str = json_str[1:]
                    datasource = json.loads(json_str)
                    
                    # Extract date from datasource
                    date_str = datasource.get('periodEndToDate', '')
                    parts = date_str.split('/')
                    result['سال'] = int(parts[0]) if len(parts) >= 2 else 0
                    result['ماه'] = int(parts[1]) if len(parts) >= 2 else 0
                    logging.info(f"Extracted date from datasource: year={result['سال']}, month={result['ماه']}")
                    
                    # Extract sales amount from datasource cells
                    cells = datasource['sheets'][0]['tables'][0]['cells']
                    total_sales = None
                    total_row_code = None
                    
                    # Find the row containing "جمع" (Total)
                    for cell in cells:
                        if cell.get('value') == 'جمع' and cell.get('columnCode') == 1:
                            total_row_code = cell['rowCode']
                            logging.debug(f"Found total row with rowCode={total_row_code}")
                            break
                    
                    if total_row_code is not None:
                        sales_candidates = []
                        for c in cells:
                            # Look for values in the total row within specific columns (6 to 30)
                            if c['rowCode'] == total_row_code and c['columnCode'] in list(range(6, 31)):
                                try:
                                    if c.get('value') and isinstance(c['value'], (str, int, float)) and str(c['value']).strip():
                                        value = int(str(c['value']).replace(',', ''))
                                        if value > 0: # Only consider positive sales values
                                            sales_candidates.append((value, c['columnCode']))
                                            logging.debug(f"Sales value candidate found at columnCode={c['columnCode']}: {value}")
                                except (ValueError, TypeError) as e:
                                    logging.warning(f"Error converting value to number at columnCode={c['columnCode']}: {e}, value: '{c.get('value')}'")
                                    continue
                        
                        if sales_candidates:
                            # Select the maximum sales amount found
                            total_sales = max(sales_candidates, key=lambda x: x[0])[0]
                            logging.info(f"Highest sales amount selected from datasource: {total_sales}")
                        else:
                            logging.warning("No valid numeric sales values found in datasource columns 6 to 30.")
                    
                    if total_sales is not None:
                        result['جمع مبلغ فروش'] = total_sales
                        # Return if both year and month are successfully extracted
                        if result['سال'] and result['ماه']:
                            return result
                except (json.JSONDecodeError, KeyError, IndexError) as e:
                    logging.warning(f"Error parsing or accessing datasource structure: {e}")
            else:
                logging.warning("Datasource object regex match not found.")

        # --- Method 2: Fallback to classic HTML table structure ---
        logging.info("Falling back to classic HTML table structure parsing.")
        soup = BeautifulSoup(html, 'html.parser')
        
        # Extract year and month from filename if not already found
        if not result.get('سال'):
            year_match = re.search(r'(\d{4})', filepath)
            result['سال'] = int(year_match.group(1)) if year_match else 0
        if not result.get('ماه'):
            month_patterns = {
                'فروردین': 1, 'اردیبهشت': 2, 'خرداد': 3, 'تیر': 4, 'مرداد': 5, 'شهریور': 6,
                'مهر': 7, 'آبان': 8, 'آذر': 9, 'دی': 10, 'بهمن': 11, 'اسفند': 12
            }
            result['ماه'] = next((mnum for mname, mnum in month_patterns.items() if mname in filepath), 0)
        logging.info(f"Extracted date from filename (fallback): year={result['سال']}, month={result['ماه']}")
        
        # Find the main table containing financial data
        table = soup.find('table', {'id': '3194'}) or soup.find('table', class_='rayanDynamicStatement')
        if not table:
            # If specific tables not found, try to find any table containing "جمع"
            tables = soup.find_all('table')
            table = next((t for t in tables if t.find('td', string=re.compile('جمع'))), None)
            if not table:
                logging.warning("No suitable table found for sales data extraction.")
                return None
        
        rows = table.find_all('tr')
        # Find the "جمع" (Total) row, usually the last row or one containing "جمع" in the first cell
        total_row = next((row for row in rows[::-1] if row.find_all('td') and 'جمع' in row.find_all('td')[0].text.strip()), None)
        if not total_row:
            logging.warning("Total row ('جمع') not found in HTML table.")
            return None
        
        cells = total_row.find_all('td')
        # Iterate cells in reverse to find the last numeric value (likely the total sales)
        for c in cells[::-1]:
            text = c.text.strip().replace(',', '')
            try:
                # Extract only digits and convert to int
                value = int(''.join(ch for ch in text if ch.isdigit() or ch == '-')) # Allow minus for negative numbers
                if value >= 0: # Only consider non-negative sales amounts
                    result['جمع مبلغ فروش'] = value
                    logging.info(f"Extracted sales amount from HTML table: {value}")
                    if result['سال'] and result['ماه']:
                        return result
            except ValueError:
                continue # Skip non-numeric cells
        
        logging.warning("Sales amount not found in HTML table.")
        return None
    except Exception as e:
        logging.error(f"Unexpected error in extract_sales_from_html for '{os.path.basename(filepath)}': {e}", exc_info=True)
        return None

def scrape_monthly_reports(
    symbol: str,
    output_dir: str,
    min_year: int = 1390,
    retries: int = 3,
    force_download: bool = False,
    driver_instance: webdriver.Chrome | None = None # Optional existing driver
) -> bool:
    """
    Scrapes and processes monthly reports for a given stock symbol.
    Downloads HTML files, extracts sales data, and saves to an Excel file.
    Can use an existing WebDriver instance or create a new one.

    Args:
        symbol (str): The stock symbol.
        output_dir (str): The directory to save HTML files, logs, and Excel output.
        min_year (int): The minimum year for reports to consider.
        retries (int): Number of retries for page loading.
        force_download (bool): If True, redownloads all reports regardless of metadata.
        driver_instance (webdriver.Chrome | None): An optional, pre-initialized WebDriver instance.

    Returns:
        bool: True if reports were successfully scraped and processed, False otherwise.
    """
    # Setup logging for this specific scraping operation
    setup_logging(os.path.join(output_dir, 'monthly_scraper.log'))
    os.makedirs(output_dir, exist_ok=True)
    
    local_driver = None # To keep track if this function created the driver
    driver = driver_instance
    
    metadata = load_report_metadata(symbol, output_dir, 'monthly')
    results = []

    for attempt in range(retries):
        try:
            if driver is None: # If no driver instance was passed, create one
                local_driver = setup_driver(CHROMEDRIVER_PATH)
                driver = local_driver
                logging.info("Monthly scraper created its own WebDriver instance.")
            else:
                logging.info("Monthly scraper using provided WebDriver instance.")

            report_data = []
            # Iterate through a few pages to find reports
            for page_number in range(1, 3): # Limiting to first 2 pages for efficiency
                direct_url = build_direct_url(symbol, page_number)
                logging.info(f"Loading page {page_number}: {direct_url}")
                get_page(driver, direct_url) # Navigate to the page
                save_debug_info(driver, output_dir, f"page_{page_number}") # Save debug info

                # Wait for the table containing report links to be present
                WebDriverWait(driver, 90).until(
                    EC.presence_of_element_located((By.XPATH, "//table//tr[td]"))
                )
                
                # JavaScript to extract report titles and links
                script = """
                    let links = [];
                    document.querySelectorAll('table tr td a').forEach(link => {
                        let title = link.innerText.trim();
                        let href = link.href;
                        if (title && href && title.includes('گزارش فعالیت ماهانه')) {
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
                logging.info(f"Extracted {len(filtered_links)} links from page {page_number}.")
            
            logging.info(f"Total collected links: {len(report_data)}")
            
            # Save all collected links to a text file for reference
            links_file_path = os.path.join(output_dir, "monthly_report_links.txt")
            with open(links_file_path, 'w', encoding='utf-8') as f:
                for data in report_data:
                    f.write(f"Title: {data['title']} | Link: {data['href']}\n")
            
            # Filter for the latest unique reports (handling amendments)
            report_data = filter_latest_reports(report_data, max_reports=25)
            logging.info(f"Number of final reports after filtering: {len(report_data)}")

            # Determine which reports need to be downloaded vs. already exist
            reports_to_download = []
            existing_reports_for_processing = []
            
            for r in report_data:
                if force_download or r['href'] not in metadata or \
                   (datetime.now() - datetime.strptime(metadata[r['href']]['download_date'], '%Y-%m-%d %H:%M:%S')).days >= 30:
                    # If force_download, or not in metadata, or older than 30 days
                    reports_to_download.append(r)
                else:
                    # Report exists and is recent, add to existing for processing
                    existing_reports_for_processing.append({
                        'href': r['href'],
                        'title': r['title'],
                        'file_path': metadata[r['href']]['file_path']
                    })

            logging.info(f"New reports to download: {len(reports_to_download)}, Existing reports to process: {len(existing_reports_for_processing)}")
            
            # --- Download new reports and extract data ---
            for idx, report in enumerate(reports_to_download):
                # Create a safe filename from the report title
                safe_title = re.sub(r'[^\w\s-]', '', report['title']).replace(' ', '_')
                report_html_path = os.path.join(output_dir, 'monthly', f"monthly_report_{idx+1}_{safe_title}.html")
                
                if download_report_content(driver, report['href'], report_html_path, report['title'], output_dir):
                    result = extract_sales_from_html(report_html_path)
                    if result:
                        results.append(result)
                        logging.info(f"Data extracted for '{report['title']}': {result}")
                    else:
                        logging.warning(f"Failed to extract data for '{report['title']}'.")
                    
                    # Update metadata for the downloaded report
                    metadata[report['href']] = {
                        'title': report['title'],
                        'file_path': report_html_path,
                        'download_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                else:
                    logging.warning(f"Failed to download content for '{report['title']}'.")

            # --- Process existing reports ---
            for report in existing_reports_for_processing:
                result = extract_sales_from_html(report['file_path'])
                if result:
                    results.append(result)
                    logging.info(f"Data extracted from existing report '{report['title']}': {result}")
                else:
                    logging.warning(f"Failed to extract data from existing report '{report['title']}'.")
            
            # Save updated metadata
            save_report_metadata(symbol, output_dir, metadata, 'monthly')
            logging.debug(f"Metadata saved with {len(metadata)} records.")

            if not results:
                logging.error("No data extracted for any monthly report.")
                return False
            
            # Create DataFrame and save to Excel
            df = pd.DataFrame(results)
            # Select and sort columns
            df = df[['سال', 'ماه', 'جمع مبلغ فروش']].sort_values(['سال', 'ماه'], ascending=[False, False]).reset_index(drop=True)
            # Apply Persian number formatting to the sales amount
            df['جمع مبلغ فروش'] = df['جمع مبلغ فروش'].apply(persian_number)
            
            output_path = os.path.join(output_dir, 'monthly_sales_summary.xlsx')
            with pd.ExcelWriter(output_path, engine='xlsxwriter') as writer:
                df.to_excel(writer, sheet_name='Monthly Sales', index=False)
                
                # Apply Excel formatting
                workbook = writer.book
                worksheet = writer.sheets['Monthly Sales']
                font_name = 'B Nazanin' # Persian font
                
                # Define cell formats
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
                
                worksheet.right_to_left() # Set sheet direction
                worksheet.freeze_panes(1, 0) # Freeze header row
                
                # Set column widths
                column_widths = {'سال': 8, 'ماه': 8, 'جمع مبلغ فروش': 18}
                for col_num, col_name in enumerate(df.columns):
                    worksheet.set_column(col_num, col_num, column_widths.get(col_name, 18))
                
                # Set row heights
                for row_num in range(len(df) + 1):
                    worksheet.set_row(row_num, 25)
                
                # Write headers
                for col_num, col_name in enumerate(df.columns):
                    worksheet.write(0, col_num, col_name, header_format)
                
                # Write data rows with alternating formats
                for row_num in range(1, len(df) + 1):
                    is_even_row = (row_num % 2 == 0)
                    for col_num, col_name in enumerate(df.columns):
                        value = df.iloc[row_num - 1, col_num]
                        # Apply specific format based on column name and row parity
                        fmt = year_alternate_format if is_even_row and col_name in ['سال', 'ماه'] \
                              else year_format if col_name in ['سال', 'ماه'] \
                              else cell_alternate_format if is_even_row \
                              else cell_format
                        worksheet.write(row_num, col_num, value, fmt)
            
            logging.info(f"Excel file saved: {output_path}")
            return True # Indicate success
        
        except Exception as e:
            logging.error(f"Attempt {attempt + 1} failed: {e}", exc_info=True)
            save_debug_info(driver, output_dir, f"error_attempt_{attempt + 1}")
            if attempt < retries - 1:
                # If it's not the last attempt, continue to next retry
                continue
            return False # All retries failed
        finally:
            # Only quit the driver if this function created it
            if local_driver:
                local_driver.quit()
                logging.info("Monthly scraper closed its own WebDriver instance.")

