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
from selenium.webdriver.support.ui import Select
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium import webdriver # Import webdriver for type hinting

# Adjust sys.path to ensure utils and configs can be imported
# Assuming a structure like:
# project_root/ (e.g., codal_scrapper)
# ├── src/
# │   ├── configs/
# │   ├── reports/
# │   │   └── yearly_report.py (this file)
# │   └── utils/
# └── ...
current_file_dir = os.path.dirname(__file__)
# Corrected path: '..' takes us to 'reports/', '..', '..' takes us to 'src/'
# From 'src/', the project root ('codal_scrapper') is one level up.
# So, from 'yearly_report.py', we need to go up two levels to reach 'codal_scrapper'.
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..')) # Corrected path to reach 'codal_scrapper' root
sys.path.insert(0, project_root_path)

# Import utility functions from src.utils and src.configs
try:
    from src.utils.parsing import persian_to_english, normalize_number, normalize_label
    from src.utils.utils import parse_number, setup_logging, save_debug_info, load_report_metadata, save_report_metadata, setup_driver, persian_number
    from src.configs.config import CHROMEDRIVER_PATH, MIN_YEAR
except ModuleNotFoundError as e:
    print(f"ERROR: ModuleNotFoundError: {e}")
    print("Please check your project structure and ensure 'utils' and 'configs' directories exist directly under 'src'.")
    print(f"Expected project root: {project_root_path}")
    print("Also, ensure that 'src/__init__.py', 'src/utils/__init__.py' and 'src/configs/__init__.py' exist.")
    raise # Re-raise the exception after printing debug info

# --- Constants and Mappings ---
# Comprehensive list of important financial items to search for in reports.
# This list is inspired by the 'important_items' in extract_5_companies.py
# and expanded for yearly reports.
IMPORTANT_FINANCIAL_ITEMS = [
    # Revenue related
    'درآمد عملیاتی', 'جمع درآمدهای عملیاتی', 'فروش خالص', 'درآمد فروش',
    # Cost related
    'بهای تمام شده کالای فروش رفته',
    # Profit related
    'سود (زیان) ناخالص', 'سود (زیان) عملیاتی', 'سود (زیان) قبل از مالیات',
    'سود (زیان) خالص', 'سود (زیان) هر سهم', 'سود (زیان) پایه هر سهم',
    'سود انباشته', 'سود (زیان) جامع',
    # Other income/expense
    'درآمدهای غیرعملیاتی', 'هزینه‌های غیرعملیاتی', 'هزینه‌های مالی', 'درآمدهای مالی',
    'هزینه مالیات بر درآمد',
    # Balance Sheet related (if applicable for yearly income statement context)
    'جمع دارایی‌ها', 'جمع بدهی‌ها', 'سرمایه', 'جمع حقوق صاحبان سهام',
    # Specific profit breakdowns
    'سود (زیان) قبل از بهره و مالیات', 'سود (زیان) قبل از بهره',
    'سود (زیان) خالص قابل تخصیص', 'سود (زیان) خالص قابل تخصیص به صاحبان سهام اصلی',
    'سود (زیان) خالص قابل تخصیص به سهامداران اقلیت'
]

# Mapping of normalized Persian labels to standardized English keys for internal use.
# This helps in creating a consistent DataFrame structure.
# Note: The keys here should be standardized versions of the IMPORTANT_FINANCIAL_ITEMS
# or direct mappings if the item name itself is used as a key.
FINANCIAL_METRIC_MAPPINGS = {
    'درآمد عملیاتی': 'درآمد',
    'جمع درآمدهای عملیاتی': 'درآمد',
    'فروش خالص': 'درآمد',
    'درآمد فروش': 'درآمد',
    'بهای تمام شده کالای فروش رفته': 'بهای تمام شده',
    'سود (زیان) ناخالص': 'سود ناخالص',
    'سود (زیان) عملیاتی': 'سود عملیاتی',
    'سود (زیان) قبل از مالیات': 'سود قبل از مالیات',
    'سود (زیان) خالص': 'سود خالص',
    'سود (زیان) هر سهم': 'سود هر سهم',
    'سود (زیان) پایه هر سهم': 'سود هر سهم',
    'هزینه مالیات بر درآمد': 'مالیات',
    'جمع دارایی‌ها': 'جمع دارایی‌ها',
    'جمع بدهی‌ها': 'جمع بدهی‌ها',
    'سرمایه': 'سرمایه',
    'جمع حقوق صاحبان سهام': 'جمع حقوق صاحبان سهام',
    'سود انباشته': 'سود انباشته',
    'سود (زیان) جامع': 'سود جامع',
    'درآمدهای غیرعملیاتی': 'درآمدهای غیرعملیاتی',
    'هزینه‌های غیرعملیاتی': 'هزینه‌های غیرعملیاتی',
    'هزینه‌های مالی': 'هزینه‌های مالی',
    'درآمدهای مالی': 'درآمدهای مالی',
    'سود (زیان) قبل از بهره و مالیات': 'سود قبل از بهره و مالیات',
    'سود (زیان) قبل از بهره': 'سود قبل از بهره',
    'سود (زیان) خالص قابل تخصیص': 'سود خالص قابل تخصیص',
    'سود (زیان) خالص قابل تخصیص به صاحبان سهام اصلی': 'سود خالص قابل تخصیص به صاحبان سهام اصلی',
    'سود (زیان) خالص قابل تخصیص به سهامداران اقلیت': 'سود خالص قابل تخصیص به سهامداران اقلیت'
}


# --- Helper Functions ---

def build_direct_url(symbol: str, page_number: int = 1) -> str:
    """
    Constructs a direct URL for searching yearly reports on Codal.ir.

    Args:
        symbol (str): The stock symbol.
        page_number (int): The page number of the search results.

    Returns:
        str: The constructed URL.
    """
    encoded_symbol = urllib.parse.quote(symbol.encode('utf-8'))
    base_url = "https://codal.ir/ReportList.aspx?search"
    params = {
        "Symbol": encoded_symbol,
        "LetterCode": urllib.parse.quote("ن-10".encode('utf-8')), # Specific letter code for yearly reports
        "LetterType": "-1",
        "AuditorRef": "-1",
        "PageNumber": str(page_number),
        "Audited": "true", # Only audited reports
        "NotAudited": "false",
        "IsNotAudited": "false",
        "Childs": "false",
        "Mains": "true",
        "Publisher": "false",
        "CompanyState": "0",
        "ReportingType": "1000000",
        "Length": "12", # 12-month reports
        "Category": "-1",
        "CompanyType": "1",
        "Consolidatable": "",
        "NotConsolidatable": ""
    }
    url = base_url + "&" + "&".join(f"{key}={value}" for key, value in params.items())
    logging.info(f"Direct URL constructed (page {page_number}): {url}")
    return url

def extract_year_from_title(title: str) -> int | None:
    """
    Extracts the year from a report title string.

    Args:
        title (str): The title of the report.

    Returns:
        int | None: The extracted year as an integer, or None if not found.
    """
    year_match = re.search(r'(\d{4})', title)
    return int(year_match.group(1)) if year_match else None

def filter_latest_reports(reports: list[dict]) -> list[dict]:
    """
    Filters a list of reports to keep only the latest version for each unique year,
    prioritizing amended reports.

    Args:
        reports (list[dict]): A list of report dictionaries, each with 'title' and 'href'.

    Returns:
        list[dict]: A list of the latest unique reports.
    """
    report_dict = {}
    for report in reports:
        title = report['title']
        year = extract_year_from_title(title)
        if year is None:
            logging.debug(f"Year not found in title: {title}. Skipping.")
            continue
        
        key = year
        is_amended = 'اصلاحیه' in title or '(اصلاحیه)' in title # Check for amendment tags
        
        if key not in report_dict:
            report_dict[key] = report
            logging.debug(f"Report selected for year {year}: {title}")
        else:
            # If an existing report for this year is not amended, but the new one is, replace it
            if is_amended and ('اصلاحیه' not in report_dict[key]['title'] and '(اصلاحیه)' not in report_dict[key]['title']):
                report_dict[key] = report
                logging.debug(f"Replaced with amended report for year {year}: {title}")
            # If the existing report is amended and the new one is not, keep the existing
            elif not is_amended and ('اصلاحیه' in report_dict[key]['title'] or '(اصلاحیه)' in report_dict[key]['title']):
                logging.debug(f"Report '{title}' skipped because an amended version already exists.")
                continue
            # If both are same status, keep the one found later (implicitly newer or more relevant)
            else:
                report_dict[key] = report
                logging.debug(f"Replaced with newer report for year {year}: {title}")
    return list(report_dict.values())

def download_report_content(driver: webdriver.Chrome, url: str, output_path: str, report_title: str, output_dir: str) -> bool:
    """
    Downloads the HTML content of a yearly report.
    Includes logic to select the "صورت سود و زیان" (Income Statement) tab if available.

    Args:
        driver (webdriver.Chrome): The Selenium WebDriver instance.
        url (str): The URL of the report to download.
        output_path (str): The full path where the HTML content will be saved.
        report_title (str): The title of the report.
        output_dir (str): The base output directory for saving debug info.

    Returns:
        bool: True if the content was successfully downloaded and saved, False otherwise.
    """
    financial_keywords = [
        "صورت‌های مالی", "صورتهای مالی", "صورت مالی", "سالانه", "۱۲ ماهه", "12 ماهه",
        "سالیانه", "سود و زیان", "گزارش مالی", "صورت سود و زیان", "حسابرسی شده", "تلفیقی"
    ]
    # Check if the report title contains any financial keywords
    if not any(keyword in report_title for keyword in financial_keywords):
        logging.debug(f"Report '{report_title}' rejected due to no matching financial keywords.")
        return False
    
    try:
        logging.info(f"Downloading report content from: {url}")
        # Use the shared driver to navigate
        driver.get(url) 
        
        # Wait until the page is fully loaded
        WebDriverWait(driver, 90).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        logging.info("Report page loaded.")

        # Try to find and select the "Income Statement" tab from a dropdown
        dropdown = None
        try:
            # Wait for any dropdown element to be clickable
            dropdown = WebDriverWait(driver, 30).until(
                EC.element_to_be_clickable((By.XPATH, "//select[contains(@id, 'ddl')]"))
            )
            select = Select(dropdown)
            options = select.options
            logging.debug(f"Dropdown options found: {[opt.text for opt in options]}")
            
            # List of possible texts for Income Statement tab
            possible_texts = [
                "صورت سود و زیان", "صورت سود و زیان تلفیقی", "سود و زیان",
                "صورت سود زیان", "Income Statement"
            ]
            
            selected = False
            for text in possible_texts:
                try:
                    select.select_by_visible_text(text)
                    logging.info(f"Selected dropdown option: '{text}'.")
                    selected = True
                    break
                except NoSuchElementException:
                    continue # Try next text
            
            if not selected:
                logging.warning("Suitable option for Income Statement not found in dropdown, saving default content.")
        except TimeoutException:
            logging.warning("Dropdown not found, saving default content.")
        except Exception as e:
            logging.warning(f"Error interacting with dropdown: {e}, saving default content.")

        # Wait for the main financial statement table to be present
        WebDriverWait(driver, 90).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "table.rayanDynamicStatement:not(:empty)"))
        )
        logging.info("Financial statement table loaded.")

        html_content = driver.page_source # Get the full HTML of the page after interactions
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        logging.info(f"Report content saved: {output_path}")
        save_debug_info(driver, output_dir, f"report_{os.path.basename(output_path)}")
        return True
    except TimeoutException:
        logging.error(f"Timeout waiting for table to load on {url}.")
        save_debug_info(driver, output_dir, f"timeout_error_{os.path.basename(output_path)}")
        return False
    except Exception as e:
        logging.error(f"Error downloading report content from {url}: {e}", exc_info=True)
        save_debug_info(driver, output_dir, f"error_report_{os.path.basename(output_path)}")
        return False


def extract_from_html(filepath: str) -> dict | None:
    """
    Extracts financial data from a yearly HTML report file using an improved method.
    This method attempts to find data both in tables and directly in text by looking
    for siblings of important financial labels, similar to the logic in extract_5_companies.py.

    Args:
        filepath (str): The full path to the HTML file.

    Returns:
        dict | None: A dictionary containing extracted financial metrics
                     (e.g., 'سال', 'درآمد', 'بهای تمام شده', 'سود خالص', 'سود هر سهم')
                     if successful, otherwise None.
    """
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
        soup = BeautifulSoup(content, 'html.parser')
    except Exception as e:
        logging.error(f"Error opening or decoding file {filepath}: {e}", exc_info=True)
        return None
    
    # Extract year from filename
    year = extract_year_from_filename(os.path.basename(filepath))
    if not year:
        logging.warning(f"Could not extract year from filename: {os.path.basename(filepath)}.")
        return None
        
    logging.info(f"Processing file '{os.path.basename(filepath)}' for year {year}.")
    
    data = {'سال': year} # Initialize data with the year

    # --- Method 1: Search within HTML tables ---
    tables = soup.find_all('table')
    for table in tables:
        rows = table.find_all('tr')
        # Find the header row to determine column order for the target year
        header_row_cells = []
        for row_idx, row in enumerate(rows):
            cells = [cell.get_text(strip=True) for cell in row.find_all(['td', 'th'])]
            if any(re.search(r'(\d{4})', cell) for cell in cells): # Check for year pattern in header
                header_row_cells = cells
                break
        
        year_col_idx = None
        if header_row_cells:
            for i, cell_text in enumerate(header_row_cells):
                m = re.search(r'(\d{4})[\u0660-\u0669\u06F0-\u06F9]*', cell_text)
                if m:
                    cell_year = int(persian_to_english(m.group(1)))
                    if cell_year == year:
                        year_col_idx = i
                        break
        
        if year_col_idx is not None:
            for row in rows:
                cells = row.find_all(['td', 'th'])
                if len(cells) > year_col_idx:
                    label_text = normalize_label(cells[0].get_text(strip=True))
                    value_text = cells[year_col_idx].get_text(strip=True)
                    
                    # Try to map label to a standardized key and extract value
                    for item_label in IMPORTANT_FINANCIAL_ITEMS:
                        if item_label in label_text: # Simple substring match for now
                            mapped_key = FINANCIAL_METRIC_MAPPINGS.get(item_label)
                            if mapped_key and mapped_key not in data: # Avoid overwriting
                                parsed_value = normalize_number(value_text) # Use normalize_number for robustness
                                if parsed_value is not None:
                                    data[mapped_key] = parsed_value
                                    logging.debug(f"Table: Extracted '{item_label}' as '{mapped_key}': {parsed_value}")
                                break # Move to next item_label

    # --- Method 2: Search directly in text and find next sibling (similar to extract_5_companies.py) ---
    for item_label in IMPORTANT_FINANCIAL_ITEMS:
        # If the item is not yet found in tables, try text search
        mapped_key = FINANCIAL_METRIC_MAPPINGS.get(item_label)
        if mapped_key and mapped_key not in data:
            # Find all elements containing the item label
            elements = soup.find_all(string=re.compile(re.escape(item_label), re.IGNORECASE))
            if elements:
                for element in elements:
                    parent = element.parent
                    if parent:
                        # Look for the next sibling element that might contain the value
                        next_sibling = parent.find_next_sibling()
                        if next_sibling:
                            value_text = next_sibling.get_text(strip=True)
                            parsed_value = normalize_number(value_text)
                            if parsed_value is not None:
                                data[mapped_key] = parsed_value
                                logging.debug(f"Text/Sibling: Extracted '{item_label}' as '{mapped_key}': {parsed_value}")
                                break # Found, move to next item_label
                
    # Ensure all expected keys are present, even if with default 0
    final_result = {
        'سال': year,
        'درآمد': data.get('درآمد', 0),
        'بهای تمام شده': data.get('بهای تمام شده', 0),
        'سود ناخالص': data.get('سود ناخالص', 0),
        'سود عملیاتی': data.get('سود عملیاتی', 0),
        'سود قبل از مالیات': data.get('سود قبل از مالیات', 0),
        'مالیات': data.get('مالیات', 0),
        'سود خالص': data.get('سود خالص', 0),
        'سود هر سهم': data.get('سود هر سهم', 0)
        # Add other fields from IMPORTANT_FINANCIAL_ITEMS if they are consistently needed in the DataFrame
    }
    
    logging.info(f"Extracted data for {os.path.basename(filepath)}: {final_result}")
    return final_result

def extract_year_from_filename(filename: str) -> int | None:
    """
    Extracts the 4-digit Gregorian year from a filename,
    which might contain Persian year formats.

    Args:
        filename (str): The name of the file.

    Returns:
        int | None: The extracted year as an integer, or None if not found.
    """
    # Look for patterns like "منتهی_به_1402" or "سال_مالی_منتهی_به_1402"
    match = re.search(r"منتهی_به_([۰-۹0-9]+)", filename)
    if match:
        year_str = persian_to_english(match.group(1))
        # Ensure it's a 4-digit year, sometimes it might extract only 2 digits
        return int(year_str[:4])
    return None

def scrape_yearly_reports(
    symbol: str,
    output_dir: str,
    selected_columns: list[str],
    min_year: int = MIN_YEAR,
    retries: int = 3,
    force_download: bool = False,
    driver_instance: webdriver.Chrome | None = None # Optional existing driver
) -> bool:
    """
    Scrapes and processes yearly reports for a given stock symbol.
    Downloads HTML files, extracts financial data, calculates metrics,
    and saves to an Excel file. Can use an existing WebDriver instance or create a new one.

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
    setup_logging(os.path.join(output_dir, 'yearly_scraper.log'))
    logging.getLogger().setLevel(logging.DEBUG) # Set logger level to DEBUG for detailed logs
    os.makedirs(output_dir, exist_ok=True)
    
    local_driver = None
    driver = driver_instance
    
    metadata = load_report_metadata(symbol, output_dir, 'yearly')
    results = []

    # --- Process existing reports first if not forcing download ---
    if not force_download:
        existing_reports = [
            {'href': href, 'title': data['title'], 'file_path': data['file_path']}
            for href, data in metadata.items()
            if (datetime.now() - datetime.strptime(data['download_date'], '%Y-%m-%d %H:%M:%S')).days < 30 # Check if recent
        ]
        # Filter existing reports to only include the latest unique ones for processing
        valid_existing_reports = [
            r for r in filter_latest_reports(existing_reports)
            if extract_year_from_title(r['title']) and extract_year_from_title(r['title']) >= min_year
        ]
        logging.info(f"Number of recent and valid existing reports: {len(valid_existing_reports)}")
        
        if valid_existing_reports:
            logging.info("Processing data from existing reports without new link collection.")
            for report in valid_existing_reports:
                result = extract_from_html(report['file_path'])
                if result:
                    results.append(result)
                else:
                    logging.warning(f"Failed to extract data from existing file: {report['file_path']}")
            
            if results:
                save_report_metadata(symbol, output_dir, metadata, 'yearly')
                pass # Continue to the scraping block to ensure latest data or handle force_download
            else:
                logging.warning("No data extracted from existing files. Proceeding with new link collection.")
        else:
            logging.info("No recent existing reports found or valid. Proceeding with new link collection.")

    # --- Collect new reports (or re-collect if force_download or no existing results) ---
    if force_download or not results: # Only scrape if forced or no results from existing
        for attempt in range(retries):
            try:
                logging.info(f"Attempt {attempt + 1} for symbol: {symbol}")
                if driver is None: # If no driver instance was passed, create one
                    local_driver = setup_driver(CHROMEDRIVER_PATH)
                    driver = local_driver
                    logging.info("Yearly scraper created its own WebDriver instance.")
                else:
                    logging.info("Yearly scraper using provided WebDriver instance.")

                report_data = []
                page_number = 1
                max_pages = 10 # Limit the number of pages to scrape to avoid infinite loops
                links_file = os.path.join(output_dir, 'yearly_report_links.txt')
                
                with open(links_file, 'w', encoding='utf-8') as f:
                    f.write("Collected Report Links:\n\n")
                
                while page_number <= max_pages:
                    direct_url = build_direct_url(symbol, page_number)
                    # Use the shared driver to navigate
                    driver.get(direct_url)
                    save_debug_info(driver, output_dir, f"page_{page_number}_attempt_{attempt+1}")
                    
                    WebDriverWait(driver, 90).until(
                        EC.presence_of_element_located((By.XPATH, "//table"))
                    )
                    
                    # JavaScript to extract report titles and links from the 4th column
                    script = """
                        let links = [];
                        document.querySelectorAll('table tr td:nth-child(4) a').forEach(link => {
                            let title = link.innerText.trim();
                            let href = link.href;
                            links.push({href: href, title: title});
                        });
                        return links;
                    """
                    page_links = driver.execute_script(script)
                    logging.info(f"Raw links on page {page_number}: {len(page_links)}")
                    
                    # Filter links by minimum year
                    filtered_links = [
                        link for link in page_links
                        if extract_year_from_title(link['title']) and
                        extract_year_from_title(link['title']) >= min_year
                    ]
                    report_data.extend(filtered_links)
                    
                    with open(links_file, 'a', encoding='utf-8') as f:
                        f.write(f"\nPage {page_number}:\n")
                        for link in filtered_links:
                            f.write(f"Title: {link['title']}\nLink: {link['href']}\n\n")
                    
                    # Break if fewer than 10 links are found, indicating end of reports
                    if len(page_links) < 10:
                        logging.info(f"Fewer than 10 links ({len(page_links)}) found, stopping pagination.")
                        break
                    
                    # Attempt to go to the next page
                    try:
                        next_page_number = page_number + 1
                        next_button = None
                        # Various selectors for next page button/link
                        selectors = [
                            f"a.page-link[data-ng-href*='PageNumber={next_page_number}']",
                            "a.page-link[href*='PageNumber='][data-ng-click]",
                            "a.page-link[ng-click*='nextPage']",
                            "a[aria-label='Next']",
                            "a[title='صفحه بعد']",
                            "a[data-ng-bind='»']",
                            "li.page-item:not(.disabled) a.page-link"
                        ]
                        
                        for selector in selectors:
                            try:
                                next_button = WebDriverWait(driver, 10).until(
                                    EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                                )
                                # Check if the button actually leads to the next page or is a generic "next"
                                if next_button and next_button.is_displayed() and next_button.is_enabled():
                                    href = next_button.get_attribute("href") or next_button.get_attribute("data-ng-href")
                                    if href and f"PageNumber={next_page_number}" in href:
                                        break
                                    elif next_button.text.strip() == str(next_page_number):
                                        break
                                    elif next_button.text.strip() in ["»", "بعدی"]:
                                        break
                                next_button = None # Reset if current selector didn't find the correct next button
                            except TimeoutException:
                                continue # Try next selector
                        
                        if not next_button:
                            logging.info(f"Next page button/link for page {next_page_number} not found, trying direct URL.")
                            next_url = build_direct_url(symbol, next_page_number)
                            driver.get(next_url) # Try navigating directly
                            WebDriverWait(driver, 10).until(
                                lambda d: d.execute_script("return document.readyState") == "complete"
                            )
                            if driver.current_url == direct_url: # If URL didn't change, no more pages
                                logging.info("Page did not change, ending pagination.")
                                break
                            logging.info(f"Page {next_page_number} loaded via direct URL.")
                            page_number += 1
                            continue # Continue to next iteration of while loop
                        
                        logging.info(f"Navigating to page {next_page_number} via click.")
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", next_button)
                        driver.execute_script("arguments[0].click();", next_button)
                        # Wait for the old button to become stale, indicating new page loaded
                        WebDriverWait(driver, 15).until(
                            EC.staleness_of(next_button)
                        )
                        page_number += 1
                    except TimeoutException:
                        logging.info(f"Timeout waiting for page {next_page_number}, ending pagination.")
                        break
                    except Exception as e:
                        logging.warning(f"Error navigating to page {next_page_number}: {e}", exc_info=True)
                        break # Break on unexpected errors during pagination
                
                logging.info(f"Total collected links before filtering: {len(report_data)}")
                report_data = filter_latest_reports(report_data) # Filter for latest unique reports
                logging.info(f"Number of final reports for download: {len(report_data)}")
                
                # Determine which reports to download based on metadata and force_download flag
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

                logging.info(f"New reports to download: {len(reports_to_download)} | Existing reports to process: {len(existing_reports_for_processing)}")
                
                # --- Download new reports and extract data ---
                for idx, report in enumerate(reports_to_download):
                    safe_title = re.sub(r'[^\w\s-]', '', report['title']).replace(' ', '_')
                    year = extract_year_from_title(report['title'])
                    report_html_path = os.path.join(output_dir, 'yearly', f"yearly_report_{idx+1}_{safe_title}.html")
                    
                    # If an amended report is downloaded, remove the old non-amended version for the same year
                    if '(اصلاحیه)' in report['title'] and year:
                        for existing_file in os.listdir(os.path.join(output_dir, 'yearly')):
                            if existing_file.endswith('.html') and str(year) in existing_file and 'اصلاحیه' not in existing_file:
                                try:
                                    os.remove(os.path.join(output_dir, 'yearly', existing_file))
                                    logging.info(f"Old non-amended file removed: {existing_file}")
                                except Exception as e:
                                    logging.warning(f"Could not remove old file {existing_file}: {e}")

                    # Download content and extract data
                    if download_report_content(driver, report['href'], report_html_path, report['title'], output_dir):
                        result = extract_from_html(report_html_path)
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
                    result = extract_from_html(report['file_path'])
                    if result:
                        results.append(result)
                        logging.info(f"Data extracted from existing report '{report['title']}': {result}")
                    else:
                        logging.warning(f"Failed to extract data from existing report '{report['title']}'.")
                
                # Save updated metadata
                save_report_metadata(symbol, output_dir, metadata, 'yearly')
                logging.debug(f"Metadata saved with {len(metadata)} records.")
                
                break # Break from retry loop if successful
            except TimeoutException:
                logging.error(f"Timeout during attempt {attempt + 1} for page loading.")
                save_debug_info(driver, output_dir, f"timeout_error_attempt_{attempt + 1}")
                if attempt < retries - 1:
                    continue
                return False # All retries failed
            except Exception as e:
                logging.error(f"Attempt {attempt + 1} failed: {e}", exc_info=True)
                save_debug_info(driver, output_dir, f"error_attempt_{attempt + 1}")
                if attempt < retries - 1:
                    continue
                return False # All retries failed
            finally:
                # Only quit the driver if this function created it
                if local_driver:
                    local_driver.quit()
                    logging.info("Yearly scraper closed its own WebDriver instance.")
    
    if not results:
        logging.error("No data extracted for any yearly report.")
        return False
    
    # --- Data Processing and Excel Export ---
    df = pd.DataFrame(results)
    df = df.sort_values('سال', ascending=True) # Sort by year for growth calculations
    
    # Calculate Revenue Growth
    df['رشد درآمد (%)'] = 0.0
    for i in range(1, len(df)):
        if 'درآمد' in df.columns and df.iloc[i]['درآمد'] != 0 and df.iloc[i-1]['درآمد'] != 0:
            current_year = df.iloc[i]['سال']
            prev_year = df.iloc[i-1]['سال']
            if current_year == prev_year + 1: # Ensure consecutive years
                current_income = df.iloc[i]['درآمد']
                prev_income = df.iloc[i-1]['درآمد']
                df.loc[df.index[i], 'رشد درآمد (%)'] = ((current_income / prev_income) - 1) * 100
    
    # Calculate Net Profit Margin and Cost to Revenue Ratio
    df['حاشیه سود خالص (%)'] = 0.0
    df['هزینه تولید به فروش (%)'] = 0.0
    for i in range(len(df)):
        if 'درآمد' in df.columns and 'سود خالص' in df.columns and df.iloc[i]['درآمد'] != 0:
            df.loc[df.index[i], 'حاشیه سود خالص (%)'] = (df.iloc[i]['سود خالص'] / df.iloc[i]['درآمد']) * 100
            df.loc[df.index[i], 'هزینه تولید به فروش (%)'] = (df.iloc[i]['بهای تمام شده'] / df.iloc[i]['درآمد']) * 100
    
    # Add Dollar Rates
    dollar_rates = {
        1403: 450000, 1402: 380000, 1401: 250000, 1400: 210000, 1399: 170000,
        1398: 110000, 1397: 70000, 1396: 35000, 1395: 31000, 1394: 28500,
        1393: 26500, 1392: 24500, 1391: 18000, 1390: 12260
    }
    df['نرخ دلار'] = df['سال'].map(dollar_rates).fillna(0)
    
    # Calculate USD Sales Amount
    df['میزان فروش دلاری'] = 0.0
    for i in range(len(df)):
        if 'درآمد' in df.columns and df.iloc[i]['نرخ دلار'] != 0:
            df.loc[df.index[i], 'میزان فروش دلاری'] = df.iloc[i]['درآمد'] / df.iloc[i]['نرخ دلار']
    
    # Calculate USD Sales Growth
    df['رشد دلاری (%)'] = 0.0
    for i in range(1, len(df)):
        if 'میزان فروش دلاری' in df.columns and df.iloc[i]['میزان فروش دلاری'] != 0 and df.iloc[i-1]['میزان فروش دلاری'] != 0:
            current_year = df.iloc[i]['سال']
            prev_year = df.iloc[i-1]['سال']
            if current_year == prev_year + 1: # Ensure consecutive years
                current_sales_usd = df.iloc[i]['میزان فروش دلاری']
                prev_sales_usd = df.iloc[i-1]['میزان فروش دلاری']
                df.loc[df.index[i], 'رشد دلاری (%)'] = ((current_sales_usd / prev_sales_usd) - 1) * 100
    
    df = df.sort_values('سال', ascending=False).reset_index(drop=True) # Sort descending for final output
    
    # Select and reorder columns for the final DataFrame
    columns_to_include = ['سال', 'درآمد', 'بهای تمام شده', 'سود خالص', 'سود هر سهم',
                         'رشد درآمد (%)', 'حاشیه سود خالص (%)', 'هزینه تولید به فروش (%)', 'نرخ دلار',
                         'میزان فروش دلاری', 'رشد دلاری (%)']
    df = df[columns_to_include]
    
    # Apply Persian number formatting for display in Excel
    for col in columns_to_include:
        if col != 'سال' and col not in ['حاشیه سود خالص (%)', 'هزینه تولید به فروش (%)', 'رشد درآمد (%)', 'رشد دلاری (%)']:
            df[col] = df[col].apply(lambda x: persian_number(x) if pd.notnull(x) else '')
        elif col in ['حاشیه سود خالص (%)', 'هزینه تولید به فروش (%)', 'رشد درآمد (%)', 'رشد دلاری (%)']:
            # Ensure these are numeric for Excel percentage formatting (values are already percentages * 100)
            df[col] = df[col].apply(lambda x: x if pd.notnull(x) else 0)
    
    logging.info(f"Final DataFrame before Excel save:\n{df}")
    
    output_path = os.path.join(output_dir, 'yearly_financial_summary.xlsx')
    with pd.ExcelWriter(output_path, engine='xlsxwriter') as writer:
        df.to_excel(writer, sheet_name='Yearly Financials', index=False)
        
        # Apply Excel formatting
        workbook = writer.book
        worksheet = writer.sheets['Yearly Financials']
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
        percent_format = workbook.add_format({
            'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '0.00%', 'bg_color': '#FFFFFF'
        })
        percent_alternate_format = workbook.add_format({
            'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '0.00%', 'bg_color': '#C8E6C9'
        })
        year_format = workbook.add_format({
            'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '0', 'bg_color': '#FFFFFF'
        })
        year_alternate_format = workbook.add_format({
            'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '0', 'bg_color': '#C8E6C9'
        })
        number_format = workbook.add_format({
            'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '#,##0.00', 'bg_color': '#FFFFFF'
        })
        number_alternate_format = workbook.add_format({
            'font_name': font_name, 'font_size': 14, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'num_format': '#,##0.00', 'bg_color': '#C8E6C9'
        })
        
        worksheet.right_to_left()
        worksheet.freeze_panes(1, 0)
        
        column_widths = {
            'سال': 8, 'درآمد': 18, 'بهای تمام شده': 18, 'سود خالص': 18, 'سود هر سهم': 18,
            'رشد درآمد (%)': 22, 'حاشیه سود خالص (%)': 22, 'هزینه تولید به فروش (%)': 22, 'نرخ دلار': 18,
            'میزان فروش دلاری': 18, 'رشد دلاری (%)': 22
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
                if col_name == 'سال':
                    fmt = year_alternate_format if is_even_row else year_format
                    worksheet.write(row_num, col_num, value, fmt)
                elif col_name in ['حاشیه سود خالص (%)', 'هزینه تولید به فروش (%)', 'رشد درآمد (%)', 'رشد دلاری (%)']:
                    try:
                        # Values are already multiplied by 100, divide by 100 for Excel's percentage format
                        value = float(value) / 100
                        fmt = percent_alternate_format if is_even_row else percent_format
                        worksheet.write(row_num, col_num, value, fmt)
                    except (ValueError, TypeError):
                        # Fallback for non-numeric or problematic values
                        fmt = cell_alternate_format if is_even_row else cell_format
                        worksheet.write(row_num, col_num, value, fmt)
                elif col_name == 'میزان فروش دلاری':
                    try:
                        value = float(value)
                        fmt = number_alternate_format if is_even_row else number_format
                        worksheet.write(row_num, col_num, value, fmt)
                    except (ValueError, TypeError):
                        fmt = cell_alternate_format if is_even_row else cell_format
                        worksheet.write(row_num, col_num, value, fmt)
                else:
                    fmt = cell_alternate_format if is_even_row else cell_format
                    worksheet.write(row_num, col_num, value, fmt)
    
    logging.info(f"Excel file saved: {output_path}")
    return True

def main(folder_path: str, selected_columns: list[str] | None = None) -> bool:
    """
    Main entry point for standalone yearly report scraping.
    Extracts symbol from folder path and calls scrape_yearly_reports.

    Args:
        folder_path (str): The path to the symbol's yearly reports folder.
        selected_columns (list[str] | None): Columns to select for output.

    Returns:
        bool: True if scraping and processing were successful, False otherwise.
    """
    # Extract symbol from the folder path (e.g., 'reports_SYMBOL/yearly')
    # Assumes folder_path is like '.../reports_SYMBOL/yearly'
    symbol_folder_name = os.path.basename(os.path.dirname(folder_path)) # Gets 'reports_SYMBOL'
    symbol = symbol_folder_name.replace('reports_', '') # Extracts 'SYMBOL'
    
    # Call the main scraping function
    return scrape_yearly_reports(symbol, folder_path, selected_columns)
