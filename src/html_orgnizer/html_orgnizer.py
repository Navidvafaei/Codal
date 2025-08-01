import os
import logging
import json
import re
import sys
import shutil
import time
from datetime import datetime
from bs4 import BeautifulSoup

# --- Path Setup for Imports ---
current_file_dir = os.path.dirname(__file__)
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..'))
sys.path.insert(0, project_root_path)

# --- Import Core Functions and Utilities ---
try:
    # Corrected import: load_report_metadata and save_report_metadata from src.utils.utils
    from src.utils.utils import load_report_metadata, save_report_metadata 
    # Corrected imports for date extraction functions from src.utils.parsing
    from src.utils.parsing import persian_to_english, get_year_from_filename, get_month_from_filename, get_quarter_from_filename
    # Import filter_latest_reports from each report type for accurate filtering
    from src.reports.monthly_report import filter_latest_reports as filter_monthly_reports
    from src.reports.quarterly_report import filter_latest_reports as filter_quarterly_reports
    from src.reports.yearly_report import filter_latest_reports as filter_yearly_reports

    # Load companies data for industry information
    COMPANIES_JSON_PATH = os.path.join(project_root_path, 'src', 'configs', 'companies.json')
    with open(COMPANIES_JSON_PATH, 'r', encoding='utf-8') as f:
        ALL_COMPANIES_DATA = json.load(f)
except ModuleNotFoundError as e:
    print(f"ERROR: ModuleNotFoundError: {e}")
    print("Please ensure your project structure is correct and dependencies are installed.")
    sys.exit(1)
except FileNotFoundError as e:
    print(f"ERROR: Required file not found: {e}")
    sys.exit(1)
except Exception as e:
    print(f"ERROR: An unexpected error occurred during initialization: {e}")
    sys.exit(1)

# --- Configuration ---
VALIDATION_KEYWORDS = {
    'monthly': 'گزارش فعالیت ماهانه',
    'quarterly': 'اطلاعات و صورت‌های مالی میاندوره‌ای',
    'yearly': 'صورت سود و زیان'
}

DEBUG_PREFIXES = ('page_', 'error_', 'timeout_', 'report_')

# --- Logging Configuration ---
LOG_FILE = os.path.join(project_root_path, 'logs', 'html_organizer.log')
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    encoding='utf-8'
)
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logging.getLogger().addHandler(console_handler)


def get_report_identifier(filename: str, report_type: str) -> str | None:
    """
    Extracts a unique identifier (e.g., year, year-month, year-quarter) from a filename
    for comparison purposes.
    """
    year = get_year_from_filename(filename)
    if year is None:
        return None

    if report_type == 'monthly':
        month = get_month_from_filename(filename)
        if month is None: 
            return None
        return f"{year}-{month:02d}"
    elif report_type == 'quarterly':
        quarter = get_quarter_from_filename(filename)
        if quarter is None: 
            return None
        return f"{year}-{quarter}"
    elif report_type == 'yearly':
        return str(year)
    return None


def safe_move_file(source_path: str, dest_path: str, max_retries: int = 3) -> bool:
    """
    Safely move a file with retry logic for handling temporary locks or permission issues.
    
    Args:
        source_path (str): Source file path
        dest_path (str): Destination file path
        max_retries (int): Maximum number of retry attempts
    
    Returns:
        bool: True if successful, False otherwise
    """
    for attempt in range(max_retries):
        try:
            shutil.move(source_path, dest_path)
            return True
        except (PermissionError, FileNotFoundError, OSError) as e:
            if attempt == max_retries - 1:
                logging.error(f"Failed to move file '{os.path.basename(source_path)}' after {max_retries} attempts: {e}")
                return False
            logging.warning(f"Move attempt {attempt + 1} failed for '{os.path.basename(source_path)}', retrying: {e}")
            time.sleep(0.5)  # Brief pause before retry
    return False


def validate_html_file(filepath: str, report_type: str) -> bool:
    """
    Performs a comprehensive validation check on an HTML file.
    Checks if it's parsable, contains a recognizable year, and has expected keywords.
    """
    try:
        # Check file size first (avoid processing empty files)
        if os.path.getsize(filepath) == 0:
            logging.warning(f"File '{os.path.basename(filepath)}' is empty.")
            return False

        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        if not content.strip():
            logging.warning(f"File '{os.path.basename(filepath)}' contains no content.")
            return False

        soup = BeautifulSoup(content, 'html.parser')
        
        if not soup.find():
            logging.warning(f"File '{os.path.basename(filepath)}' is not valid HTML (no content found by BeautifulSoup).")
            return False

        # Check for year in filename
        if get_year_from_filename(os.path.basename(filepath)) is None:
            logging.warning(f"File '{os.path.basename(filepath)}' does not contain a recognizable year in its name.")
            return False
        
        # Check for report type specific keywords
        expected_keyword = VALIDATION_KEYWORDS.get(report_type)
        if expected_keyword and expected_keyword not in content:
            logging.warning(f"{report_type.capitalize()} file '{os.path.basename(filepath)}' does not contain expected keyword '{expected_keyword}'.")
            return False

        return True
        
    except UnicodeDecodeError as e:
        logging.warning(f"File '{os.path.basename(filepath)}' has encoding issues: {e}")
        return False
    except Exception as e:
        logging.warning(f"Error validating HTML file '{os.path.basename(filepath)}': {e}")
        return False


def process_report_type(symbol: str, symbol_path: str, report_type_path: str, report_type: str) -> tuple[int, int, int]:
    """
    Process a single report type directory for a symbol.
    
    Returns:
        tuple: (files_scanned, files_archived, problematic_files)
    """
    logging.info(f"  Scanning {report_type} reports for {symbol}...")
    
    # Load metadata
    metadata = load_report_metadata(symbol, symbol_path, report_type)
    
    all_local_html_files = [f for f in os.listdir(report_type_path) if f.endswith('.html')]
    files_scanned = len(all_local_html_files)
    
    reports_for_filtering = []
    files_to_keep_paths = set()
    
    # Handle metadata regardless of type
    if isinstance(metadata, dict):
        for href, data in metadata.items():
            # Ensure it's an HTML file and not a debug/source file
            if (data.get('file_path') and 
                data['file_path'].endswith('.html') and 
                not os.path.basename(data['file_path']).startswith(DEBUG_PREFIXES)):
                reports_for_filtering.append({
                    'href': href, 
                    'title': data.get('title', ''),
                    'file_path': data['file_path']
                })
        
        # Apply filtering only if we have valid metadata
        if reports_for_filtering:
            latest_unique_reports = []
            if report_type == 'monthly':
                latest_unique_reports = filter_monthly_reports(reports_for_filtering)
            elif report_type == 'quarterly':
                latest_unique_reports = filter_quarterly_reports(reports_for_filtering)
            elif report_type == 'yearly':
                latest_unique_reports = filter_yearly_reports(reports_for_filtering)
            
            files_to_keep_paths = {os.path.basename(data.get('file_path', '')) 
                                  for data in latest_unique_reports 
                                  if data.get('file_path')}
    else:
        logging.warning(f"Metadata for {symbol} ({report_type}) is not a dictionary. Type: {type(metadata)}. "
                       f"Will proceed with basic file validation only.")
    
    logging.info(f"    Found {files_scanned} local HTML files. "
                f"Identified {len(files_to_keep_paths)} latest unique files to keep.")
    
    # Create archive directory
    archive_dir = os.path.join(report_type_path, '_cleaned_archive')
    os.makedirs(archive_dir, exist_ok=True)
    
    files_archived = 0
    problematic_files = 0
    
    for filename in all_local_html_files:
        full_filepath = os.path.join(report_type_path, filename)
        
        # Skip debug/source files
        if filename.startswith(DEBUG_PREFIXES):
            logging.debug(f"      Skipping debug/source file from cleaning: {filename}")
            continue
        
        # Validate HTML file
        if not validate_html_file(full_filepath, report_type):
            logging.warning(f"      PROBLEM: File '{filename}' for {symbol} ({report_type}) is problematic. Moving to archive.")
            if safe_move_file(full_filepath, os.path.join(archive_dir, filename)):
                problematic_files += 1
                files_archived += 1
            continue
        
        # Check if file should be kept
        if not files_to_keep_paths or filename not in files_to_keep_paths:
            if files_to_keep_paths:  # Only log as archiving if we actually had filtering data
                logging.info(f"      ARCHIVING: File '{filename}' for {symbol} ({report_type}) is an older/duplicate version. Moving to archive.")
            else:
                logging.info(f"      ARCHIVING: File '{filename}' for {symbol} ({report_type}) (no filtering metadata available). Moving to archive.")
            
            if safe_move_file(full_filepath, os.path.join(archive_dir, filename)):
                files_archived += 1
        else:
            logging.info(f"      KEEPING: File '{filename}' for {symbol} ({report_type}) is a latest unique version.")
    
    return files_scanned, files_archived, problematic_files


def clean_and_validate_html_reports(base_output_dir: str):
    """
    Scans, cleans, and validates HTML report files in the specified base directory.
    Deletes older/duplicate files and logs problematic ones.

    Args:
        base_output_dir (str): The root directory where reports are stored
                                (e.g., C:\\Users\\Administrator\\Documents\\codal_reportsoutputs).
    """
    logging.info(f"Starting HTML report organization and validation in: {base_output_dir}")
    
    if not os.path.isdir(base_output_dir):
        logging.error(f"Error: Base output directory does not exist: {base_output_dir}")
        return
    
    # Initialize counters
    total_symbols_processed = 0
    total_files_scanned = 0
    total_files_archived = 0
    total_problematic_files = 0
    
    # Get all industry directories
    try:
        industry_dirs = [d for d in os.listdir(base_output_dir) 
                        if os.path.isdir(os.path.join(base_output_dir, d))]
    except Exception as e:
        logging.error(f"Error reading base directory: {e}")
        return
    
    logging.info(f"Found {len(industry_dirs)} industry directories to process.")
    
    for industry_name in industry_dirs:
        industry_path = os.path.join(base_output_dir, industry_name)
        logging.info(f"Processing industry: {industry_name}")
        
        try:
            symbol_folders = [d for d in os.listdir(industry_path) 
                            if d.startswith('reports_') and os.path.isdir(os.path.join(industry_path, d))]
        except Exception as e:
            logging.error(f"Error reading industry directory '{industry_name}': {e}")
            continue
        
        for symbol_folder_name in symbol_folders:
            symbol = symbol_folder_name.replace('reports_', '')
            symbol_path = os.path.join(industry_path, symbol_folder_name)
            
            total_symbols_processed += 1
            logging.info(f"Processing symbol folder: {symbol} in industry: {industry_name}")
            
            for report_type in ['monthly', 'quarterly', 'yearly']:
                report_type_path = os.path.join(symbol_path, report_type)
                if not os.path.isdir(report_type_path):
                    logging.debug(f"Skipping {report_type} for {symbol}: directory not found.")
                    continue
                
                try:
                    files_scanned, files_archived, problematic_files = process_report_type(
                        symbol, symbol_path, report_type_path, report_type
                    )
                    
                    total_files_scanned += files_scanned
                    total_files_archived += files_archived
                    total_problematic_files += problematic_files
                    
                except Exception as e:
                    logging.error(f"Error processing {report_type} reports for {symbol}: {e}")
                    continue
    
    # Log summary
    logging.info("\n" + "="*50)
    logging.info("HTML FILE ORGANIZATION AND VALIDATION SUMMARY")
    logging.info("="*50)
    logging.info(f"Total industries processed: {len(industry_dirs)}")
    logging.info(f"Total symbols processed: {total_symbols_processed}")
    logging.info(f"Total HTML files scanned: {total_files_scanned}")
    logging.info(f"Total files archived (older/duplicates/problematic): {total_files_archived}")
    logging.info(f"Total problematic files identified: {total_problematic_files}")
    logging.info(f"Total files kept: {total_files_scanned - total_files_archived}")
    logging.info("="*50)
    logging.info("Analysis Complete")


if __name__ == "__main__":
    BASE_OUTPUT_DIR = r'C:\Users\Administrator\Documents\codal_reportsoutputs' 
    
    try:
        clean_and_validate_html_reports(BASE_OUTPUT_DIR)
    except KeyboardInterrupt:
        logging.info("Process interrupted by user.")
    except Exception as e:
        logging.error(f"Unexpected error in main execution: {e}")
        sys.exit(1)