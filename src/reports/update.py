#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import json
import logging
import re
import sys # Import sys for path manipulation
from datetime import datetime
from selenium import webdriver # Import webdriver for type hinting

# --- Path Setup for Imports ---
# Get the directory of the current file (update.py)
current_file_dir = os.path.dirname(__file__)
# Calculate the project root path.
# Assuming structure: codal_scrapper/src/reports/update.py
# '..' from reports/ goes to src/
# '..', '..' from reports/ goes to codal_scrapper/ (project root)
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..'))
sys.path.insert(0, project_root_path) # Add project root to sys.path

# --- DEBUGGING PRINTS (REMOVE AFTER DIAGNOSIS) ---
# print(f"DEBUG: Current file directory (update.py): {current_file_dir}")
# print(f"DEBUG: Calculated project root path to insert: {project_root_path}")
# print(f"DEBUG: sys.path after insertion in update.py: {sys.path}")
# --- END DEBUGGING PRINTS ---

# Import scraping functions from reports sub-package
# These imports are relative to the 'src' package now that project_root_path is in sys.path
from src.reports.monthly_report import scrape_monthly_reports
from src.reports.quarterly_report import scrape_quarterly_reports
from src.reports.yearly_report import scrape_yearly_reports

# Import utility functions and config from src.utils and src.configs
try:
    from src.utils.utils import setup_driver, setup_logging, load_report_metadata, save_report_metadata # Added setup_logging etc. if needed by update.py itself
    from src.configs.config import CHROMEDRIVER_PATH # CHROMEDRIVER_PATH is now imported from config
except ModuleNotFoundError as e:
    print(f"ERROR: ModuleNotFoundError in update.py: {e}")
    print("Please check your project structure and ensure 'src/utils' and 'src/configs' directories exist.")
    print(f"Expected project root: {project_root_path}")
    print("Also, ensure that 'src/__init__.py', 'src/utils/__init__.py' and 'src/configs/__init__.py' exist.")
    raise # Re-raise the exception after printing debug info

# --- Configuration ---
BASE_DIR = r'C:\\Users\\Administrator\\Documents\\codal_reportsoutputs' # This is an output base directory, not necessarily project root
# LOG_FILE for update.py itself
LOG_FILE = os.path.join(BASE_DIR, 'update_log.txt')

# COMPANIES_JSON_PATH should be relative to the project root
COMPANIES_JSON_PATH = os.path.join(project_root_path, 'src', 'configs', 'companies.json')

# Configure logging for the application.
# Logs will be written to the specified LOG_FILE, with DEBUG level and a specific format.
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    encoding='utf-8'
)

# --- Global Data Loading ---
# Load the list of companies from the JSON file.
try:
    with open(COMPANIES_JSON_PATH, 'r', encoding='utf-8') as f:
        COMPANIES = json.load(f)
    logging.info(f"Successfully loaded companies.json. Number of symbols: {len(COMPANIES)}")
except Exception as e:
    logging.error(f"Error loading companies.json from {COMPANIES_JSON_PATH}: {e}")
    COMPANIES = {} # Initialize as empty if loading fails to prevent further errors

# --- Helper Functions ---

def load_metadata(symbol_path: str, symbol: str, report_type: str) -> dict:
    """
    Loads metadata for a given symbol and report type from a JSON file.
    """
    metadata_file = os.path.join(symbol_path, f"{symbol}_{report_type}_metadata.json")
    logging.debug(f"Checking metadata at: {metadata_file}")
    if os.path.exists(metadata_file):
        try:
            with open(metadata_file, 'r', encoding='utf-8') as f:
                metadata = json.load(f)
            logging.debug(f"Metadata loaded from: {metadata_file}, records: {len(metadata)}")
            return metadata
        except Exception as e:
            logging.error(f"Error loading metadata for {symbol} ({report_type}): {e}")
            return {}
    logging.warning(f"Metadata file does not exist: {metadata_file}")
    return {}

def save_metadata(symbol_path: str, symbol: str, report_type: str, data: dict):
    """
    Saves metadata for a given symbol and report type to a JSON file.
    """
    metadata_file = os.path.join(symbol_path, f"{symbol}_{report_type}_metadata.json")
    try:
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logging.info(f"Metadata saved for {symbol} ({report_type}): {metadata_file}")
    except Exception as e:
        logging.error(f"Error saving metadata for {symbol} ({report_type}): {e}")

def get_file_date(filename: str) -> str:
    """
    Extracts an 8-digit date string from a filename.
    """
    match = re.search(r'(\d{8})', filename)
    if match:
        return match.group(1)
    return '00000000'

def check_latest_html_file(symbol_path: str, report_type: str) -> str | None:
    """
    Finds the latest HTML file within the specified report type subfolder.
    """
    try:
        subfolder_path = os.path.join(symbol_path, report_type)
        if not os.path.exists(subfolder_path):
            logging.warning(f"Subfolder '{report_type}' does not exist: {subfolder_path}")
            return None

        files = os.listdir(subfolder_path)
        html_files = [f for f in files if f.endswith('.html') and not f.startswith(('page_', 'error_', 'timeout_'))]

        if not html_files:
            logging.warning(f"No valid HTML files found in {subfolder_path} for {report_type}")
            return None

        latest_file = max(html_files, key=get_file_date, default=None)
        logging.debug(f"Latest HTML file in {subfolder_path} for {report_type}: {latest_file}")
        return latest_file
    except Exception as e:
        logging.error(f"Error checking HTML files for {subfolder_path} ({report_type}): {e}")
        return None

def get_report_status(symbol_path: str, symbol: str, report_type: str):
    """
    Checks and reports the status of HTML files and metadata for a specific report type.
    """
    logging.info(f"Checking status for {symbol} ({report_type}) in path: {symbol_path}")

    metadata = load_metadata(symbol_path, symbol, report_type)
    latest_html = check_latest_html_file(symbol_path, report_type)

    if not latest_html:
        msg = f"❌ {symbol} → {report_type}: No valid HTML file found in {report_type}/, needs download!"
        print(msg)
        logging.warning(msg)
    else:
        msg = f"✅ {symbol} → {report_type}: Latest HTML file: {latest_html}"
        print(msg)
        logging.info(msg)

    if not metadata:
        msg = f"⚠️ {symbol} → {report_type}: Metadata is empty, needs full update!"
        print(msg)
        logging.warning(msg)
    else:
        msg = f"✅ {symbol} → {report_type}: Metadata contains {len(metadata)} records."
        print(msg)
        logging.info(msg)

def update_reports_for_symbol(symbol_path: str, symbol: str, report_type: str, driver_instance: webdriver.Chrome) -> bool:
    """
    Updates financial reports for a given symbol and report type using
    the corresponding scraping script. This function now accepts a WebDriver instance.

    Args:
        symbol_path (str): The base directory for the specific company's reports.
        symbol (str): The stock symbol of the company.
        report_type (str): The type of report ('monthly', 'quarterly', 'yearly').
        driver_instance (webdriver.Chrome): An already initialized Selenium WebDriver instance.

    Returns:
        bool: True if the update was successful, False otherwise.
    """
    try:
        logging.info(f"Starting update for {report_type} reports for symbol {symbol} in path: {symbol_path}")
        
        subfolder_path = os.path.join(symbol_path, report_type)
        os.makedirs(subfolder_path, exist_ok=True)
        logging.info(f"Ensured report type folder exists: {subfolder_path}")
        
        metadata = load_metadata(symbol_path, symbol, report_type)
        force_download = not bool(metadata)

        if force_download:
            logging.info(f"Metadata is empty, performing full download from base year for {report_type}")

        success = False
        # Pass the existing driver_instance to the scraping functions
        if report_type == 'monthly':
            success = scrape_monthly_reports(
                symbol=symbol,
                output_dir=subfolder_path,
                min_year=1390,
                retries=3,
                force_download=force_download,
                driver_instance=driver_instance # Pass the driver instance
            )
        elif report_type == 'quarterly':
            selected_columns = ['درآمد', 'بهای تمام شده', 'سود عملیاتی', 'سود خالص', 'سود هر سهم']
            success = scrape_quarterly_reports(
                symbol=symbol,
                output_dir=subfolder_path,
                selected_columns=selected_columns,
                min_year=1403,
                retries=3,
                force_download=force_download,
                driver_instance=driver_instance # Pass the driver instance
            )
        elif report_type == 'yearly':
            selected_columns = ['درآمد', 'بهای تمام شده', 'سود خالص', 'سود هر سهم']
            success = scrape_yearly_reports(
                symbol=symbol,
                output_dir=subfolder_path,
                selected_columns=selected_columns,
                min_year=1390,
                retries=3,
                force_download=force_download,
                driver_instance=driver_instance # Pass the driver instance
            )
        else:
            logging.error(f"Invalid report type specified: {report_type}")
            return False

        if success:
            msg = f"✅ {report_type} update for {symbol} completed successfully."
            print(msg)
            logging.info(msg)
            return True
        else:
            msg = f"❌ {report_type} update for {symbol} failed."
            print(msg)
            logging.error(msg)
            return False

    except Exception as e:
        msg = f"⚠️ Error during {report_type} update for {symbol}: {e}"
        print(msg)
        logging.error(msg)
        return False


def process_selected_mode(mode: str, symbols_to_process: list[str] | None = None):
    """
    Processes the selected operation mode (status, update, or both).
    This function now manages a single WebDriver instance for all scraping operations
    for a given batch of symbols.

    Args:
        mode (str): The operation mode ('status', 'update', 'both').
        symbols_to_process (list[str] | None): An optional list of symbols to process.
                                               If None, a predefined slice of COMPANIES is used.
    Returns:
        str: A summary of the processing.
    """
    if symbols_to_process is None:
        target_companies = list(COMPANIES.items())[66:254] # Default slice
    else:
        target_companies = [(s, COMPANIES[s]) for s in symbols_to_process if s in COMPANIES]
        if not target_companies:
            summary = "No valid symbols found in the provided list for processing."
            print(summary)
            logging.warning(summary)
            return summary

    total_symbols = len(target_companies)
    processed_symbols = 0
    success_count = 0
    failure_count = 0
    
    driver = None # Initialize driver outside the loop
    try:
        # Only set up driver if 'update' or 'both' mode is selected
        if mode in ['update', 'both']:
            driver = setup_driver(CHROMEDRIVER_PATH)
            logging.info("WebDriver initialized for batch processing.")

        for symbol, info in target_companies:
            processed_symbols += 1
            industry = info.get('industry', 'Unknown Industry')
            folder_name = f"reports_{symbol}"
            industry_path = os.path.join(BASE_DIR, industry)
            symbol_path = os.path.join(industry_path, folder_name)

            logging.info(f"Processing symbol {symbol} ({processed_symbols}/{total_symbols}) in industry {industry}")
            print(f"\nProcessing symbol: {symbol} ({processed_symbols}/{total_symbols}) in industry {industry}")

            if not os.path.exists(industry_path):
                logging.warning(f"Industry folder does not exist: {industry_path}")
                print(f"⚠️ Industry folder '{industry}' does not exist, creating...")
                os.makedirs(industry_path)
                logging.info(f"📂 Industry folder created: {industry_path}")

            if not os.path.exists(symbol_path):
                logging.warning(f"Symbol folder does not exist: {symbol_path}")
                print(f"⚠️ Symbol folder '{folder_name}' does not exist, creating...")
                os.makedirs(symbol_path)
                logging.info(f"📂 Symbol folder created: {symbol_path}")

            if mode in ['status', 'both']:
                for rpt_type in ['monthly', 'quarterly', 'yearly']:
                    # Note: get_report_status also needs load_metadata and check_latest_html_file
                    # which internally use load_report_metadata and save_report_metadata.
                    # These functions implicitly rely on utils.utils.
                    # If they were not imported at the top level of update.py, they'd fail.
                    # They are imported via the `try...except ModuleNotFoundError` block.
                    get_report_status(symbol_path, symbol, rpt_type)

            if mode in ['update', 'both']:
                # Pass the shared driver instance
                if driver: # Ensure driver is not None before passing
                    for rpt_type in ['monthly', 'quarterly', 'yearly']:
                        if update_reports_for_symbol(symbol_path, symbol, rpt_type, driver):
                            success_count += 1
                        else:
                            failure_count += 1
                else:
                    logging.error("WebDriver was not initialized. Skipping update operations.")
                    print("❌ WebDriver not ready. Skipping updates.")
                    failure_count += (total_symbols - processed_symbols + 1) * 3 # Account for remaining reports
                    break # Exit loop if driver is not available

    except Exception as e:
        logging.critical(f"A critical error occurred during batch processing: {e}", exc_info=True)
        print(f"❌ A critical error occurred: {e}")
        failure_count = total_symbols * 3 # Assume all reports failed if critical error
    finally:
        if driver:
            driver.quit() # Ensure driver is closed
            logging.info("WebDriver closed after batch processing.")

    summary = (
        f"Processing complete:\n"
        f"- Symbols processed: {processed_symbols}\n"
        f"- Successful updates: {success_count}\n"
        f"- Failed updates: {failure_count}\n"
        f"Logs available in: {LOG_FILE}"
    )
    print(summary)
    logging.info(summary)
    return summary

# --- Main Execution Block (Command-Line Interface) ---

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Financial Report Management Script.")
    parser.add_argument('mode', choices=['status', 'update', 'both'],
                        help="Operation mode: 'status' (check files), 'update' (download/update reports), 'both'.")
    parser.add_argument('--symbol', type=str,
                        help="Optional: Process only a specific symbol. If not provided, a predefined list/slice of symbols will be processed.")

    args = parser.parse_args()

    if not COMPANIES:
        print('Error: companies.json not loaded. Please check the file path and content.')
        logging.error('companies.json not loaded. Exiting.')
        exit(1)

    symbols_to_process = [args.symbol] if args.symbol else None
    
    final_summary = process_selected_mode(args.mode, symbols_to_process)
    print(f"\n--- Script Finished ---\n{final_summary}")
    logging.info(f"Script finished. Summary: {final_summary}")
