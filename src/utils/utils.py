import sys
import os
import logging
import re
import urllib.parse
import pandas as pd
import time
import random
import json
from datetime import datetime
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from tenacity import retry, stop_after_attempt, wait_fixed
import charset_normalizer

# Adjust sys.path to ensure src.utils.parsing can be imported
current_file_dir = os.path.dirname(__file__)
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..'))
sys.path.insert(0, project_root_path)

# Import parsing utilities
try:
    from src.utils.parsing import persian_to_english, get_year_from_filename, get_month_from_filename, get_quarter_from_filename # Added get_year_from_filename etc.
except ModuleNotFoundError as e:
    logging.error(f"Error importing from src.utils.parsing: {e}")
    raise # Re-raise if essential import fails

# Ensure stdout is configured for UTF-8 to handle Persian characters correctly
sys.stdout.reconfigure(encoding="utf-8")

# --- Logging Configuration ---
def setup_logging(log_file: str):
    """
    Configures the logging system for the application.
    """
    logging.basicConfig(
        filename=log_file,
        level=logging.DEBUG,
        format='%(asctime)s - %(levelname)s - %(message)s',
        encoding='utf-8'
    )

# --- Key Mappings for Financial Data ---
KEY_MAPPINGS = {
    r'درآمد(?:های)?\s*عملیاتی': 'Revenue',
    r'بها(?:ی|یی)\s*تمام\s*شده': 'Cost of Goods Sold',
    r'سود\s*\(زيان\)\s*ناخالص|سود\s*ناخالص': 'Gross Profit',
    r'سود\s*\(زيان\)\s*عمليات(?:ى|ی)|سود\s*عملیاتی': 'Operating Profit',
    r'سود\s*\(زيان\)\s*عمليات\s*در\s*حال\s*تداوم\s*قبل\s*از\s*ماليات|سود\s*قبل\s*از\s*مالیات': 'Profit Before Tax',
    r'هزينه\s*ماليات\s*بر\s*درآمد|مالیات': 'Tax Expense',
    r'سود\s*\(زيان\)\s*خالص|سود\s*خالص': 'Net Profit',
    r'سود\s*\(زیان\)\s*خالص\s*هر\s*سهم|سود\s*هر\s*سهم|EPS': 'EPS'
}

# --- Selenium WebDriver Setup ---
def setup_driver(chromedriver_path: str) -> webdriver.Chrome:
    """
    Initializes and configures a Selenium Chrome WebDriver instance.
    """
    try:
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
        )
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("prefs", {"profile.managed_default_content_settings.images": 2})
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--disable-notifications")

        service = Service(chromedriver_path)
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        logging.info("ChromeDriver successfully set up.")
        return driver
    except Exception as e:
        logging.error(f"Error setting up ChromeDriver: {e}")
        raise

@retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
def get_page(driver: webdriver.Chrome, url: str) -> bool:
    """
    Navigates the WebDriver to a specified URL and waits for the page to load.
    """
    try:
        driver.get(url)
        WebDriverWait(driver, 60).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
        time.sleep(random.uniform(1, 3))
        return True
    except Exception as e:
        logging.error(f"Error loading page {url}: {e}")
        raise

def save_debug_info(driver: webdriver.Chrome, output_dir: str, identifier: str):
    """
    Saves the current page's HTML source and a screenshot for debugging purposes.
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
        
        html_path = os.path.join(output_dir, f"{identifier}_source.html")
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(driver.page_source)
        
        screenshot_path = os.path.join(output_dir, f"{identifier}_screenshot.png")
        driver.save_screenshot(screenshot_path)
        
        logging.info(f"Debug information saved: {html_path}, {screenshot_path}")
    except Exception as e:
        logging.error(f"Error saving debug information: {e}")

def normalize_text(text: str | None) -> str:
    """
    Normalizes a given text string by removing extra spaces, zero-width characters,
    and standardizing certain punctuation.
    """
    if not text:
        return ''
    
    text = re.sub(r'[\s\u200c\u200b-\u200f\u202f\xa0]+', ' ', text)
    text = text.replace('\u2013', '-').replace('\u2014', '-')
    text = text.replace('\u0649', '\u06CC').replace('\u064A', '\u06CC')
    text = re.sub(r'[\u202a-\u202e]', '', text)
    text = re.sub(r'[()/\-]', '', text)
    
    return text.strip()

def parse_number(value: str | int | float | None) -> int:
    """
    Parses a string, integer, or float value into an integer.
    Handles Persian digits, commas, spaces, and negative numbers in parentheses.
    """
    try:
        if value is None:
            return 0
        
        s_value = str(value)
        logging.debug(f"Attempting to parse number: '{s_value}'")
        
        persian_digits = '۰۱۲۳۴۵۶۷۸۹'
        english_digits = '0123456789'
        translation_table = str.maketrans(persian_digits, english_digits)
        s_value = s_value.translate(translation_table)
        
        s_value = s_value.replace(',', '').replace('٬', '').replace(' ', '').strip()
        
        if s_value.startswith('(') and s_value.endswith(')'):
            s_value = '-' + s_value[1:-1]
        
        s_value = s_value.replace('−', '-')
        
        cleaned_value = ''.join(c for c in s_value if c.isdigit() or (c == '-' and s_value.startswith('-')))
        
        if not cleaned_value or cleaned_value == '-':
            return 0
        
        parsed_int = int(cleaned_value)
        logging.debug(f"Successfully parsed '{s_value}' to: {parsed_int}")
        return parsed_int
    except (ValueError, TypeError) as e:
        logging.debug(f"Error parsing value '{value}': {e}. Returning 0.")
        return 0

def persian_number(text: str | int | float) -> str:
    """
    Converts English digits in a string (or number) to Persian digits
    and removes commas.
    """
    persian_digits = '۰۱۲۳۴۵۶۷۸۹'
    english_digits = '0123456789'
    
    s = str(text)
    
    translation_table = str.maketrans(english_digits, persian_digits)
    s = s.translate(translation_table)
    
    s = s.replace(',', '')
    return s


def load_report_metadata(symbol: str, output_dir: str, report_type: str) -> dict:
    """
    Loads report metadata from a JSON file.
    If the metadata file is not found or is empty, it attempts to rebuild
    metadata by scanning local HTML files in the corresponding report subfolder.

    Args:
        symbol (str): The stock symbol of the company.
        output_dir (str): The base directory for the symbol's reports (e.g., .../reports_SYMBOL).
        report_type (str): The type of report ('monthly', 'quarterly', 'yearly').

    Returns:
        dict: A dictionary containing the loaded or rebuilt metadata.
    """
    metadata_path = os.path.join(output_dir, f"{symbol}_{report_type}_metadata.json")
    
    loaded_metadata = {} # Ensure it's always initialized as a dictionary
    if os.path.exists(metadata_path):
        try:
            with open(metadata_path, 'r', encoding='utf-8') as f:
                loaded_metadata = json.load(f)
            logging.info(f"Metadata loaded from: {metadata_path}, records: {len(loaded_metadata)}")
        except Exception as e:
            logging.warning(f"Error loading metadata from {metadata_path}: {e}. Attempting to rebuild from local files.")
            loaded_metadata = {} # Reset to empty dictionary if loading failed

    # If metadata is still empty (either not found or failed to load), try to rebuild from local HTML files
    if not loaded_metadata:
        logging.info(f"Metadata for {symbol} ({report_type}) is empty. Scanning local HTML files to rebuild metadata.")
        
        # The actual HTML files are typically in a subfolder named after report_type
        # e.g., .../reports_SYMBOL/yearly/yearly_report_X.html
        local_html_subfolder = os.path.join(output_dir, report_type)
        
        if os.path.exists(local_html_subfolder):
            logging.info(f"Scanning directory: {local_html_subfolder} for {report_type} HTML files.")
            for filename in os.listdir(local_html_subfolder):
                # Only consider actual report files, not debug/source files
                if filename.endswith('.html') and not filename.startswith(('page_', 'error_', 'timeout_', 'report_')):
                    file_path = os.path.join(local_html_subfolder, filename)
                    
                    extracted_year = get_year_from_filename(filename)
                    
                    if extracted_year is None:
                        logging.debug(f"Skipping local file '{filename}': Could not extract year from filename.")
                        continue

                    # Construct a unique key for this local file. This key should ideally
                    # match how the scraper would identify the report if it were downloaded.
                    # For now, a simple concatenation of symbol, type, year/period, and filename.
                    
                    unique_key_parts = [symbol, str(extracted_year)]
                    title_for_metadata_parts = [f"Local {report_type.capitalize()} Report", f"Year {extracted_year}"]
                    
                    if report_type == 'monthly':
                        extracted_month = get_month_from_filename(filename)
                        if extracted_month is None:
                            logging.debug(f"Skipping local monthly file '{filename}': Could not extract month from filename.")
                            continue
                        unique_key_parts.append(f"{extracted_month:02d}")
                        title_for_metadata_parts.append(f"Month {extracted_month}")
                    elif report_type == 'quarterly':
                        extracted_quarter_name = get_quarter_from_filename(filename)
                        if extracted_quarter_name is None:
                            logging.debug(f"Skipping local quarterly file '{filename}': Could not extract quarter from filename.")
                            continue
                        unique_key_parts.append(extracted_quarter_name)
                        title_for_metadata_parts.append(f"Quarter {extracted_quarter_name}")
                    
                    # The unique key should ideally be the URL if possible, but for local files, a constructed ID
                    # This ID must be consistent with how the scraper identifies reports.
                    # For now, using a descriptive unique ID.
                    unique_key = f"local_file://{symbol}/{report_type}/{'_'.join(unique_key_parts[1:])}/{os.path.basename(file_path)}"
                    
                    # Add to metadata. Set download_date to file's last modified time.
                    loaded_metadata[unique_key] = {
                        'title': " ".join(title_for_metadata_parts), # A descriptive title for the metadata
                        'file_path': file_path,
                        'download_date': datetime.fromtimestamp(os.path.getmtime(file_path)).strftime('%Y-%m-%d %H:%M:%S')
                    }
                    logging.debug(f"Rebuilt metadata for local file: {filename} with key: {unique_key}")
            
            if loaded_metadata: # If we successfully rebuilt some metadata from local files
                logging.info(f"Rebuilt metadata from {len(loaded_metadata)} local {report_type} HTML files.")
                # Save this rebuilt metadata immediately to disk for future runs
                save_report_metadata(symbol, output_dir, loaded_metadata, report_type)
            else:
                logging.info(f"No valid local {report_type} HTML files found to rebuild metadata in {local_html_subfolder}.")
        else:
            logging.warning(f"Local HTML subfolder not found for {symbol} ({report_type}): {local_html_subfolder}")

    return loaded_metadata

def save_report_metadata(symbol: str, output_dir: str, metadata: dict, report_type: str):
    """
    Saves report metadata to a JSON file.
    """
    metadata_path = os.path.join(output_dir, f"{symbol}_{report_type}_metadata.json")
    try:
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=4)
        logging.info(f"Metadata saved to: {metadata_path}")
    except Exception as e:
        logging.error(f"Error saving metadata to {metadata_path}: {e}")

