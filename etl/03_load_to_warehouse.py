#!/usr/bin/env python3
"""
ETL Script 3 - Load to PostgreSQL Data Warehouse
==================================================
Creates the star schema in PostgreSQL and loads cleaned data.

Schema:
- Dimension tables: dim_company, dim_year, dim_sector, dim_health_label
- Fact tables: fact_profit_loss, fact_balance_sheet, fact_cash_flow,
              fact_analysis, fact_ml_scores, fact_pros_cons

Features:
- Loads dimension tables first (FK dependencies)
- Uses ON CONFLICT DO UPDATE (upsert) for idempotency
- Runs 8 data quality checks after load
- Safe to run multiple times without duplicates

Usage:
    python etl/03_load_to_warehouse.py
"""

import os
import sys
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import create_engine, text, inspect

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_DATA_DIR = PROJECT_ROOT / 'data' / 'clean'



# Database connection
DB_URL = (
    f"postgresql://{os.getenv('POSTGRES_USER', 'b100user')}:"
    f"{os.getenv('POSTGRES_PASSWORD', 'b100pass')}@"
    f"{os.getenv('POSTGRES_HOST', 'localhost')}:"
    f"{os.getenv('POSTGRES_PORT', '5432')}/"
    f"{os.getenv('POSTGRES_DB', 'b100intelligence')}"
)


# ============================================================
# SCHEMA DEFINITIONS (DDL)
# ============================================================

SCHEMA_DDL = """
-- ============================================================
-- DIMENSION TABLES
-- ============================================================

CREATE TABLE IF NOT EXISTS dim_sector (
    sector_id SERIAL PRIMARY KEY,
    sector_name VARCHAR(100) UNIQUE NOT NULL,
    sector_code VARCHAR(20),
    description TEXT
);

CREATE TABLE IF NOT EXISTS dim_health_label (
    label_id SERIAL PRIMARY KEY,
    label_name VARCHAR(20) UNIQUE NOT NULL,
    min_score NUMERIC(5,2),
    max_score NUMERIC(5,2),
    color_hex VARCHAR(7)
);

CREATE TABLE IF NOT EXISTS dim_company (
    symbol VARCHAR(20) PRIMARY KEY,
    company_name VARCHAR(255),
    sector VARCHAR(100),
    sub_sector VARCHAR(100),
    company_logo TEXT,
    website VARCHAR(500),
    nse_url TEXT,
    bse_url TEXT,
    about_company TEXT,
    face_value NUMERIC(10,2),
    book_value NUMERIC(12,2),
    roce NUMERIC(8,2),
    roe NUMERIC(8,2),
    market_cap NUMERIC(15,2),
    dividend_yield NUMERIC(6,2),
    stock_pe NUMERIC(10,2),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dim_year (
    year_id SERIAL PRIMARY KEY,
    year_label VARCHAR(20) UNIQUE NOT NULL,
    fiscal_year INTEGER,
    is_ttm BOOLEAN DEFAULT FALSE,
    is_half_year BOOLEAN DEFAULT FALSE,
    sort_order INTEGER DEFAULT 0
);

-- ============================================================
-- FACT TABLES
-- ============================================================

CREATE TABLE IF NOT EXISTS fact_profit_loss (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INTEGER REFERENCES dim_year(year_id),
    sales NUMERIC(15,2),
    expenses NUMERIC(15,2),
    operating_profit NUMERIC(15,2),
    opm_pct NUMERIC(8,2),
    other_income NUMERIC(15,2),
    interest NUMERIC(15,2),
    depreciation NUMERIC(15,2),
    profit_before_tax NUMERIC(15,2),
    tax_pct NUMERIC(8,2),
    net_profit NUMERIC(15,2),
    eps NUMERIC(10,2),
    dividend_payout_pct NUMERIC(8,2),
    net_profit_margin_pct NUMERIC(8,2),
    expense_ratio_pct NUMERIC(8,2),
    interest_coverage NUMERIC(10,2),
    asset_turnover NUMERIC(8,4),
    return_on_assets NUMERIC(8,2),
    UNIQUE(symbol, year_id)
);

CREATE TABLE IF NOT EXISTS fact_balance_sheet (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INTEGER REFERENCES dim_year(year_id),
    equity_capital NUMERIC(15,2),
    reserves NUMERIC(15,2),
    borrowings NUMERIC(15,2),
    other_liabilities NUMERIC(15,2),
    total_liabilities NUMERIC(15,2),
    fixed_assets NUMERIC(15,2),
    cwip NUMERIC(15,2),
    investments NUMERIC(15,2),
    other_assets NUMERIC(15,2),
    total_assets NUMERIC(15,2),
    debt_to_equity NUMERIC(10,4),
    equity_ratio NUMERIC(8,4),
    UNIQUE(symbol, year_id)
);

CREATE TABLE IF NOT EXISTS fact_cash_flow (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    year_id INTEGER REFERENCES dim_year(year_id),
    operating_activity NUMERIC(15,2),
    investing_activity NUMERIC(15,2),
    financing_activity NUMERIC(15,2),
    net_cash_flow NUMERIC(15,2),
    free_cash_flow NUMERIC(15,2),
    cash_conversion_ratio NUMERIC(10,4),
    UNIQUE(symbol, year_id)
);

CREATE TABLE IF NOT EXISTS fact_analysis (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    metric_name VARCHAR(100),
    period_label VARCHAR(10),
    value_pct NUMERIC(10,2),
    UNIQUE(symbol, metric_name, period_label)
);

CREATE TABLE IF NOT EXISTS fact_ml_scores (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    computed_at TIMESTAMP DEFAULT NOW(),
    overall_score NUMERIC(5,2),
    profitability_score NUMERIC(5,2),
    growth_score NUMERIC(5,2),
    leverage_score NUMERIC(5,2),
    cashflow_score NUMERIC(5,2),
    dividend_score NUMERIC(5,2),
    trend_score NUMERIC(5,2),
    health_label VARCHAR(20),
    UNIQUE(symbol, computed_at)
);

CREATE TABLE IF NOT EXISTS fact_pros_cons (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) REFERENCES dim_company(symbol),
    is_pro BOOLEAN NOT NULL,
    category VARCHAR(100),
    text TEXT NOT NULL,
    source VARCHAR(20) DEFAULT 'MANUAL',
    confidence NUMERIC(3,2) DEFAULT 1.0,
    generated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(symbol, text)
);

-- ============================================================
-- INDEXES for query performance
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_fact_pl_symbol ON fact_profit_loss(symbol);
CREATE INDEX IF NOT EXISTS idx_fact_pl_year ON fact_profit_loss(year_id);
CREATE INDEX IF NOT EXISTS idx_fact_bs_symbol ON fact_balance_sheet(symbol);
CREATE INDEX IF NOT EXISTS idx_fact_bs_year ON fact_balance_sheet(year_id);
CREATE INDEX IF NOT EXISTS idx_fact_cf_symbol ON fact_cash_flow(symbol);
CREATE INDEX IF NOT EXISTS idx_fact_cf_year ON fact_cash_flow(year_id);
CREATE INDEX IF NOT EXISTS idx_fact_analysis_symbol ON fact_analysis(symbol);
CREATE INDEX IF NOT EXISTS idx_fact_ml_symbol ON fact_ml_scores(symbol);
CREATE INDEX IF NOT EXISTS idx_fact_pc_symbol ON fact_pros_cons(symbol);
CREATE INDEX IF NOT EXISTS idx_dim_company_sector ON dim_company(sector);
"""



# ============================================================
# HEALTH LABEL SEED DATA
# ============================================================
HEALTH_LABELS = [
    {'label_name': 'EXCELLENT', 'min_score': 85.0, 'max_score': 100.0, 'color_hex': '#28a745'},
    {'label_name': 'GOOD', 'min_score': 70.0, 'max_score': 84.99, 'color_hex': '#17a2b8'},
    {'label_name': 'AVERAGE', 'min_score': 50.0, 'max_score': 69.99, 'color_hex': '#ffc107'},
    {'label_name': 'WEAK', 'min_score': 35.0, 'max_score': 49.99, 'color_hex': '#fd7e14'},
    {'label_name': 'POOR', 'min_score': 0.0, 'max_score': 34.99, 'color_hex': '#dc3545'},
]


def create_schema(engine):
    """Create all tables and indexes in the database."""
    print("\nCreating database schema...")
    with engine.begin() as conn:
        # Execute DDL statements one by one
        for statement in SCHEMA_DDL.split(';'):
            stmt = statement.strip()
            if stmt and not stmt.startswith('--'):
                conn.execute(text(stmt))
    print("  Schema created successfully")


def load_dim_health_labels(engine):
    """Load health label dimension table."""
    print("\nLoading dim_health_label...")
    with engine.begin() as conn:
        for label in HEALTH_LABELS:
            conn.execute(text("""
                INSERT INTO dim_health_label (label_name, min_score, max_score, color_hex)
                VALUES (:label_name, :min_score, :max_score, :color_hex)
                ON CONFLICT (label_name) DO UPDATE SET
                    min_score = EXCLUDED.min_score,
                    max_score = EXCLUDED.max_score,
                    color_hex = EXCLUDED.color_hex
            """), label)
    print(f"  Loaded {len(HEALTH_LABELS)} health labels")


def load_dim_sectors(engine, companies_df: pd.DataFrame):
    """Load sector dimension table from unique sectors in data."""
    print("\nLoading dim_sector...")
    if 'sector' not in companies_df.columns:
        print("  WARNING: No sector column found")
        return
    
    sectors = companies_df['sector'].dropna().unique()
    with engine.begin() as conn:
        for sector in sectors:
            conn.execute(text("""
                INSERT INTO dim_sector (sector_name, sector_code)
                VALUES (:name, :code)
                ON CONFLICT (sector_name) DO NOTHING
            """), {'name': sector, 'code': sector[:10].upper().replace(' ', '_')})
    print(f"  Loaded {len(sectors)} sectors")



def load_dim_years(engine, dataframes: dict):
    """Extract all unique years from fact tables and load dim_year."""
    print("\nLoading dim_year...")
    all_years = set()
    
    for table_name in ['profitandloss', 'balancesheet', 'cashflow']:
        df = dataframes.get(table_name, pd.DataFrame())
        if 'year_label' in df.columns:
            years = df[['year_label', 'fiscal_year', 'is_ttm', 'sort_order']].drop_duplicates()
            for _, row in years.iterrows():
                if pd.notna(row['year_label']):
                    all_years.add((
                        row['year_label'],
                        int(row['fiscal_year']) if pd.notna(row['fiscal_year']) else None,
                        bool(row['is_ttm']) if pd.notna(row['is_ttm']) else False,
                        int(row['sort_order']) if pd.notna(row['sort_order']) else 0
                    ))
    
    with engine.begin() as conn:
        for year_label, fiscal_year, is_ttm, sort_order in all_years:
            # Determine if half-year
            is_half = year_label[:3].lower() != 'mar' and not is_ttm
            conn.execute(text("""
                INSERT INTO dim_year (year_label, fiscal_year, is_ttm, is_half_year, sort_order)
                VALUES (:year_label, :fiscal_year, :is_ttm, :is_half_year, :sort_order)
                ON CONFLICT (year_label) DO UPDATE SET
                    fiscal_year = EXCLUDED.fiscal_year,
                    is_ttm = EXCLUDED.is_ttm,
                    is_half_year = EXCLUDED.is_half_year,
                    sort_order = EXCLUDED.sort_order
            """), {
                'year_label': year_label,
                'fiscal_year': fiscal_year,
                'is_ttm': is_ttm,
                'is_half_year': is_half,
                'sort_order': sort_order,
            })
    
    print(f"  Loaded {len(all_years)} year entries")


def load_dim_companies(engine, companies_df: pd.DataFrame):
    """Load company dimension table."""
    print("\nLoading dim_company...")
    if companies_df.empty:
        print("  WARNING: No company data to load")
        return
    
    loaded = 0
    with engine.begin() as conn:
        for _, row in companies_df.iterrows():
            symbol = row.get('symbol') or row.get('company_id', '')
            if not symbol or pd.isna(symbol):
                continue
            symbol = str(symbol).strip()
            
            conn.execute(text("""
                INSERT INTO dim_company (
                    symbol, company_name, sector, company_logo, website,
                    nse_url, bse_url, about_company, face_value, book_value,
                    roce, roe, market_cap, dividend_yield, stock_pe
                ) VALUES (
                    :symbol, :company_name, :sector, :company_logo, :website,
                    :nse_url, :bse_url, :about_company, :face_value, :book_value,
                    :roce, :roe, :market_cap, :dividend_yield, :stock_pe
                )
                ON CONFLICT (symbol) DO UPDATE SET
                    company_name = EXCLUDED.company_name,
                    sector = EXCLUDED.sector,
                    company_logo = EXCLUDED.company_logo,
                    website = EXCLUDED.website,
                    nse_url = EXCLUDED.nse_url,
                    bse_url = EXCLUDED.bse_url,
                    about_company = EXCLUDED.about_company,
                    face_value = EXCLUDED.face_value,
                    book_value = EXCLUDED.book_value,
                    roce = EXCLUDED.roce,
                    roe = EXCLUDED.roe,
                    market_cap = EXCLUDED.market_cap,
                    dividend_yield = EXCLUDED.dividend_yield,
                    stock_pe = EXCLUDED.stock_pe,
                    updated_at = NOW()
            """), {
                'symbol': symbol,
                'company_name': row.get('company_name'),
                'sector': row.get('sector', 'Other'),
                'company_logo': row.get('company_logo'),
                'website': row.get('website'),
                'nse_url': row.get('nse_url'),
                'bse_url': row.get('bse_url'),
                'about_company': row.get('about_company'),
                'face_value': _safe_float(row.get('face_value')),
                'book_value': _safe_float(row.get('book_value')),
                'roce': _safe_float(row.get('roce')),
                'roe': _safe_float(row.get('roe')),
                'market_cap': _safe_float(row.get('market_cap')),
                'dividend_yield': _safe_float(row.get('dividend_yield')),
                'stock_pe': _safe_float(row.get('stock_pe')),
            })
            loaded += 1
    
    print(f"  Loaded {loaded} companies")


def _safe_float(val):
    """Convert value to float or None."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None



def get_year_id_map(engine) -> dict:
    """Get mapping of year_label -> year_id from dim_year."""
    with engine.connect() as conn:
        result = conn.execute(text("SELECT year_id, year_label FROM dim_year"))
        return {row[1]: row[0] for row in result}


def load_fact_profit_loss(engine, df: pd.DataFrame, year_map: dict):
    """Load fact_profit_loss table."""
    print("\nLoading fact_profit_loss...")
    if df.empty:
        print("  No data to load")
        return
    
    loaded = 0
    skipped = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            symbol = str(row.get('symbol', '')).strip()
            year_label = row.get('year_label')
            year_id = year_map.get(year_label)
            
            if not symbol or not year_id:
                skipped += 1
                continue
            
            conn.execute(text("""
                INSERT INTO fact_profit_loss (
                    symbol, year_id, sales, expenses, operating_profit, opm_pct,
                    other_income, interest, depreciation, profit_before_tax,
                    tax_pct, net_profit, eps, dividend_payout_pct,
                    net_profit_margin_pct, expense_ratio_pct, interest_coverage,
                    asset_turnover, return_on_assets
                ) VALUES (
                    :symbol, :year_id, :sales, :expenses, :operating_profit, :opm_pct,
                    :other_income, :interest, :depreciation, :profit_before_tax,
                    :tax_pct, :net_profit, :eps, :dividend_payout_pct,
                    :net_profit_margin_pct, :expense_ratio_pct, :interest_coverage,
                    :asset_turnover, :return_on_assets
                )
                ON CONFLICT (symbol, year_id) DO UPDATE SET
                    sales = EXCLUDED.sales,
                    expenses = EXCLUDED.expenses,
                    operating_profit = EXCLUDED.operating_profit,
                    opm_pct = EXCLUDED.opm_pct,
                    other_income = EXCLUDED.other_income,
                    interest = EXCLUDED.interest,
                    depreciation = EXCLUDED.depreciation,
                    profit_before_tax = EXCLUDED.profit_before_tax,
                    tax_pct = EXCLUDED.tax_pct,
                    net_profit = EXCLUDED.net_profit,
                    eps = EXCLUDED.eps,
                    dividend_payout_pct = EXCLUDED.dividend_payout_pct,
                    net_profit_margin_pct = EXCLUDED.net_profit_margin_pct,
                    expense_ratio_pct = EXCLUDED.expense_ratio_pct,
                    interest_coverage = EXCLUDED.interest_coverage,
                    asset_turnover = EXCLUDED.asset_turnover,
                    return_on_assets = EXCLUDED.return_on_assets
            """), {
                'symbol': symbol, 'year_id': year_id,
                'sales': _safe_float(row.get('sales')),
                'expenses': _safe_float(row.get('expenses')),
                'operating_profit': _safe_float(row.get('operating_profit')),
                'opm_pct': _safe_float(row.get('opm_pct')),
                'other_income': _safe_float(row.get('other_income')),
                'interest': _safe_float(row.get('interest')),
                'depreciation': _safe_float(row.get('depreciation')),
                'profit_before_tax': _safe_float(row.get('profit_before_tax')),
                'tax_pct': _safe_float(row.get('tax_pct')),
                'net_profit': _safe_float(row.get('net_profit')),
                'eps': _safe_float(row.get('eps')),
                'dividend_payout_pct': _safe_float(row.get('dividend_payout_pct')),
                'net_profit_margin_pct': _safe_float(row.get('net_profit_margin_pct')),
                'expense_ratio_pct': _safe_float(row.get('expense_ratio_pct')),
                'interest_coverage': _safe_float(row.get('interest_coverage')),
                'asset_turnover': _safe_float(row.get('asset_turnover')),
                'return_on_assets': _safe_float(row.get('return_on_assets')),
            })
            loaded += 1
    
    print(f"  Loaded: {loaded}, Skipped: {skipped}")



def load_fact_balance_sheet(engine, df: pd.DataFrame, year_map: dict):
    """Load fact_balance_sheet table."""
    print("\nLoading fact_balance_sheet...")
    if df.empty:
        print("  No data to load")
        return
    
    loaded = 0
    skipped = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            symbol = str(row.get('symbol', '')).strip()
            year_label = row.get('year_label')
            year_id = year_map.get(year_label)
            
            if not symbol or not year_id:
                skipped += 1
                continue
            
            conn.execute(text("""
                INSERT INTO fact_balance_sheet (
                    symbol, year_id, equity_capital, reserves, borrowings,
                    other_liabilities, total_liabilities, fixed_assets, cwip,
                    investments, other_assets, total_assets,
                    debt_to_equity, equity_ratio
                ) VALUES (
                    :symbol, :year_id, :equity_capital, :reserves, :borrowings,
                    :other_liabilities, :total_liabilities, :fixed_assets, :cwip,
                    :investments, :other_assets, :total_assets,
                    :debt_to_equity, :equity_ratio
                )
                ON CONFLICT (symbol, year_id) DO UPDATE SET
                    equity_capital = EXCLUDED.equity_capital,
                    reserves = EXCLUDED.reserves,
                    borrowings = EXCLUDED.borrowings,
                    other_liabilities = EXCLUDED.other_liabilities,
                    total_liabilities = EXCLUDED.total_liabilities,
                    fixed_assets = EXCLUDED.fixed_assets,
                    cwip = EXCLUDED.cwip,
                    investments = EXCLUDED.investments,
                    other_assets = EXCLUDED.other_assets,
                    total_assets = EXCLUDED.total_assets,
                    debt_to_equity = EXCLUDED.debt_to_equity,
                    equity_ratio = EXCLUDED.equity_ratio
            """), {
                'symbol': symbol, 'year_id': year_id,
                'equity_capital': _safe_float(row.get('equity_capital')),
                'reserves': _safe_float(row.get('reserves')),
                'borrowings': _safe_float(row.get('borrowings')),
                'other_liabilities': _safe_float(row.get('other_liabilities')),
                'total_liabilities': _safe_float(row.get('total_liabilities')),
                'fixed_assets': _safe_float(row.get('fixed_assets')),
                'cwip': _safe_float(row.get('cwip')),
                'investments': _safe_float(row.get('investments')),
                'other_assets': _safe_float(row.get('other_assets')),
                'total_assets': _safe_float(row.get('total_assets')),
                'debt_to_equity': _safe_float(row.get('debt_to_equity')),
                'equity_ratio': _safe_float(row.get('equity_ratio')),
            })
            loaded += 1
    
    print(f"  Loaded: {loaded}, Skipped: {skipped}")


def load_fact_cash_flow(engine, df: pd.DataFrame, year_map: dict):
    """Load fact_cash_flow table."""
    print("\nLoading fact_cash_flow...")
    if df.empty:
        print("  No data to load")
        return
    
    loaded = 0
    skipped = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            symbol = str(row.get('symbol', '')).strip()
            year_label = row.get('year_label')
            year_id = year_map.get(year_label)
            
            if not symbol or not year_id:
                skipped += 1
                continue
            
            conn.execute(text("""
                INSERT INTO fact_cash_flow (
                    symbol, year_id, operating_activity, investing_activity,
                    financing_activity, net_cash_flow, free_cash_flow,
                    cash_conversion_ratio
                ) VALUES (
                    :symbol, :year_id, :operating_activity, :investing_activity,
                    :financing_activity, :net_cash_flow, :free_cash_flow,
                    :cash_conversion_ratio
                )
                ON CONFLICT (symbol, year_id) DO UPDATE SET
                    operating_activity = EXCLUDED.operating_activity,
                    investing_activity = EXCLUDED.investing_activity,
                    financing_activity = EXCLUDED.financing_activity,
                    net_cash_flow = EXCLUDED.net_cash_flow,
                    free_cash_flow = EXCLUDED.free_cash_flow,
                    cash_conversion_ratio = EXCLUDED.cash_conversion_ratio
            """), {
                'symbol': symbol, 'year_id': year_id,
                'operating_activity': _safe_float(row.get('operating_activity')),
                'investing_activity': _safe_float(row.get('investing_activity')),
                'financing_activity': _safe_float(row.get('financing_activity')),
                'net_cash_flow': _safe_float(row.get('net_cash_flow')),
                'free_cash_flow': _safe_float(row.get('free_cash_flow')),
                'cash_conversion_ratio': _safe_float(row.get('cash_conversion_ratio')),
            })
            loaded += 1
    
    print(f"  Loaded: {loaded}, Skipped: {skipped}")



def load_fact_analysis(engine, df: pd.DataFrame):
    """Load fact_analysis table."""
    print("\nLoading fact_analysis...")
    if df.empty:
        print("  No data to load")
        return
    
    loaded = 0
    skipped = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            symbol = str(row.get('symbol', '')).strip()
            metric_name = row.get('metric_name', '')
            period_label = row.get('period_label', '')
            value_pct = _safe_float(row.get('value_pct'))
            
            if not symbol or not metric_name or period_label is None:
                skipped += 1
                continue
            
            conn.execute(text("""
                INSERT INTO fact_analysis (symbol, metric_name, period_label, value_pct)
                VALUES (:symbol, :metric_name, :period_label, :value_pct)
                ON CONFLICT (symbol, metric_name, period_label) DO UPDATE SET
                    value_pct = EXCLUDED.value_pct
            """), {
                'symbol': symbol,
                'metric_name': str(metric_name).strip(),
                'period_label': str(period_label).strip() if period_label else 'N/A',
                'value_pct': value_pct,
            })
            loaded += 1
    
    print(f"  Loaded: {loaded}, Skipped: {skipped}")


def load_fact_pros_cons(engine, df: pd.DataFrame):
    """Load fact_pros_cons table."""
    print("\nLoading fact_pros_cons...")
    if df.empty:
        print("  No data to load")
        return
    
    loaded = 0
    skipped = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            symbol = str(row.get('symbol', '')).strip()
            text_val = row.get('text', '')
            
            if not symbol or not text_val or pd.isna(text_val):
                skipped += 1
                continue
            
            conn.execute(text("""
                INSERT INTO fact_pros_cons (symbol, is_pro, category, text, source, confidence)
                VALUES (:symbol, :is_pro, :category, :text, :source, :confidence)
                ON CONFLICT (symbol, text) DO UPDATE SET
                    is_pro = EXCLUDED.is_pro,
                    category = EXCLUDED.category,
                    source = EXCLUDED.source,
                    confidence = EXCLUDED.confidence
            """), {
                'symbol': symbol,
                'is_pro': bool(row.get('is_pro', False)),
                'category': row.get('category', 'General'),
                'text': str(text_val).strip()[:500],
                'source': row.get('source', 'MANUAL'),
                'confidence': _safe_float(row.get('confidence')) or 1.0,
            })
            loaded += 1
    
    print(f"  Loaded: {loaded}, Skipped: {skipped}")



# ============================================================
# DATA QUALITY CHECKS
# ============================================================

def run_data_quality_checks(engine) -> bool:
    """
    Run 8 data quality checks after loading.
    Returns True if all checks pass, False otherwise.
    """
    print("\n" + "=" * 70)
    print("DATA QUALITY CHECKS")
    print("=" * 70)
    
    checks_passed = 0
    checks_failed = 0
    
    with engine.connect() as conn:
        # Check 1: Row count in dim_company > 0
        result = conn.execute(text("SELECT COUNT(*) FROM dim_company")).scalar()
        if result and result > 0:
            print(f"  ✓ Check 1 PASS: dim_company has {result} rows")
            checks_passed += 1
        else:
            print(f"  ✗ Check 1 FAIL: dim_company is empty")
            checks_failed += 1
        
        # Check 2: Row count in dim_year > 0
        result = conn.execute(text("SELECT COUNT(*) FROM dim_year")).scalar()
        if result and result > 0:
            print(f"  ✓ Check 2 PASS: dim_year has {result} rows")
            checks_passed += 1
        else:
            print(f"  ✗ Check 2 FAIL: dim_year is empty")
            checks_failed += 1
        
        # Check 3: fact_profit_loss has data
        result = conn.execute(text("SELECT COUNT(*) FROM fact_profit_loss")).scalar()
        if result and result > 0:
            print(f"  ✓ Check 3 PASS: fact_profit_loss has {result} rows")
            checks_passed += 1
        else:
            print(f"  ✗ Check 3 FAIL: fact_profit_loss is empty")
            checks_failed += 1
        
        # Check 4: No orphan symbols in fact tables
        result = conn.execute(text("""
            SELECT COUNT(*) FROM fact_profit_loss f
            LEFT JOIN dim_company c ON f.symbol = c.symbol
            WHERE c.symbol IS NULL
        """)).scalar()
        if result == 0:
            print(f"  ✓ Check 4 PASS: No orphan symbols in fact_profit_loss")
            checks_passed += 1
        else:
            print(f"  ✗ Check 4 FAIL: {result} orphan symbols in fact_profit_loss")
            checks_failed += 1
        
        # Check 5: No duplicate (symbol, year_id) in fact_profit_loss
        result = conn.execute(text("""
            SELECT COUNT(*) FROM (
                SELECT symbol, year_id, COUNT(*) as cnt
                FROM fact_profit_loss
                GROUP BY symbol, year_id HAVING COUNT(*) > 1
            ) dups
        """)).scalar()
        if result == 0:
            print(f"  ✓ Check 5 PASS: No duplicates in fact_profit_loss")
            checks_passed += 1
        else:
            print(f"  ✗ Check 5 FAIL: {result} duplicate keys in fact_profit_loss")
            checks_failed += 1
        
        # Check 6: Sales values in reasonable range (0 to 10,000,000 Cr)
        result = conn.execute(text("""
            SELECT COUNT(*) FROM fact_profit_loss
            WHERE sales IS NOT NULL AND (sales < -100 OR sales > 10000000)
        """)).scalar()
        if result == 0:
            print(f"  ✓ Check 6 PASS: All sales values in valid range")
            checks_passed += 1
        else:
            print(f"  ✗ Check 6 FAIL: {result} sales values out of range")
            checks_failed += 1
        
        # Check 7: D/E ratio not negative (borrowings >= 0)
        result = conn.execute(text("""
            SELECT COUNT(*) FROM fact_balance_sheet
            WHERE debt_to_equity IS NOT NULL AND debt_to_equity < -0.01
        """)).scalar()
        if result == 0:
            print(f"  ✓ Check 7 PASS: No negative D/E ratios")
            checks_passed += 1
        else:
            print(f"  ⚠ Check 7 WARN: {result} negative D/E ratios (may be valid for negative equity)")
            checks_passed += 1  # Warning, not failure
        
        # Check 8: All sectors in dim_company exist in dim_sector
        result = conn.execute(text("""
            SELECT COUNT(DISTINCT sector) FROM dim_company
            WHERE sector IS NOT NULL AND sector NOT IN (
                SELECT sector_name FROM dim_sector
            )
        """)).scalar()
        if result == 0:
            print(f"  ✓ Check 8 PASS: All company sectors exist in dim_sector")
            checks_passed += 1
        else:
            print(f"  ⚠ Check 8 WARN: {result} sectors in companies not in dim_sector")
            checks_passed += 1  # Warning
    
    print(f"\n  Results: {checks_passed} passed, {checks_failed} failed out of 8 checks")
    return checks_failed == 0



# ============================================================
# MAIN PIPELINE
# ============================================================

def main():
    """Main warehouse loading pipeline."""
    print("=" * 70)
    print("B100 INTELLIGENCE - ETL SCRIPT 3: LOAD TO WAREHOUSE")
    print("=" * 70)
    print(f"Database: {DB_URL.replace(os.getenv('POSTGRES_PASSWORD', 'b100pass'), '***')}")
    print(f"Clean data: {CLEAN_DATA_DIR}")
    
    # Check clean data directory
    if not CLEAN_DATA_DIR.exists():
        print(f"\nERROR: Clean data directory not found: {CLEAN_DATA_DIR}")
        print("Run etl/02_clean_and_transform.py first!")
        sys.exit(1)
    
    # Create database engine
    try:
        engine = create_engine(DB_URL)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("\n  Database connection: OK")
    except Exception as e:
        print(f"\nERROR: Cannot connect to database: {e}")
        print("Make sure PostgreSQL is running (docker-compose up db)")
        sys.exit(1)
    
    # Load clean CSVs
    dataframes = {}
    for table_name in ['companies', 'analysis', 'balancesheet',
                       'profitandloss', 'cashflow', 'prosandcons', 'documents']:
        csv_path = CLEAN_DATA_DIR / f'{table_name}.csv'
        if csv_path.exists():
            dataframes[table_name] = pd.read_csv(csv_path, low_memory=False)
            print(f"  Loaded {table_name}: {len(dataframes[table_name])} rows")
        else:
            dataframes[table_name] = pd.DataFrame()
            print(f"  WARNING: {table_name}.csv not found")
    
    # Step 1: Create schema
    create_schema(engine)
    
    # Step 2: Load dimension tables (order matters for FK constraints)
    print("\n" + "-" * 40)
    print("LOADING DIMENSION TABLES")
    print("-" * 40)
    load_dim_health_labels(engine)
    load_dim_sectors(engine, dataframes.get('companies', pd.DataFrame()))
    load_dim_years(engine, dataframes)
    load_dim_companies(engine, dataframes.get('companies', pd.DataFrame()))
    
    # Step 3: Get year_id mapping for fact table loading
    year_map = get_year_id_map(engine)
    print(f"\n  Year map: {len(year_map)} entries")
    
    # Step 4: Load fact tables
    print("\n" + "-" * 40)
    print("LOADING FACT TABLES")
    print("-" * 40)
    load_fact_profit_loss(engine, dataframes.get('profitandloss', pd.DataFrame()), year_map)
    load_fact_balance_sheet(engine, dataframes.get('balancesheet', pd.DataFrame()), year_map)
    load_fact_cash_flow(engine, dataframes.get('cashflow', pd.DataFrame()), year_map)
    load_fact_analysis(engine, dataframes.get('analysis', pd.DataFrame()))
    load_fact_pros_cons(engine, dataframes.get('prosandcons', pd.DataFrame()))
    
    # Step 5: Data quality checks
    all_passed = run_data_quality_checks(engine)
    
    # Final summary
    print("\n" + "=" * 70)
    print("LOAD SUMMARY")
    print("=" * 70)
    with engine.connect() as conn:
        tables_to_check = [
            'dim_company', 'dim_year', 'dim_sector', 'dim_health_label',
            'fact_profit_loss', 'fact_balance_sheet', 'fact_cash_flow',
            'fact_analysis', 'fact_pros_cons'
        ]
        print(f"{'Table':<25} {'Rows':<10}")
        print("-" * 35)
        for table in tables_to_check:
            try:
                count = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
                print(f"  {table:<25} {count:<10}")
            except Exception:
                print(f"  {table:<25} {'N/A':<10}")
    
    if all_passed:
        print("\n✓ All data quality checks PASSED")
        print("Warehouse load complete!")
    else:
        print("\n✗ Some data quality checks FAILED")
        print("Review errors above before proceeding")
        sys.exit(1)


if __name__ == '__main__':
    main()
