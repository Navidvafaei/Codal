import unittest
from bs4 import BeautifulSoup
import os

class TestFinancialStatements(unittest.TestCase):
    def setUp(self):
        # Path to the test HTML file
        self.test_file_path = "../codal_reportsoutputs/استخراج کانه‌های فلزی/reports_اپال/yearly/yearly_report_1_صورتهای_مالی_تلفیقی_سال_مالی_منتهی_به_۱۴۰۳۱۰۳۰_حسابرسی_شده.html"
        
        # Expected values from the financial statements
        self.expected_values = {
            'dividend_income': 34443161,
            'guaranteed_profit_income': 0,
            'investment_sales_profit': 115892,
            'investment_value_change': 0,
            'other_income': 9618400,
            'total_operating_income': 44177453,
            'salary_expenses': -278733,
            'impairment_loss': 0,
            'depreciation': -21329,
            'rent_expense': -64574,
            'other_expenses': -8805917,
            'total_operating_expenses': -9170553,
            'operating_profit': 35006900,
            'financial_expenses': -522480,
            'other_non_operating': 41669,
            'profit_before_tax': 34526089,
            'current_tax': 0,
            'prior_tax': 0,
            'net_profit_continuing': 34526089,
            'net_profit_discontinued': 0,
            'net_profit': 34526089,
            'operating_eps': 1745,
            'non_operating_eps': -18,
            'total_eps': 1727,
            'capital': 20000000
        }

    def test_file_exists(self):
        """Test if the financial statement file exists"""
        self.assertTrue(os.path.exists(self.test_file_path), "Financial statement file not found")

    def test_extract_financial_data(self):
        """Test extraction of financial data from HTML"""
        with open(self.test_file_path, 'r', encoding='utf-8') as file:
            soup = BeautifulSoup(file.read(), 'html.parser')
            
            # Find all cells in the financial table
            cells = soup.find_all('td', {'class': ['dynamic_comp', '']})
            
            # Helper function to find value by row description
            def find_value_by_description(description):
                print(f"\nSearching for: {description}")
                def normalize(text):
                    return ''.join(text.split()) if text else ''
                cell = soup.find(lambda tag: tag.name in ['td', 'th'] and normalize(tag.text) == normalize(description))
                if cell:
                    print(f"Found cell with text: {cell.text}")
                    row = cell.find_parent('tr')
                    if row:
                        tds = row.find_all('td')
                        for idx, td in enumerate(tds):
                            if td == cell and idx + 1 < len(tds):
                                value_cell = tds[idx + 1]
                                print(f"Found value cell with text: {value_cell.text}")
                                value_text = value_cell.text.strip().replace(',', '')
                                if value_text == '--' or value_text == '':
                                    print("Value is empty or '--'")
                                    return None
                                try:
                                    value = int(float(value_text))
                                    print(f"Extracted value: {value}")
                                    return value
                                except ValueError as e:
                                    print(f"Value conversion error: {e}")
                                    return None
                        print("No value cell found after description cell in the same row")
                    else:
                        print("No parent <tr> found for the cell")
                else:
                    print("No cell found with the description")
                return None

            # Extract and validate each financial metric
            for key, expected_value in self.expected_values.items():
                # Map keys to Persian descriptions
                description_map = {
                    'dividend_income': 'درآمد سود سهام',
                    'guaranteed_profit_income': 'درآمد سود تضمین شده',
                    'investment_sales_profit': 'سود (زیان) فروش سرمایه گذاریها',
                    'investment_value_change': 'سود (زیان) تغییر ارزش سرمایه گذاریها',
                    'other_income': 'سایر درآمدها',
                    'total_operating_income': 'جمع درآمدهای عملیاتی',
                    'salary_expenses': 'هزینه‌های حقوق، دستمزد و مزایا',
                    'impairment_loss': 'زیان کاهش ارزش دریافتنی‌ها',
                    'depreciation': 'هزینه استهلاک',
                    'rent_expense': 'هزینه اجاره',
                    'other_expenses': 'سایر هزینه‌ها',
                    'total_operating_expenses': 'جمع هزینه های عملیاتی',
                    'operating_profit': 'سود (زیان) عملیاتی',
                    'financial_expenses': 'هزینه‌های مالی',
                    'other_non_operating': 'سایر درآمدها و هزینه‌های غیرعملیاتی',
                    'profit_before_tax': 'سود (زیان) عملیات در حال تداوم قبل از مالیات',
                    'current_tax': 'سال جاری',
                    'prior_tax': 'سال‌های قبل',
                    'net_profit_continuing': 'سود (زیان) خالص عملیات در حال تداوم',
                    'net_profit_discontinued': 'سود (زیان) خالص عملیات متوقف شده',
                    'net_profit': 'سود (زیان) خالص',
                    'operating_eps': 'عملیاتی (ریال)',
                    'non_operating_eps': 'غیرعملیاتی (ریال)',
                    'total_eps': 'ناشی از عملیات در حال تداوم',
                    'capital': 'سرمایه'
                }

                value = find_value_by_description(description_map[key])
                if value is not None:
                    self.assertEqual(value, expected_value, 
                                   f"Mismatch in {key}: Expected {expected_value}, got {value}")
                else:
                    self.fail(f"Could not find value for {key} ({description_map[key]})")

    def test_calculations(self):
        """Test financial calculations and relationships"""
        with open(self.test_file_path, 'r', encoding='utf-8') as file:
            soup = BeautifulSoup(file.read(), 'html.parser')
            
            # Helper function to find value by row description
            def find_value_by_description(description):
                cell = soup.find('td', string=lambda x: x and description in x)
                if cell:
                    value_cell = cell.find_next('td')
                    if value_cell and value_cell.text.strip():
                        try:
                            return int(value_cell.text.strip())
                        except ValueError:
                            return None
                return None

            # Test total operating income calculation
            dividend = find_value_by_description('درآمد سود سهام')
            guaranteed = find_value_by_description('درآمد سود تضمین شده')
            investment_sales = find_value_by_description('سود (زیان) فروش سرمایه گذاریها')
            investment_value = find_value_by_description('سود (زیان) تغییر ارزش سرمایه گذاریها')
            other_income = find_value_by_description('سایر درآمدها')
            total_income = find_value_by_description('جمع درآمدهای عملیاتی')
            
            if all(v is not None for v in [dividend, guaranteed, investment_sales, 
                                         investment_value, other_income, total_income]):
                self.assertEqual(total_income, dividend + guaranteed + investment_sales + 
                               investment_value + other_income,
                               "Total operating income calculation mismatch")

            # Test total operating expenses calculation
            salary = find_value_by_description('هزینه‌های حقوق، دستمزد و مزایا')
            impairment = find_value_by_description('زیان کاهش ارزش دریافتنی‌ها')
            depreciation = find_value_by_description('هزینه استهلاک')
            rent = find_value_by_description('هزینه اجاره')
            other_exp = find_value_by_description('سایر هزینه‌ها')
            total_expenses = find_value_by_description('جمع هزینه های عملیاتی')
            
            if all(v is not None for v in [salary, impairment, depreciation, 
                                         rent, other_exp, total_expenses]):
                self.assertEqual(total_expenses, salary + impairment + depreciation + 
                               rent + other_exp,
                               "Total operating expenses calculation mismatch")

            # Test operating profit calculation
            operating_profit = find_value_by_description('سود (زیان) عملیاتی')
            if all(v is not None for v in [total_income, total_expenses, operating_profit]):
                self.assertEqual(operating_profit, total_income + total_expenses,
                               "Operating profit calculation mismatch")

            # Test profit before tax calculation
            financial_exp = find_value_by_description('هزینه‌های مالی')
            other_non_op = find_value_by_description('سایر درآمدها و هزینه‌های غیرعملیاتی')
            profit_before_tax = find_value_by_description('سود (زیان) عملیات در حال تداوم قبل از مالیات')
            
            if all(v is not None for v in [operating_profit, financial_exp, 
                                         other_non_op, profit_before_tax]):
                self.assertEqual(profit_before_tax, operating_profit + financial_exp + other_non_op,
                               "Profit before tax calculation mismatch")

            # Test net profit calculation
            current_tax = find_value_by_description('سال جاری')
            prior_tax = find_value_by_description('سال‌های قبل')
            net_profit = find_value_by_description('سود (زیان) خالص')
            
            if all(v is not None for v in [profit_before_tax, current_tax, 
                                         prior_tax, net_profit]):
                self.assertEqual(net_profit, profit_before_tax + current_tax + prior_tax,
                               "Net profit calculation mismatch")

if __name__ == '__main__':
    unittest.main() 