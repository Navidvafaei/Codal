import re

def persian_to_english(text: str) -> str:
    """
    Converts Persian digits within a string to their English counterparts.
    """
    if not isinstance(text, str):
        return text
    persian_digits = '۰۱۲۳۴۵۶۷۸۹'
    english_digits = '0123456789'
    translation_table = str.maketrans(persian_digits, english_digits)
    return text.translate(translation_table)

def normalize_number(number_string: str | None) -> float | None:
    """
    Normalizes a number string by converting Persian digits to English,
    removing common separators, and handling negative numbers in parentheses.
    """
    if number_string is None:
        return None
    
    s = str(number_string)
    s = persian_to_english(s)
    s = s.replace(",", "").replace(" ", "").replace("\u200c", "").replace("\u200d", "")
    s = s.replace("\u200e", "").replace("\u200f", "")
    
    if re.match(r"^\(.*\)$", s):
        s = '-' + s[1:-1]
    
    try:
        val = float(s)
        if abs(val) < 1e-10:
            return 0.0
        return val
    except (ValueError, TypeError):
        return None

def normalize_label(label: str) -> str:
    """
    Normalizes a text label by removing extra spaces, converting Persian digits,
    and handling common variations in Persian text.
    """
    if not isinstance(label, str):
        return ""
    
    label = label.strip()
    label = persian_to_english(label)
    label = label.replace("\u200c", "").replace("\u200d", "").replace("\u200e", "").replace("\u200f", "")
    label = re.sub(r'\s+', ' ', label)
    
    return label

def find_year_column(header_row: list[str], target_year: int) -> tuple[int | None, int | None]:
    """
    Finds the column index for a given year in a header row.
    """
    if not header_row:
        return None, None
    for idx, cell in enumerate(header_row):
        if not isinstance(cell, str):
            continue
        patterns = [
            r'دوره\s+12\s+ماهه\s+منتهی\s+به\s+(\d{4})/\d{2}/\d{2}',
            r'سال\s+مالی\s+منتهی\s+به\s+(\d{4})',
            r'دوره\s+12\s+ماهه\s+(\d{4})'
        ]
        for pattern in patterns:
            match = re.search(pattern, cell)
            if match:
                year = int(persian_to_english(match.group(1)))
                if year == target_year:
                    return idx, year
    return None, None

# Common label patterns for financial metrics
REVENUE_PATTERNS = [
    r'جمع\s+درآمدهای\s+عملیاتی',
    r'مجموع\s+درآمدهای\s+عملیاتی',
    r'درآمد\s+فروش\s+خالص',
    r'درآمد\s+عملیاتی',
    r'فروش\s+خالص'
]

NET_PROFIT_PATTERNS = [
    r'سود\s*\(ز[يی]ان\)\s*خالص\s*$',
    r'سود\s*خالص\s*$',
    r'زیان\s*خالص\s*$'
]

EPS_PATTERNS = [
    r'سود\s*\(ز[يی]ان\)\s*خالص\s*هر\s*سهم\s*[-–]?\s*ریال',
    r'سود\s*خالص\s*هر\s*سهم\s*[-–]?\s*ریال',
    r'زیان\s*خالص\s*هر\s*سهم\s*[-–]?\s*ریال',
    r'سود\s*\(ز[يی]ان\)\s*پایه\s*هر\s*سهم\s*[-–]?\s*ریال'
]

def match_label(label: str, patterns: list[str]) -> bool:
    """
    Checks if a normalized label matches any of the provided regex patterns.
    """
    label_norm = normalize_label(label)
    for pattern in patterns:
        if re.search(pattern, label_norm, re.IGNORECASE):
            return True
    return False

# --- New functions for extracting date components from filenames ---

def get_year_from_filename(filename: str) -> int | None:
    """
    Extracts the 4-digit Gregorian year from a filename.
    Handles both English and Persian year formats like "منتهی_به_1402" or "سال_مالی_منتهی_به_1402".
    """
    # Look for patterns like "منتهی_به_YYYY" or "سال_مالی_منتهی_به_YYYY"
    match = re.search(r"منتهی_به_([۰-۹0-9]+)", filename)
    if match:
        year_str = persian_to_english(match.group(1))
        # Ensure it's a 4-digit year, sometimes it might extract only 2 digits
        return int(year_str[:4])
    # Fallback to just finding a 4-digit number in the filename if no specific pattern
    match_simple_year = re.search(r'(\d{4})', persian_to_english(filename))
    if match_simple_year:
        return int(match_simple_year.group(1))
    return None

def get_month_from_filename(filename: str) -> int | None:
    """
    Extracts the month number (1-12) from a filename based on Persian month names.
    """
    PERSIAN_MONTHS = {
        'فروردین': 1, 'اردیبهشت': 2, 'خرداد': 3, 'تیر': 4,
        'مرداد': 5, 'شهریور': 6, 'مهر': 7, 'آبان': 8,
        'آذر': 9, 'دی': 10, 'بهمن': 11, 'اسفند': 12
    }
    for mname, mnum in PERSIAN_MONTHS.items():
        if mname in filename:
            return mnum
    return None

def get_quarter_from_filename(filename: str) -> str | None:
    """
    Extracts the quarter name from a filename based on patterns like "3 ماهه", "6 ماهه", "9 ماهه".
    """
    quarter_mapping = {3: 'بهار', 6: 'تابستان', 9: 'پاییز'}
    # Try to find "X ماهه" pattern in filename
    match = re.search(r'(\d)\s*ماهه', persian_to_english(filename))
    if match:
        period = int(match.group(1))
        return quarter_mapping.get(period)
    return None
