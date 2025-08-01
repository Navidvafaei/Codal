import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import json
import pytest
from extract_tapico_yearly import extract_yearly_from_htmls, extract_yearly_from_clean_excel

# Constants
GT_CLEAN_YEARLY_JSON = "gt_clean_tapico_yearly.json"
HTML_YEARLY_JSON = "html_tapico_yearly.json"

def test_extraction_matches_ground_truth():
    """Test that HTML extraction matches ground truth Excel data within tolerance."""
    # Extract from both sources
    gt_data = extract_yearly_from_clean_excel()
    html_data = extract_yearly_from_htmls()
    
    # Convert to dict by year for easier comparison
    gt_by_year = {entry['year']: entry for entry in gt_data}
    html_by_year = {entry['year']: entry for entry in html_data}
    
    # Find common years
    common_years = set(gt_by_year.keys()) & set(html_by_year.keys())
    assert common_years, "No common years found between ground truth and HTML extraction"
    
    # Compare each year's data
    for year in common_years:
        gt_entry = gt_by_year[year]
        html_entry = html_by_year[year]
        
        # Compare each metric with tolerance
        for key in ['revenue', 'net_profit', 'eps']:
            gt_val = gt_entry.get(key)
            html_val = html_entry.get(key)
            
            # Skip if either value is None
            if gt_val is None or html_val is None:
                continue
                
            # Compare with tolerance of 1 Rial
            assert abs(gt_val - html_val) <= 1, \
                f"Year {year}, {key}: Ground truth {gt_val} != HTML {html_val}"

def test_extraction_produces_valid_json():
    """Test that extraction produces valid JSON files."""
    # Extract from both sources
    gt_data = extract_yearly_from_clean_excel()
    html_data = extract_yearly_from_htmls()
    
    # Verify files exist and contain valid JSON
    assert os.path.exists(GT_CLEAN_YEARLY_JSON), "Ground truth JSON file not created"
    assert os.path.exists(HTML_YEARLY_JSON), "HTML extraction JSON file not created"
    
    # Verify JSON content
    with open(GT_CLEAN_YEARLY_JSON, 'r', encoding='utf-8') as f:
        gt_json = json.load(f)
    with open(HTML_YEARLY_JSON, 'r', encoding='utf-8') as f:
        html_json = json.load(f)
    
    # Verify structure
    assert isinstance(gt_json, list), "Ground truth JSON should be a list"
    assert isinstance(html_json, list), "HTML extraction JSON should be a list"
    
    # Verify each entry has required fields
    for entry in gt_json + html_json:
        assert 'year' in entry, "Each entry must have a 'year' field"
        assert isinstance(entry['year'], int), "Year must be an integer"
        for key in ['revenue', 'net_profit', 'eps']:
            if key in entry:
                assert entry[key] is None or isinstance(entry[key], (int, float)), \
                    f"Field {key} must be None, int, or float"

if __name__ == '__main__':
    pytest.main([__file__]) 