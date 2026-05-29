#!/usr/bin/env python3
"""
ETL Script 2 - Clean and Transform
====================================
Reads raw CSVs from data/raw/, cleans and standardizes them,
computes derived metrics, and saves to data/clean/.

Key transformations:
- Year standardization ('Mar-24' -> 'Mar 2024', 'TTM' preserved)
- Analysis table string parsing ("10 Years: 11%" -> period + value)
- NULL handling (string 'NULL'/'Null' -> NaN)
- Company name cleaning (strip whitespace, \\r\\n)
- Sector classification for all 100 companies
- Computed financial metrics (D/E, margins, coverage ratios, etc.)

Usage:
    python etl/02_clean_and_transform.py
"""

import os
import re
import sys
import warnings
import numpy as np
import pandas as pd
from pathlib import Path

warnings.filterwarnings('ignore')

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / 'data' / 'raw'
CLEAN_DATA_DIR = PROJECT_ROOT / 'data' / 'clean'


# ============================================================
# SECTOR CLASSIFICATION for Nifty 100 companies
# ============================================================
SECTOR_MAPPING = {
    # IT Services
    'TCS': 'IT', 'INFY': 'IT', 'WIPRO': 'IT', 'HCLTECH': 'IT',
    'TECHM': 'IT', 'LTIM': 'IT', 'PERSISTENT': 'IT', 'COFORGE': 'IT',
    # Banking
    'HDFCBANK': 'Banking', 'ICICIBANK': 'Banking', 'AXISBANK': 'Banking',
    'SBIN': 'Banking', 'KOTAKBANK': 'Banking', 'BANKBARODA': 'Banking',
    'INDUSINDBK': 'Banking', 'PNB': 'Banking', 'CANBK': 'Banking',
    'IDFCFIRSTB': 'Banking', 'FEDERALBNK': 'Banking', 'AUBANK': 'Banking',
    # NBFC / Finance
    'BAJFINANCE': 'NBFC', 'BAJAJFINSV': 'NBFC', 'SHRIRAMFIN': 'NBFC',
    'CHOLAFIN': 'NBFC', 'MUTHOOTFIN': 'NBFC', 'M&MFIN': 'NBFC',
    'POONAWALLA': 'NBFC',
    # Insurance
    'SBILIFE': 'Insurance', 'HDFCLIFE': 'Insurance',
    'ICICIPRULI': 'Insurance', 'LICI': 'Insurance',
    # Energy / Oil & Gas
    'RELIANCE': 'Energy', 'ONGC': 'Energy', 'IOC': 'Energy',
    'BPCL': 'Energy', 'GAIL': 'Energy', 'PETRONET': 'Energy',
    # Power & Utilities
    'NTPC': 'Power', 'POWERGRID': 'Power', 'TATAPOWER': 'Power',
    'ADANIPOWER': 'Power', 'ADANIGREEN': 'Power', 'ADANIENSOL': 'Power',
    'NHPC': 'Power', 'JSWENERGY': 'Power',
    # Ports & Infrastructure
    'ADANIPORTS': 'Infrastructure', 'DLF': 'Infrastructure',
    'GODREJPROP': 'Infrastructure',
    # Adani Group - Diversified
    'ATGL': 'Energy', 'ADANIENT': 'Conglomerate',
    # Metals & Mining
    'TATASTEEL': 'Metals', 'JSWSTEEL': 'Metals', 'HINDALCO': 'Metals',
    'VEDL': 'Metals', 'COALINDIA': 'Metals', 'NMDC': 'Metals',
    # Cement
    'ULTRACEMCO': 'Cement', 'AMBUJACEM': 'Cement', 'SHREECEM': 'Cement',
    'ACC': 'Cement',
}


# Sector mapping continued
SECTOR_MAPPING.update({
    # Auto & Auto Components
    'MARUTI': 'Auto', 'TATAMOTORS': 'Auto', 'M&M': 'Auto',
    'BAJAJ-AUTO': 'Auto', 'HEROMOTOCO': 'Auto', 'EICHERMOT': 'Auto',
    'TVSMOTOR': 'Auto', 'BOSCHLTD': 'Auto',
    # Pharma & Healthcare
    'SUNPHARMA': 'Pharma', 'DRREDDY': 'Pharma', 'CIPLA': 'Pharma',
    'DIVISLAB': 'Pharma', 'APOLLOHOSP': 'Healthcare',
    'MANKIND': 'Pharma', 'TORNTPHARM': 'Pharma', 'ZYDUSLIFE': 'Pharma',
    # FMCG / Consumer
    'HINDUNILVR': 'FMCG', 'ITC': 'FMCG', 'NESTLEIND': 'FMCG',
    'BRITANNIA': 'FMCG', 'DABUR': 'FMCG', 'MARICO': 'FMCG',
    'GODREJCP': 'FMCG', 'COLPAL': 'FMCG', 'TATACONSUM': 'FMCG',
    'VBL': 'FMCG', 'UBL': 'FMCG',
    # Paints
    'ASIANPAINT': 'Paints', 'BERGEPAINT': 'Paints', 'PIDILITIND': 'Chemicals',
    # Telecom
    'BHARTIARTL': 'Telecom', 'IDEA': 'Telecom',
    # Conglomerate / Diversified
    'LT': 'Conglomerate', 'SIEMENS': 'Conglomerate',
    'HAL': 'Defence', 'BEL': 'Defence',
    # Capital Goods / Industrial
    'ABB': 'Capital Goods', 'HAVELLS': 'Capital Goods',
    'CUMMINSIND': 'Capital Goods',
    # Chemicals
    'SRF': 'Chemicals', 'PIIND': 'Chemicals',
    # Retail / E-commerce
    'TRENT': 'Retail', 'DMART': 'Retail', 'NYKAA': 'Retail',
    'ZOMATO': 'Consumer Tech',
    # Financial Services / Asset Management
    'HDFCAMC': 'Asset Management', 'IIFL': 'NBFC',
    # Others / Holding
    'IRCTC': 'Travel', 'INDIGO': 'Aviation',
    'TITAN': 'Consumer', 'PAGEIND': 'Consumer',
    'LODHA': 'Real Estate', 'OBEROIRLTY': 'Real Estate',
    'GRASIM': 'Diversified', 'HINDZINC': 'Metals',
    'JIOFIN': 'NBFC', 'BAJAJHLDNG': 'Holding Company',
})

# Default sector for companies not in the mapping
DEFAULT_SECTOR = 'Other'



# ============================================================
# YEAR STANDARDIZATION
# ============================================================
MONTH_MAP = {
    'jan': 'Jan', 'feb': 'Feb', 'mar': 'Mar', 'apr': 'Apr',
    'may': 'May', 'jun': 'Jun', 'jul': 'Jul', 'aug': 'Aug',
    'sep': 'Sep', 'oct': 'Oct', 'nov': 'Nov', 'dec': 'Dec',
}


def standardize_year(year_val) -> dict:
    """
    Standardize year values to consistent format.
    Returns dict with: year_label, fiscal_year, is_ttm, is_half_year, sort_order
    
    Examples:
        'Mar 2024' -> {'year_label': 'Mar 2024', 'fiscal_year': 2024, ...}
        'Mar-24'   -> {'year_label': 'Mar 2024', 'fiscal_year': 2024, ...}
        'Sep 2024' -> {'year_label': 'Sep 2024', 'fiscal_year': 2025, 'is_half_year': True}
        'TTM'      -> {'year_label': 'TTM', 'fiscal_year': 2024, 'is_ttm': True}
    """
    if year_val is None or pd.isna(year_val):
        return {'year_label': None, 'fiscal_year': None, 'is_ttm': False,
                'is_half_year': False, 'sort_order': 0}
    
    year_str = str(year_val).strip()
    
    # Handle TTM
    if year_str.upper() == 'TTM':
        return {'year_label': 'TTM', 'fiscal_year': 2024, 'is_ttm': True,
                'is_half_year': False, 'sort_order': 99999}
    
    # Pattern: 'Mar 2024' or 'Mar 2013'
    match = re.match(r'([A-Za-z]{3})\s+(\d{4})', year_str)
    if match:
        month = MONTH_MAP.get(match.group(1).lower(), match.group(1).capitalize())
        year = int(match.group(2))
        is_half = month.lower() != 'mar'
        fiscal_year = year if month.lower() == 'mar' else year + 1
        label = f"{month} {year}"
        return {'year_label': label, 'fiscal_year': fiscal_year,
                'is_ttm': False, 'is_half_year': is_half,
                'sort_order': year * 100 + list(MONTH_MAP.values()).index(month) + 1}
    
    # Pattern: 'Mar-24' or 'Sep-23'
    match = re.match(r'([A-Za-z]{3})-(\d{2})', year_str)
    if match:
        month = MONTH_MAP.get(match.group(1).lower(), match.group(1).capitalize())
        year_2d = int(match.group(2))
        year = 2000 + year_2d if year_2d < 50 else 1900 + year_2d
        is_half = month.lower() != 'mar'
        fiscal_year = year if month.lower() == 'mar' else year + 1
        label = f"{month} {year}"
        return {'year_label': label, 'fiscal_year': fiscal_year,
                'is_ttm': False, 'is_half_year': is_half,
                'sort_order': year * 100 + list(MONTH_MAP.values()).index(month) + 1}
    
    # Pattern: just a year '2024'
    match = re.match(r'^(\d{4})$', year_str)
    if match:
        year = int(match.group(1))
        return {'year_label': f"Mar {year}", 'fiscal_year': year,
                'is_ttm': False, 'is_half_year': False,
                'sort_order': year * 100 + 3}
    
    # Fallback: return as-is
    return {'year_label': year_str, 'fiscal_year': None, 'is_ttm': False,
            'is_half_year': False, 'sort_order': 0}



# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def safe_numeric(value):
    """Convert a value to numeric, returning NaN for invalid values."""
    if value is None or (isinstance(value, str) and value.strip().upper() in ('NULL', 'NONE', '', '-')):
        return np.nan
    try:
        # Remove commas and percentage signs
        if isinstance(value, str):
            value = value.replace(',', '').replace('%', '').strip()
        return float(value)
    except (ValueError, TypeError):
        return np.nan


def clean_nulls(df: pd.DataFrame) -> pd.DataFrame:
    """Replace string 'NULL', 'Null', 'null', 'None' with actual NaN."""
    return df.replace(
        to_replace=['NULL', 'Null', 'null', 'None', 'none', 'NONE', ''],
        value=np.nan
    )


def clean_text_field(value):
    """Strip whitespace, \\r\\n, and other junk from text fields."""
    if pd.isna(value) or value is None:
        return value
    if isinstance(value, str):
        return value.strip().replace('\r\n', ' ').replace('\r', ' ').replace('\n', ' ').strip()
    return value


def parse_analysis_metric(metric_str):
    """
    Parse analysis metric strings like '10 Years: 11%' or '5 Years: 23%'
    Returns: (period_label, numeric_value)
    
    Examples:
        '10 Years: 11%'  -> ('10Y', 11.0)
        '5 Years: 23%'   -> ('5Y', 23.0)
        '3 Years: -5%'   -> ('3Y', -5.0)
        'TTM: 15%'       -> ('TTM', 15.0)
    """
    if pd.isna(metric_str) or metric_str is None:
        return None, np.nan
    
    metric_str = str(metric_str).strip()
    
    # Pattern: "N Years: X%" or "TTM: X%"
    match = re.match(r'(\d+)\s*[Yy]ears?\s*:\s*([-\d.]+)\s*%?', metric_str)
    if match:
        years = int(match.group(1))
        value = float(match.group(2))
        period = f"{years}Y"
        return period, value
    
    match = re.match(r'TTM\s*:\s*([-\d.]+)\s*%?', metric_str, re.IGNORECASE)
    if match:
        return 'TTM', float(match.group(1))
    
    # Try just a number (already parsed)
    try:
        return None, float(str(metric_str).replace('%', '').replace(',', ''))
    except (ValueError, TypeError):
        return None, np.nan



# ============================================================
# TABLE-SPECIFIC CLEANING FUNCTIONS
# ============================================================

def clean_companies(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the companies master table."""
    print("\nCleaning: companies")
    df = clean_nulls(df)
    
    # Clean text fields
    if 'company_name' in df.columns:
        df['company_name'] = df['company_name'].apply(clean_text_field)
    if 'about_company' in df.columns:
        df['about_company'] = df['about_company'].apply(clean_text_field)
    
    # Use company_id as the primary identifier (symbol)
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    # Convert numeric fields
    numeric_cols = ['roce', 'roe', 'face_value', 'book_value',
                    'dividend_yield', 'market_cap', 'stock_pe']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].apply(safe_numeric)
    
    # Add sector classification
    if 'symbol' in df.columns:
        df['sector'] = df['symbol'].map(SECTOR_MAPPING).fillna(DEFAULT_SECTOR)
    elif 'company_id' in df.columns:
        df['sector'] = df['company_id'].str.strip().map(SECTOR_MAPPING).fillna(DEFAULT_SECTOR)
    
    print(f"  Rows: {len(df)}, Sectors assigned: {df['sector'].nunique()}")
    return df


def clean_profitandloss(df: pd.DataFrame) -> pd.DataFrame:
    """Clean profit and loss table and compute derived metrics."""
    print("\nCleaning: profitandloss")
    df = clean_nulls(df)
    
    # Standardize year
    if 'year' in df.columns:
        year_info = df['year'].apply(standardize_year)
        year_df = pd.DataFrame(year_info.tolist())
        df['year_label'] = year_df['year_label']
        df['fiscal_year'] = year_df['fiscal_year']
        df['is_ttm'] = year_df['is_ttm']
        df['sort_order'] = year_df['sort_order']
    
    # Convert numeric columns
    numeric_cols = ['sales', 'expenses', 'operating_profit', 'opm_pct',
                    'other_income', 'interest', 'depreciation',
                    'profit_before_tax', 'tax_pct', 'net_profit',
                    'eps', 'dividend_payout_pct']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].apply(safe_numeric)
    
    # Compute derived metrics
    # Net Profit Margin %
    df['net_profit_margin_pct'] = np.where(
        df.get('sales', pd.Series(dtype=float)).notna() & (df.get('sales', pd.Series(dtype=float)) != 0),
        (df.get('net_profit', 0) / df.get('sales', 1)) * 100,
        np.nan
    )
    
    # Expense Ratio %
    df['expense_ratio_pct'] = np.where(
        df.get('sales', pd.Series(dtype=float)).notna() & (df.get('sales', pd.Series(dtype=float)) != 0),
        (df.get('expenses', 0) / df.get('sales', 1)) * 100,
        np.nan
    )
    
    # Interest Coverage Ratio
    df['interest_coverage'] = np.where(
        df.get('interest', pd.Series(dtype=float)).notna() & (df.get('interest', pd.Series(dtype=float)) > 0),
        df.get('operating_profit', 0) / df.get('interest', 1),
        np.nan
    )
    
    # Clean company_id
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    print(f"  Rows: {len(df)}, Companies: {df.get('symbol', pd.Series()).nunique()}")
    return df



def clean_balancesheet(df: pd.DataFrame) -> pd.DataFrame:
    """Clean balance sheet table and compute derived metrics."""
    print("\nCleaning: balancesheet")
    df = clean_nulls(df)
    
    # Standardize year
    if 'year' in df.columns:
        year_info = df['year'].apply(standardize_year)
        year_df = pd.DataFrame(year_info.tolist())
        df['year_label'] = year_df['year_label']
        df['fiscal_year'] = year_df['fiscal_year']
        df['is_ttm'] = year_df['is_ttm']
        df['sort_order'] = year_df['sort_order']
    
    # Convert numeric columns
    numeric_cols = ['equity_capital', 'reserves', 'borrowings',
                    'other_liabilities', 'total_liabilities',
                    'fixed_assets', 'cwip', 'investments',
                    'other_assets', 'total_assets']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].apply(safe_numeric)
    
    # Compute Debt-to-Equity Ratio
    equity = df.get('equity_capital', 0).fillna(0) + df.get('reserves', 0).fillna(0)
    df['debt_to_equity'] = np.where(
        equity > 0,
        df.get('borrowings', 0).fillna(0) / equity,
        np.nan
    )
    
    # Equity Ratio
    df['equity_ratio'] = np.where(
        df.get('total_assets', pd.Series(dtype=float)).notna() & (df.get('total_assets', pd.Series(dtype=float)) > 0),
        equity / df.get('total_assets', 1),
        np.nan
    )
    
    # Clean company_id
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    print(f"  Rows: {len(df)}, Companies: {df.get('symbol', pd.Series()).nunique()}")
    return df


def clean_cashflow(df: pd.DataFrame) -> pd.DataFrame:
    """Clean cash flow table and compute derived metrics."""
    print("\nCleaning: cashflow")
    df = clean_nulls(df)
    
    # Standardize year
    if 'year' in df.columns:
        year_info = df['year'].apply(standardize_year)
        year_df = pd.DataFrame(year_info.tolist())
        df['year_label'] = year_df['year_label']
        df['fiscal_year'] = year_df['fiscal_year']
        df['is_ttm'] = year_df['is_ttm']
        df['sort_order'] = year_df['sort_order']
    
    # Convert numeric columns
    numeric_cols = ['operating_activity', 'investing_activity',
                    'financing_activity', 'net_cash_flow']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].apply(safe_numeric)
    
    # Compute Free Cash Flow = Operating + Investing
    df['free_cash_flow'] = (
        df.get('operating_activity', pd.Series(0, index=df.index)).fillna(0) +
        df.get('investing_activity', pd.Series(0, index=df.index)).fillna(0)
    )
    
    # Clean company_id
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    print(f"  Rows: {len(df)}, Companies: {df.get('symbol', pd.Series()).nunique()}")
    return df



def clean_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Clean and parse the analysis table.
    Transforms strings like '10 Years: 11%' into structured data.
    """
    print("\nCleaning: analysis")
    df = clean_nulls(df)
    
    # Clean company_id
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    # Parse metric_value if it contains period info
    if 'metric_value' in df.columns:
        parsed = df['metric_value'].apply(parse_analysis_metric)
        df['period_label'] = parsed.apply(lambda x: x[0])
        df['value_pct'] = parsed.apply(lambda x: x[1])
    
    # If the table has a wide format with period columns, reshape
    # Handle different possible structures
    period_cols = ['10Y', '5Y', '3Y', 'TTM']
    
    # Check if metric_name contains growth type info
    if 'metric_name' in df.columns:
        df['metric_name'] = df['metric_name'].apply(clean_text_field)
    
    print(f"  Rows: {len(df)}, Companies: {df.get('symbol', pd.Series()).nunique()}")
    return df


def clean_prosandcons(df: pd.DataFrame) -> pd.DataFrame:
    """Clean pros and cons table."""
    print("\nCleaning: prosandcons")
    df = clean_nulls(df)
    
    # Clean company_id
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    # Clean text
    if 'text' in df.columns:
        df['text'] = df['text'].apply(clean_text_field)
    
    # Ensure is_pro is boolean
    if 'is_pro' in df.columns:
        df['is_pro'] = df['is_pro'].apply(
            lambda x: True if str(x).strip().lower() in ('1', 'true', 'yes', 't') else False
        )
    
    # Add source and confidence for compatibility with fact_pros_cons schema
    df['source'] = 'MANUAL'
    df['confidence'] = 1.0
    df['category'] = 'General'
    
    print(f"  Rows: {len(df)}, Companies: {df.get('symbol', pd.Series()).nunique()}")
    return df


def clean_documents(df: pd.DataFrame) -> pd.DataFrame:
    """Clean documents table."""
    print("\nCleaning: documents")
    df = clean_nulls(df)
    
    # Clean company_id
    if 'company_id' in df.columns:
        df['symbol'] = df['company_id'].str.strip()
    
    # Standardize year if present
    if 'year' in df.columns:
        year_info = df['year'].apply(standardize_year)
        year_df = pd.DataFrame(year_info.tolist())
        df['year_label'] = year_df['year_label']
        df['fiscal_year'] = year_df['fiscal_year']
    
    # Clean URLs
    if 'document_url' in df.columns:
        df['document_url'] = df['document_url'].apply(clean_text_field)
    
    print(f"  Rows: {len(df)}, Companies: {df.get('symbol', pd.Series()).nunique()}")
    return df



# ============================================================
# CROSS-TABLE COMPUTED METRICS
# ============================================================

def compute_cross_table_metrics(pl_df: pd.DataFrame, bs_df: pd.DataFrame,
                                 cf_df: pd.DataFrame) -> tuple:
    """
    Compute metrics that require data from multiple tables:
    - Cash Conversion Ratio (operating_activity / net_profit)
    - Asset Turnover (sales / total_assets)
    - Return on Assets (net_profit / total_assets * 100)
    """
    print("\nComputing cross-table metrics...")
    
    # Merge P&L with Balance Sheet on symbol + year_label
    if 'symbol' in pl_df.columns and 'symbol' in bs_df.columns:
        merge_cols = ['symbol', 'year_label']
        
        # Asset Turnover and ROA
        merged = pl_df[['symbol', 'year_label', 'sales', 'net_profit']].merge(
            bs_df[['symbol', 'year_label', 'total_assets']],
            on=merge_cols, how='left'
        )
        
        pl_df['asset_turnover'] = np.where(
            merged['total_assets'].notna() & (merged['total_assets'] > 0),
            merged['sales'] / merged['total_assets'],
            np.nan
        )
        
        pl_df['return_on_assets'] = np.where(
            merged['total_assets'].notna() & (merged['total_assets'] > 0),
            (merged['net_profit'] / merged['total_assets']) * 100,
            np.nan
        )
    
    # Cash Conversion Ratio (operating_activity / net_profit)
    if 'symbol' in cf_df.columns and 'symbol' in pl_df.columns:
        merge_cols = ['symbol', 'year_label']
        merged_cf = cf_df[['symbol', 'year_label', 'operating_activity']].merge(
            pl_df[['symbol', 'year_label', 'net_profit']],
            on=merge_cols, how='left'
        )
        
        cf_df['cash_conversion_ratio'] = np.where(
            merged_cf['net_profit'].notna() & (merged_cf['net_profit'] != 0),
            merged_cf['operating_activity'] / merged_cf['net_profit'],
            np.nan
        )
    
    print("  Cross-table metrics computed successfully")
    return pl_df, bs_df, cf_df


# ============================================================
# SECTOR MAPPING EXPORT
# ============================================================

def export_sector_mapping():
    """Export sector mapping as a CSV for reference."""
    records = [
        {'symbol': symbol, 'sector': sector}
        for symbol, sector in SECTOR_MAPPING.items()
    ]
    df = pd.DataFrame(records)
    output_path = CLEAN_DATA_DIR / 'sector_mapping.csv'
    df.to_csv(output_path, index=False)
    print(f"\nSector mapping saved: {output_path} ({len(df)} companies)")
    return df



# ============================================================
# MAIN PIPELINE
# ============================================================

def main():
    """Main cleaning and transformation pipeline."""
    print("=" * 70)
    print("B100 INTELLIGENCE - ETL SCRIPT 2: CLEAN AND TRANSFORM")
    print("=" * 70)
    
    # Ensure output directory exists
    CLEAN_DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    # Check raw data directory
    if not RAW_DATA_DIR.exists():
        print(f"ERROR: Raw data directory not found: {RAW_DATA_DIR}")
        print("Run etl/01_extract_from_mysql.py first!")
        sys.exit(1)
    
    # Load raw CSVs
    tables = {}
    for table_name in ['companies', 'analysis', 'balancesheet',
                       'profitandloss', 'cashflow', 'prosandcons', 'documents']:
        csv_path = RAW_DATA_DIR / f'{table_name}.csv'
        if csv_path.exists():
            tables[table_name] = pd.read_csv(csv_path, low_memory=False)
            print(f"Loaded {table_name}: {len(tables[table_name])} rows")
        else:
            print(f"WARNING: {csv_path} not found, creating empty DataFrame")
            tables[table_name] = pd.DataFrame()
    
    # Clean each table
    if not tables['companies'].empty:
        tables['companies'] = clean_companies(tables['companies'])
    
    if not tables['profitandloss'].empty:
        tables['profitandloss'] = clean_profitandloss(tables['profitandloss'])
    
    if not tables['balancesheet'].empty:
        tables['balancesheet'] = clean_balancesheet(tables['balancesheet'])
    
    if not tables['cashflow'].empty:
        tables['cashflow'] = clean_cashflow(tables['cashflow'])
    
    if not tables['analysis'].empty:
        tables['analysis'] = clean_analysis(tables['analysis'])
    
    if not tables['prosandcons'].empty:
        tables['prosandcons'] = clean_prosandcons(tables['prosandcons'])
    
    if not tables['documents'].empty:
        tables['documents'] = clean_documents(tables['documents'])
    
    # Compute cross-table metrics
    if not tables['profitandloss'].empty and not tables['balancesheet'].empty:
        tables['profitandloss'], tables['balancesheet'], tables['cashflow'] = \
            compute_cross_table_metrics(
                tables['profitandloss'],
                tables['balancesheet'],
                tables['cashflow']
            )
    
    # Save cleaned data
    print("\n" + "=" * 70)
    print("SAVING CLEANED DATA")
    print("=" * 70)
    
    for table_name, df in tables.items():
        output_path = CLEAN_DATA_DIR / f'{table_name}.csv'
        df.to_csv(output_path, index=False)
        print(f"  {table_name}: {len(df)} rows -> {output_path}")
    
    # Export sector mapping
    export_sector_mapping()
    
    # Summary
    print("\n" + "=" * 70)
    print("TRANSFORMATION SUMMARY")
    print("=" * 70)
    print(f"{'Table':<20} {'Rows':<10} {'Columns':<10} {'Computed Cols'}")
    print("-" * 60)
    computed_cols = {
        'companies': ['sector'],
        'profitandloss': ['year_label', 'fiscal_year', 'net_profit_margin_pct',
                         'expense_ratio_pct', 'interest_coverage',
                         'asset_turnover', 'return_on_assets'],
        'balancesheet': ['year_label', 'fiscal_year', 'debt_to_equity', 'equity_ratio'],
        'cashflow': ['year_label', 'fiscal_year', 'free_cash_flow', 'cash_conversion_ratio'],
        'analysis': ['period_label', 'value_pct'],
        'prosandcons': ['source', 'confidence', 'category'],
        'documents': ['year_label', 'fiscal_year'],
    }
    for table_name, df in tables.items():
        comp = computed_cols.get(table_name, [])
        print(f"  {table_name:<20} {len(df):<10} {len(df.columns):<10} {', '.join(comp)}")
    
    print(f"\nOutput directory: {CLEAN_DATA_DIR}")
    print("Cleaning and transformation complete!")


if __name__ == '__main__':
    main()
