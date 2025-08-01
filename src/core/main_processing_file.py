# -*- coding: utf-8 -*-

import sqlite3
import pandas as pd
import os
import warnings
import math
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from openpyxl import load_workbook
from openpyxl.styles import Alignment, PatternFill, Font, Border, Side
from openpyxl.drawing.image import Image
import json # Added for loading companies.json
from typing import Optional, Any # Added for type hints

# Suppress specific warnings from openpyxl and pandas
warnings.filterwarnings("ignore", category=UserWarning, module='openpyxl')
warnings.filterwarnings("ignore", category=FutureWarning)

# --- Constants ---
# Path to the SQLite database.
DB_PATH = r'C:\Users\Administrator\Documents\codal_scrapper\src\db\financial_data4.db'
# Output directory for the final Excel reports.
OUTPUT_PATH = r'C:\Users\Administrator\Documents\codal_scrapper\src\core\output'
# Directory where generated charts will be saved.
CHART_DIR = r'C:\Users\Administrator\Documents\codal_scrapper\src\charts'

# Excel styling colors (ARGB format for openpyxl)
COLOR_HEADER = 'FF4472C4' # Blue
COLOR_EVEN = 'FFD9E1F2'   # Light Blue/Grey
COLOR_ODD = 'FFFFFFFF'    # White

# Excel font names
FONT_PERSIAN = 'B Nazanin'
FONT_PERSIAN_BOLD = 'B Nazanin Bold'

# Exchange rates for converting IRR to USD for different years.
# This dictionary should be updated annually or as needed.
dollar_rates = {
    1403: 450000, 1402: 380000, 1401: 250000, 1400: 210000, 1399: 170000,
    1398: 110000, 1397: 70000, 1396: 35000, 1395: 31000, 1394: 28500,
    1393: 26500, 1392: 24500, 1391: 18000, 1390: 12260
}

# Mapping of English column names to their Persian equivalents for display in Excel.
persian_names = {
    'symbol': 'نماد', 'industry': 'صنعت', 'year': 'سال', 'month': 'ماه',
    'revenue': 'درآمد تجمعی (م.ر)', 'monthly_sales': 'فروش ماهانه (م.ر)',
    'cost': 'بهای تمام شده (م.ر)', 'net_profit': 'سود خالص (م.ر)',
    'exchange_rate': 'نرخ دلار (ریال)', 'cost_ratio': 'نسبت بهای تمام شده (%)',
    'profit_margin': 'حاشیه سود خالص (%)', 'revenue_usd': 'درآمد دلاری (م.دلار)',
    'revenue_growth': 'رشد درآمد (%)', 'profit_growth': 'رشد سود خالص (%)',
    'revenue_usd_growth': 'رشد درآمد دلاری (%)'
}

# --- Global Data Loading ---
# Path to companies.json relative to the project root
# Assuming main_processing_file.py is in src/core/
# project_root_path is 'codal_scrapper/'
_current_file_dir = os.path.dirname(__file__)
_project_root_path = os.path.abspath(os.path.join(_current_file_dir, '..', '..'))
COMPANIES_JSON_PATH = os.path.join(_project_root_path, 'src', 'configs', 'companies.json')

try:
    with open(COMPANIES_JSON_PATH, 'r', encoding='utf-8') as f:
        ALL_COMPANIES_DATA = json.load(f) # ALL_COMPANIES_DATA is defined here
except Exception as e:
    print(f"ERROR: Could not load companies.json in main_processing_file.py: {e}")
    ALL_COMPANIES_DATA = {} # Initialize as empty to prevent further errors


# --- Utility Functions ---

def format_with_comma(value: Any) -> str:
    """
    Formats a numeric value with commas as thousands separators.
    Handles NaN values by returning 'N/A'.
    """
    try:
        if pd.isna(value):
            return 'N/A'
        num = int(float(value))
        return '{:,.0f}'.format(num)
    except (ValueError, TypeError):
        return str(value)

def format_percentage(value: Any) -> str:
    """
    Formats a numeric value as a percentage with two decimal places.
    Handles NaN values by returning 'N/A'.
    """
    try:
        if pd.isna(value):
            return 'N/A'
        return f"{float(value):.2f}%"
    except (ValueError, TypeError):
        return str(value)

def safe_float(value: Any) -> float | None:
    """
    Safely converts a value to a float. Handles NaN, empty strings,
    and strings with non-numeric characters by returning None.
    """
    if pd.isna(value):
        return None
    if isinstance(value, str):
        cleaned_value = ''.join(filter(lambda char: char.isdigit() or char == '.' or char == '-', str(value)))
        if not cleaned_value or cleaned_value == '-':
            return None
        try:
            return float(cleaned_value)
        except ValueError:
            return None
    elif isinstance(value, (int, float)):
        return float(value)
    return None

# --- Data Quality Check ---
def check_data_quality(df_yearly_symbol: pd.DataFrame) -> list[tuple[str, str]]:
    """
    Checks the data quality for yearly financial data of a specific symbol.
    """
    if df_yearly_symbol.empty:
        return []

    symbol = df_yearly_symbol['symbol'].iloc[0]
    # Use ALL_COMPANIES_DATA to get industry
    industry = ALL_COMPANIES_DATA.get(symbol, {}).get('industry', 'Unknown')

    subset = df_yearly_symbol.copy()
    subset['revenue'] = pd.to_numeric(subset['revenue'], errors='coerce')
    subset['cost'] = pd.to_numeric(subset['cost'], errors='coerce')

    num_missing_revenue = subset['revenue'].isna().sum() + (subset['revenue'] == 0).sum()
    num_missing_cost = subset['cost'].isna().sum() + (subset['cost'] == 0).sum()

    threshold = 5
    if num_missing_revenue > threshold or num_missing_cost > threshold:
        print(f"⚠️ Symbol {symbol}: {num_missing_revenue} invalid revenue data points, {num_missing_cost} invalid cost data points.")
        return [(symbol, industry)]
    else:
        return []

# --- Core Data Processing Functions ---

def fetch_data(db_path: str, symbol: Optional[str] = None, industry: Optional[str] = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Fetches yearly, quarterly, and monthly financial data from the SQLite database.
    """
    conn = None
    dfs = {
        'yearly': pd.DataFrame(),
        'quarterly': pd.DataFrame(),
        'monthly': pd.DataFrame()
    }
    try:
        conn = sqlite3.connect(db_path)
        conditions, params = [], {}

        if symbol:
            conditions.append("symbol = :symbol")
            params['symbol'] = symbol
        if industry:
            conditions.append("industry = :industry")
            params['industry'] = industry

        condition_str = ' AND '.join(conditions) if conditions else '1=1'
        
        base_query_filter = "WHERE year != 0"
        if condition_str != '1=1':
            base_query_filter += f" AND {condition_str}"

        queries = {
            'yearly': f'''SELECT symbol, industry, year, revenue, cost, net_profit FROM reports {base_query_filter} AND quarter IS NULL AND month IS NULL''',
            'quarterly': f'''SELECT symbol, industry, year, quarter, revenue, cost, net_profit FROM reports {base_query_filter} AND quarter IS NOT NULL AND month IS NULL''',
            'monthly': f'''SELECT symbol, industry, year, month, sales_amount AS revenue FROM reports {base_query_filter} AND month IS NOT NULL'''
        }

        for name, query in queries.items():
            try:
                dfs[name] = pd.read_sql_query(query, conn, params=params)
            except pd.io.sql.DatabaseError as e:
                print(f"❌ SQL Error for '{name}' query: {e}")
                if name == 'yearly':
                    cols = ['symbol', 'industry', 'year', 'revenue', 'cost', 'net_profit']
                elif name == 'quarterly':
                    cols = ['symbol', 'industry', 'year', 'quarter', 'revenue', 'cost', 'net_profit']
                elif name == 'monthly':
                    cols = ['symbol', 'industry', 'year', 'month', 'revenue']
                dfs[name] = pd.DataFrame(columns=cols)
    except sqlite3.Error as e:
        print(f"❌ Database connection error: {e}")
    finally:
        if conn:
            conn.close()
    return dfs.get('yearly'), dfs.get('quarterly'), dfs.get('monthly')

def calculate_yearly_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculates various financial metrics for yearly data.
    """
    if df.empty:
        return df.copy()

    df_calc = df.copy()

    for col in ['revenue', 'cost', 'net_profit']:
        if col in df_calc.columns:
            df_calc[col] = pd.to_numeric(df_calc[col], errors='coerce')

    df_calc['year'] = pd.to_numeric(df_calc['year'], errors='coerce').astype('Int64')

    df_calc.dropna(subset=['year', 'revenue'], inplace=True)

    if df_calc.empty:
        return df_calc

    df_calc['exchange_rate'] = df_calc['year'].map(dollar_rates)

    df_calc['cost_ratio'] = (df_calc['cost'] / df_calc['revenue'].replace(0, pd.NA)).fillna(0) * 100

    df_calc['profit_margin'] = (df_calc['net_profit'] / df_calc['revenue'].replace(0, pd.NA)).fillna(0) * 100

    df_calc['revenue_usd'] = df_calc.apply(
        lambda row: (row['revenue'] / row['exchange_rate']) * 1_000_000
        if pd.notna(row['exchange_rate']) and row['exchange_rate'] != 0 and pd.notna(row['revenue'])
        else pd.NA,
        axis=1
    )

    df_calc.sort_values(['symbol', 'year'], inplace=True)

    df_calc['revenue_growth'] = df_calc.groupby('symbol')['revenue'].pct_change().fillna(0) * 100
    df_calc['profit_growth'] = df_calc.groupby('symbol')['net_profit'].pct_change().fillna(0) * 100
    df_calc['revenue_usd_growth'] = df_calc.groupby('symbol')['revenue_usd'].pct_change().fillna(0) * 100

    numeric_cols = df_calc.select_dtypes(include='number').columns.difference(['year'])
    df_calc[numeric_cols] = df_calc[numeric_cols].round(2)

    return df_calc

def process_monthly_data(df_monthly: pd.DataFrame) -> pd.DataFrame:
    """
    Processes raw monthly sales data to calculate actual monthly sales amounts.
    """
    if df_monthly.empty:
        return df_monthly.copy()

    df_m = df_monthly.copy()

    df_m['revenue'] = pd.to_numeric(df_m['revenue'], errors='coerce')
    df_m['year'] = pd.to_numeric(df_m['year'], errors='coerce').astype('Int64')
    df_m['month'] = pd.to_numeric(df_m['month'], errors='coerce').astype('Int64')

    df_m.dropna(subset=['year', 'month', 'revenue'], inplace=True)

    if df_m.empty:
        return df_m

    df_m.sort_values(['symbol', 'year', 'month'], inplace=True)

    df_m['monthly_sales'] = df_m.groupby(['symbol', 'year'])['revenue'].diff()
    
    df_m.loc[df_m['month'] == 1, 'monthly_sales'] = df_m['revenue']

    df_m['monthly_sales'] = df_m['monthly_sales'].apply(lambda x: x if pd.isna(x) or x >= 0 else 0)
    
    df_m.fillna({'monthly_sales': 0}, inplace=True)
    
    df_m['monthly_sales'] = df_m['monthly_sales'].round(2)

    return df_m[['symbol', 'industry', 'year', 'month', 'monthly_sales']]

def calculate_cagr(df_symbol_yearly: pd.DataFrame, metric: str) -> float | None:
    """
    Calculates the Compound Annual Growth Rate (CAGR) for a given financial metric.
    """
    if df_symbol_yearly.empty or metric not in df_symbol_yearly.columns:
        return None

    df_filtered = df_symbol_yearly.dropna(subset=[metric, 'year']).sort_values('year')
    df_filtered = df_filtered[pd.to_numeric(df_filtered[metric], errors='coerce') > 0]

    if len(df_filtered) < 2:
        return None

    start_value = df_filtered[metric].iloc[0]
    end_value = df_filtered[metric].iloc[-1]
    start_year = df_filtered['year'].iloc[0]
    end_year = df_filtered['year'].iloc[-1]

    num_years = end_year - start_year

    if num_years <= 0 or start_value <= 0:
        return None

    try:
        cagr = ((end_value / start_value) ** (1 / num_years)) - 1
        return round(cagr * 100, 2)
    except (ZeroDivisionError, ValueError, OverflowError):
        return None

def calculate_industry_averages(df_industry_yearly_calc: pd.DataFrame, metrics: list[str]) -> dict[str, float | None]:
    """
    Calculates the average of specified financial metrics for the latest year
    across all companies within a given industry.
    """
    averages = {metric: None for metric in metrics}
    if df_industry_yearly_calc.empty:
        return averages

    latest_year = df_industry_yearly_calc['year'].max()
    if pd.isna(latest_year):
        return averages

    latest_industry_data = df_industry_yearly_calc[df_industry_yearly_calc['year'] == latest_year].copy()

    if latest_industry_data.empty:
        return averages

    for metric in metrics:
        if metric in latest_industry_data.columns:
            numeric_col = pd.to_numeric(latest_industry_data[metric], errors='coerce')
            valid_mean = numeric_col.mean(skipna=True)
            averages[metric] = round(valid_mean, 2) if pd.notna(valid_mean) else None
        else:
            averages[metric] = None

    return averages

def generate_warnings(row: pd.Series | dict) -> str:
    """
    Generates textual warnings or status messages based on the latest financial
    performance of a company.
    """
    warnings_list = []
    
    revenue_growth = safe_float(row.get('revenue_growth'))
    profit_growth = safe_float(row.get('profit_growth'))
    profit_margin = safe_float(row.get('profit_margin'))

    if revenue_growth is not None:
        if revenue_growth < 0:
            warnings_list.append(f"📉 Revenue Decline ({revenue_growth:.1f}%)")
        elif revenue_growth > 50:
            warnings_list.append(f"🚀 Strong Revenue Growth ({revenue_growth:.1f}%)")
    
    if profit_growth is not None:
        if profit_growth < -10:
            warnings_list.append(f"🔻 Profit Decline ({profit_growth:.1f}%)")
        elif profit_growth > 70:
            warnings_list.append(f"✨ Excellent Profit Growth ({profit_growth:.1f}%)")
    
    if profit_margin is not None:
        if profit_margin < 5 and profit_margin >= 0:
            warnings_list.append(f"Small Profit Margin ({profit_margin:.1f}%)")
        elif profit_margin < 0:
            warnings_list.append(f"Operating at a Loss ({profit_margin:.1f}%)")
    
    if not warnings_list:
        return "Normal Status"
    else:
        return " | ".join(warnings_list[:3]) + ('...' if len(warnings_list) > 3 else '')

def generate_ranking(df_industry_yearly_calc: pd.DataFrame, target_symbol: str) -> dict[str, Any]:
    """
    Calculates the ranking of the target symbol within its industry.
    """
    rankings = {}
    
    if df_industry_yearly_calc.empty or target_symbol not in df_industry_yearly_calc['symbol'].values:
        return rankings
    
    latest_year = df_industry_yearly_calc['year'].max()
    latest_data = df_industry_yearly_calc[df_industry_yearly_calc['year'] == latest_year].copy()
    
    for col in ['revenue', 'revenue_growth', 'profit_margin']:
        latest_data[col] = latest_data[col].replace([np.inf, -np.inf], np.nan)
    
    valid_data_for_ranking = latest_data.dropna(subset=['revenue', 'revenue_growth', 'profit_margin'])
    valid_symbols = valid_data_for_ranking['symbol'].unique()
    total_valid_symbols = len(valid_symbols)
    
    if total_valid_symbols < 2 or target_symbol not in valid_symbols:
        return rankings
    
    rankings['total_symbols'] = total_valid_symbols
    
    def get_rank_and_top(df_sorted: pd.DataFrame, metric_col: str, symbol: str):
        if symbol in df_sorted['symbol'].values:
            rank = df_sorted.index.get_loc(
                df_sorted[df_sorted['symbol'] == symbol].index[0]
            ) + 1
            top_performer = df_sorted.iloc[0]['symbol']
            return rank, top_performer
        return 'N/A', 'N/A'

    revenue_ranked = latest_data.dropna(subset=['revenue']).sort_values('revenue', ascending=False).reset_index(drop=True)
    rankings['revenue'], rankings['revenue_top'] = get_rank_and_top(revenue_ranked, 'revenue', target_symbol)
    
    growth_ranked = latest_data.dropna(subset=['revenue_growth']).sort_values('revenue_growth', ascending=False).reset_index(drop=True)
    rankings['revenue_growth'], rankings['revenue_growth_top'] = get_rank_and_top(growth_ranked, 'revenue_growth', target_symbol)
    
    margin_ranked = latest_data.dropna(subset=['profit_margin']).sort_values('profit_margin', ascending=False).reset_index(drop=True)
    rankings['profit_margin'], rankings['profit_margin_top'] = get_rank_and_top(margin_ranked, 'profit_margin', target_symbol)
    
    return rankings

# --- Output Generation Functions ---

def generate_summary_text(
    symbol_data_latest: pd.Series | dict | None,
    cagr_results: dict,
    warnings_latest: str,
    industry_averages: dict,
    ranking_results: dict,
    symbol: str,
    industry: str
) -> str:
    """
    Generates a comprehensive summary text for a company's financial performance.
    """
    if symbol_data_latest is None or (isinstance(symbol_data_latest, pd.Series) and symbol_data_latest.empty):
        return f"❌ Latest year's data not found for symbol **{symbol}**."

    if isinstance(symbol_data_latest, pd.Series):
        latest_row = symbol_data_latest.to_dict()
    elif isinstance(symbol_data_latest, dict):
        latest_row = symbol_data_latest
    else:
        return f"❌ Invalid data format for latest year's data for symbol **{symbol}**."

    year = latest_row.get('year', 'N/A')
    revenue = latest_row.get('revenue')
    net_profit = latest_row.get('net_profit')
    profit_margin = latest_row.get('profit_margin')
    revenue_growth = latest_row.get('revenue_growth')
    profit_growth = latest_row.get('profit_growth')
    revenue_usd = latest_row.get('revenue_usd')

    industry_pm = industry_averages.get('profit_margin')
    industry_rg = industry_averages.get('revenue_growth')
    industry_pg = industry_averages.get('profit_growth')

    summary = f"📊 **خلاصه وضعیت نماد: {symbol} ({industry}) - سال {year}**\n\n"

    summary += f"▪ درآمد: {format_with_comma(revenue)} م.ر ({format_percentage(revenue_growth)} رشد) "
    summary += f"[صنعت: {format_percentage(industry_rg)}]\n" if industry_rg is not None else "\n"

    summary += f"▪ سود خالص: {format_with_comma(net_profit)} م.ر ({format_percentage(profit_growth)} رشد) "
    summary += f"[صنعت: {format_percentage(industry_pg)}]\n" if industry_pg is not None else "\n"

    summary += f"▪ حاشیه سود خالص: {format_percentage(profit_margin)} "
    summary += f"[صنعت: {format_percentage(industry_pm)}]\n" if industry_pm is not None else "\n"

    summary += f"▪ درآمد دلاری: {format_with_comma(revenue_usd)}  دلار\n"
    summary += f"🚦 وضعیت: {warnings_latest}\n\n"

    summary += f"📈 **نرخ رشد مرکب سالانه (CAGR):**\n"
    summary += f"   - درآمد: {format_percentage(cagr_results.get('revenue'))}\n"
    summary += f"   - سود خالص: {format_percentage(cagr_results.get('net_profit'))}\n\n"

    if ranking_results and ranking_results.get('total_symbols', 0) > 1:
        total_ranked_symbols = ranking_results['total_symbols']
        summary += f"🏆 **رتبه در صنعت ({total_ranked_symbols} نماد):**\n"
        summary += f"   - درآمد: {ranking_results.get('revenue', 'N/A')} (برتر: {ranking_results.get('revenue_top', 'N/A')})\n"
        summary += f"   - رشد درآمد: {ranking_results.get('revenue_growth', 'N/A')} (برتر: {ranking_results.get('revenue_growth_top', 'N/A')})\n"
        summary += f"   - حاشیه سود: {ranking_results.get('profit_margin', 'N/A')} (برتر: {ranking_results.get('profit_margin_top', 'N/A')})\n"
    else:
        summary += "ℹ️ Not enough industry data for ranking.\n"

    return summary

def generate_charts(df_yearly_calc: pd.DataFrame, symbol: str) -> dict[str, str]:
    """
    Generates interactive financial charts using Plotly and saves them as PNG images.
    Returns a dictionary of paths to the generated chart images.
    """
    os.makedirs(CHART_DIR, exist_ok=True)
    chart_paths = {}

    df_symbol = df_yearly_calc[df_yearly_calc['symbol'] == symbol].copy()

    if df_symbol.empty or len(df_symbol) < 2:
        print(f"⚠️ Insufficient data to plot yearly charts for symbol {symbol}.")
        return chart_paths

    df_symbol = df_symbol[
        (df_symbol['revenue'].notna()) & (df_symbol['revenue'] > 0) &
        (df_symbol['net_profit'].notna()) & (df_symbol['net_profit'] != 0)
    ].sort_values('year')

    if df_symbol.empty:
        print(f"⚠️ No plottable data remaining for symbol {symbol} after filtering.")
        return chart_paths

    years = df_symbol['year'].astype(str)

    # --- Chart 1: Yearly Revenue Trend (IRR and USD) ---
    fig1 = go.Figure()
    fig1.add_trace(go.Bar(x=years, y=df_symbol['revenue'], name='Revenue (Million IRR)', marker_color='royalblue'))
    fig1.add_trace(go.Scatter(x=years, y=df_symbol['revenue_usd'], name='Revenue (Million USD)', yaxis='y2',
                              mode='lines+markers', line=dict(dash='dash', color='crimson')))

    fig1.update_layout(
        title=f'Yearly Revenue Trend for {symbol}',
        xaxis=dict(title='Year'),
        yaxis=dict(title='Revenue (Million IRR)', showgrid=True),
        yaxis2=dict(title='Revenue (Million USD)', overlaying='y', side='right'),
        legend=dict(x=0.01, y=1.1, orientation='h'),
        height=500,
        template="plotly_white"
    )

    path1 = os.path.join(CHART_DIR, f'{symbol}_revenue_trend.png')
    try:
        fig1.write_image(path1, scale=2)
        chart_paths['yearly_revenue'] = path1 # Corrected key
    except Exception as e:
        print(f"❌ Error saving revenue chart: {e}")

    # --- Chart 2: Net Profit and Profit Margin Trend ---
    fig2 = go.Figure()
    fig2.add_trace(go.Bar(x=years, y=df_symbol['net_profit'], name='Net Profit (Million IRR)', marker_color='green'))
    fig2.add_trace(go.Scatter(x=years, y=df_symbol['profit_margin'], name='Profit Margin (%)', yaxis='y2',
                              mode='lines+markers', line=dict(dash='dot', color='purple')))

    fig2.update_layout(
        title=f'Profit & Margin Trend for {symbol}',
        xaxis=dict(title='Year'),
        yaxis=dict(title='Net Profit (Million IRR)', showgrid=True),
        yaxis2=dict(title='Profit Margin (%)', overlaying='y', side='right'),
        legend=dict(x=0.01, y=1.1, orientation='h'),
        height=500,
        template="plotly_white"
    )

    path2 = os.path.join(CHART_DIR, f'{symbol}_profit_trend.png')
    try:
        fig2.write_image(path2, scale=2)
        chart_paths['yearly_profit'] = path2 # Corrected key
    except Exception as e:
        print(f"❌ Error saving profit chart: {e}")

    # --- Chart 3: Growth Rates Trend ---
    fig3 = go.Figure()
    fig3.add_trace(go.Scatter(x=years, y=df_symbol['revenue_growth'], name='Revenue Growth (%)',
                              mode='lines+markers', marker_symbol='triangle-up', line_color='orange'))
    fig3.add_trace(go.Scatter(x=years, y=df_symbol['profit_growth'], name='Net Profit Growth (%)',
                              mode='lines+markers', marker_symbol='triangle-down', line_color='cyan'))

    fig3.update_layout(
        title=f'Growth Trend for {symbol}',
        xaxis=dict(title='Year'),
        yaxis=dict(title='Growth Rate (%)'),
        height=500,
        legend=dict(x=0.01, y=1.1, orientation='h'),
        template="plotly_white"
    )

    path3 = os.path.join(CHART_DIR, f'{symbol}_growth_trend.png')
    try:
        fig3.write_image(path3, scale=2)
        chart_paths['yearly_growth'] = path3 # Corrected key
    except Exception as e:
        print(f"❌ Error saving growth chart: {e}")

    print(f"✅ نمودارها با Plotly ذخیره شدند:\n- {path1}\n- {path2}\n- {path3}")

    return chart_paths


def enrich_data_for_excel(df):
    if df.empty: return df.copy()
    df_enriched = df.copy()
    if 'warnings' in df_enriched.columns: df_enriched = df_enriched.drop(columns=['warnings'])
    percent_cols = ['cost_ratio', 'profit_margin', 'revenue_growth', 'profit_growth', 'revenue_usd_growth']
    for col in percent_cols:
        if col in df_enriched.columns: df_enriched[col] = df_enriched[col].apply(format_percentage)
    numeric_cols = df_enriched.select_dtypes(include='number').columns
    comma_cols = [col for col in numeric_cols if col not in ['year', 'month'] + percent_cols]
    for col in comma_cols:
        if col in df_enriched.columns: df_enriched[col] = df_enriched[col].apply(format_with_comma)
    df_enriched.fillna('N/A', inplace=True)
    return df_enriched

def rename_columns(df):
    if df.empty: return df.copy()
    return df.rename(columns={col: persian_names.get(col, col) for col in df.columns if col in persian_names})

def write_to_excel(
    df_yearly_enriched: pd.DataFrame,
    df_quarterly_enriched: pd.DataFrame,
    df_monthly_enriched: pd.DataFrame,
    output_path: str,
    chart_paths: dict
):
    try:
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            if not df_yearly_enriched.empty: rename_columns(df_yearly_enriched).to_excel(writer, sheet_name='Yearly Report', index=False)
            if not df_quarterly_enriched.empty: rename_columns(df_quarterly_enriched).to_excel(writer, sheet_name='Quarterly Report', index=False)
            if not df_monthly_enriched.empty:
                cols_to_write = ['symbol', 'industry', 'year', 'month', 'monthly_sales']
                valid_cols = [col for col in cols_to_write if col in df_monthly_enriched.columns]
                rename_columns(df_monthly_enriched[valid_cols]).to_excel(writer, sheet_name='Monthly Report', index=False)
        
        wb = load_workbook(output_path)

        header_fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type='solid')
        even_fill = PatternFill(start_color=COLOR_EVEN, end_color=COLOR_EVEN, fill_type='solid')
        odd_fill = PatternFill(start_color=COLOR_ODD, end_color=COLOR_ODD, fill_type='solid')
        thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
        header_font = Font(name=FONT_PERSIAN_BOLD, size=12, color='FFFFFF', bold=True)
        cell_font = Font(name=FONT_PERSIAN, size=11)
        center_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            if ws.max_row <= 0:
                continue
            
            ws.sheet_view.rightToLeft = True

            for cell in ws[1]:
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = center_alignment
                cell.border = thin_border
            
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
                for cell in row:
                    cell.alignment = center_alignment
                    cell.font = cell_font
                    cell.border = thin_border
                    cell.fill = even_fill if cell.row % 2 == 0 else odd_fill
            
            for col in ws.columns:
                max_length = 0
                column = col[0].column_letter
                for cell in col:
                    try:
                        cell_len = len(str(cell.value))
                        max_length = max(max_length, cell_len)
                    except:
                        pass
                adjusted_width = (max_length + 3) * 1.2
                ws.column_dimensions[column].width = max(adjusted_width, 15)
            
            # Embed yearly chart in the 'Yearly Report' sheet
            # Check for specific chart keys returned by generate_charts
            if sheet_name == 'Yearly Report' and 'yearly_revenue' in chart_paths: # Use 'yearly_revenue' key
                img_path = chart_paths['yearly_revenue'] # Get the path for the revenue chart
                if os.path.exists(img_path):
                    try:
                        img = Image(img_path)
                        img.width = 950
                        img.height = 500
                        anchor_cell = f'A{ws.max_row + 3}'
                        ws.add_image(img, anchor_cell)
                        print(f"✅ Yearly revenue chart added to sheet '{sheet_name}'.")
                    except Exception as e:
                        print(f"❌ Error adding yearly revenue chart to Excel: {e}")
        
        wb.save(output_path)
        print(f"\n✅ Excel report saved successfully:\n📂 {os.path.abspath(output_path)}")
    except Exception as e:
        print(f"❌ Error writing Excel file: {e}")

# --- Main Function ---

def main(symbol: str) -> tuple[str, dict, str | None]:
    """
    Main function to process financial data for a given symbol,
    generate summaries, charts, and an Excel report.
    """
    if not symbol:
        print("❌ No symbol provided.")
        return "❌ No symbol provided.", {}, None

    print(f"🔍 در حال واکشی داده‌ها برای نماد {symbol}...")
    df_yearly, df_quarterly, df_monthly = fetch_data(DB_PATH, symbol=symbol)

    if df_yearly.empty:
        print(f"⚠️ No yearly data found for symbol {symbol}.")
        summary_text = f"❌ Unfortunately, no yearly data was found for **{symbol}** in the database."
        return summary_text, {}, None
    else:
        print(f"🔍 در حال بررسی کیفیت داده‌های سالانه برای {symbol}...")
        not_ready_info = check_data_quality(df_yearly)

        if not_ready_info:
            failed_symbol, failed_industry = not_ready_info[0]
            error_message = (
                f"❌ **Data quality for symbol {failed_symbol} ({failed_industry}) is insufficient.**\n\n"
                f" Please enter another symbol."
            )
            print(f"❌ Data quality check failed for {failed_symbol}.")
            return error_message, {}, None
        else:
            print(f"✅ Yearly data quality for {symbol} is sufficient. Data for year 1402 has been reviewed.")

    industry = ALL_COMPANIES_DATA.get(symbol, {}).get('industry', 'Unknown')
    print(f"🏭 Industry for symbol {symbol}: {industry}")

    print(f"🔍 در حال واکشی داده‌های صنعت {industry}...")
    df_industry_yearly, _, _ = fetch_data(DB_PATH, industry=industry)

    print("⚙ در حال محاسبه متریک‌های سالانه...")
    df_yearly_calc = calculate_yearly_metrics(df_yearly)
    df_industry_yearly_calc = calculate_yearly_metrics(df_industry_yearly)

    if df_yearly_calc.empty:
        print(f"⚠️ No sufficient valid data for calculating yearly metrics for symbol {symbol} after processing.")
        summary_text = f"❌ No sufficient valid data for calculating yearly metrics for **{symbol}**."
        return summary_text, {}, None

    df_monthly_calc = pd.DataFrame()
    if not df_monthly.empty:
        print("📅 در حال پردازش داده‌های ماهانه...")
        df_monthly_calc = process_monthly_data(df_monthly)

    symbol_data_latest = df_yearly_calc[df_yearly_calc['symbol'] == symbol].sort_values('year', ascending=True).iloc[-1] if not df_yearly_calc.empty else None

    cagr_results = {}
    if symbol_data_latest is not None:
        df_symbol_only = df_yearly_calc[df_yearly_calc['symbol'] == symbol]
        cagr_results['revenue'] = calculate_cagr(df_symbol_only, 'revenue')
        cagr_results['net_profit'] = calculate_cagr(df_symbol_only, 'net_profit')

    industry_metrics_to_avg = ['profit_margin', 'revenue_growth', 'profit_growth']
    industry_averages = calculate_industry_averages(df_industry_yearly_calc, industry_metrics_to_avg)

    warnings_latest = generate_warnings(symbol_data_latest) if symbol_data_latest is not None else "N/A"
    ranking_results = generate_ranking(df_industry_yearly_calc, symbol)
    print("Ranking Results:", ranking_results)

    print("📝 در حال تولید خلاصه متنی...")
    summary_text = generate_summary_text(symbol_data_latest, cagr_results, warnings_latest, industry_averages, ranking_results, symbol, industry)
    print("\n--- خلاصه وضعیت ---")
    print(summary_text)
    print("-------------------\n")

    print("📊 در حال تولید نمودار سالانه...")
    # generate_charts now returns {'yearly_revenue': path1, 'yearly_profit': path2, 'yearly_growth': path3}
    chart_paths = generate_charts(df_yearly_calc, symbol) 

    print("💅 در حال آماده‌سازی داده‌ها برای اکسل...")
    df_yearly_enriched = enrich_data_for_excel(df_yearly_calc[df_yearly_calc['symbol'] == symbol])
    df_quarterly_enriched = enrich_data_for_excel(df_quarterly[df_quarterly['symbol'] == symbol])
    df_monthly_enriched = enrich_data_for_excel(df_monthly_calc[df_monthly_calc['symbol'] == symbol])
    output_filename = f"{symbol}_financial_report.xlsx"
    output_path = os.path.join(OUTPUT_PATH, output_filename)
    write_to_excel(df_yearly_enriched, df_quarterly_enriched, df_monthly_enriched, output_path, chart_paths)

    return summary_text, chart_paths, output_filename

# Example usage (for testing or direct execution)
if __name__ == "__main__":
    print("Run `main(symbol)` from another script or provide a symbol here for testing.")

