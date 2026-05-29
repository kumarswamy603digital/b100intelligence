#!/usr/bin/env python3
"""
ETL Script 1 - Extract from MySQL/MariaDB SQL Dump
===================================================
Reads the provided .sql dump file, parses INSERT INTO statements for all 7 tables,
converts each table into a pandas DataFrame, and saves as CSV files in data/raw/.

Usage:
    python etl/01_extract_from_mysql.py --input path/to/scriptticker.sql

Tables extracted:
    - companies
    - analysis
    - balancesheet
    - profitandloss
    - cashflow
    - prosandcons
    - documents
"""

import re
import os
import sys
import argparse
import pandas as pd
from pathlib import Path


# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / 'data' / 'raw'


# Known table schemas from the SQL dump
TABLE_SCHEMAS = {
    'companies': [
        'id', 'company_id', 'company_name', 'company_logo', 'website',
        'about_company', 'nse_url', 'bse_url', 'roce', 'roe',
        'face_value', 'book_value', 'dividend_yield', 'market_cap',
        'high_low', 'stock_pe', 'created_at', 'updated_at'
    ],
    'analysis': [
        'id', 'company_id', 'metric_name', 'metric_value',
        'created_at', 'updated_at'
    ],
    'balancesheet': [
        'id', 'company_id', 'year', 'equity_capital', 'reserves',
        'borrowings', 'other_liabilities', 'total_liabilities',
        'fixed_assets', 'cwip', 'investments', 'other_assets',
        'total_assets', 'created_at', 'updated_at'
    ],
    'profitandloss': [
        'id', 'company_id', 'year', 'sales', 'expenses',
        'operating_profit', 'opm_pct', 'other_income', 'interest',
        'depreciation', 'profit_before_tax', 'tax_pct', 'net_profit',
        'eps', 'dividend_payout_pct', 'created_at', 'updated_at'
    ],
    'cashflow': [
        'id', 'company_id', 'year', 'operating_activity',
        'investing_activity', 'financing_activity', 'net_cash_flow',
        'created_at', 'updated_at'
    ],
    'prosandcons': [
        'id', 'company_id', 'is_pro', 'text', 'created_at', 'updated_at'
    ],
    'documents': [
        'id', 'company_id', 'year', 'document_type', 'document_url',
        'created_at', 'updated_at'
    ],
}



def parse_sql_value(value: str) -> str:
    """Parse a single SQL value, handling quotes, escapes, and NULLs."""
    value = value.strip()
    if value.upper() == 'NULL':
        return None
    # Remove surrounding quotes
    if (value.startswith("'") and value.endswith("'")) or \
       (value.startswith('"') and value.endswith('"')):
        value = value[1:-1]
    # Unescape common SQL escape sequences
    value = value.replace("\\'", "'")
    value = value.replace('\\"', '"')
    value = value.replace('\\\\', '\\')
    value = value.replace('\\n', '\n')
    value = value.replace('\\r', '\r')
    value = value.replace('\\t', '\t')
    return value


def split_sql_values(values_str: str) -> list:
    """
    Split a SQL VALUES row into individual values,
    respecting quoted strings that may contain commas.
    """
    values = []
    current = ''
    in_quotes = False
    quote_char = None
    escape_next = False
    
    for char in values_str:
        if escape_next:
            current += char
            escape_next = False
            continue
        if char == '\\':
            current += char
            escape_next = True
            continue
        if char in ("'", '"') and not in_quotes:
            in_quotes = True
            quote_char = char
            current += char
            continue
        if char == quote_char and in_quotes:
            in_quotes = False
            quote_char = None
            current += char
            continue
        if char == ',' and not in_quotes:
            values.append(current.strip())
            current = ''
            continue
        current += char
    
    if current.strip():
        values.append(current.strip())
    
    return values



def extract_insert_rows(sql_content: str, table_name: str) -> list:
    """
    Extract all rows from INSERT INTO statements for a given table.
    Handles multi-row INSERTs: INSERT INTO table VALUES (...), (...), ...;
    """
    rows = []
    
    # Pattern to match INSERT INTO statements for this table
    # Handles: INSERT INTO `table` VALUES, INSERT INTO table VALUES,
    # INSERT INTO `table` (...) VALUES
    pattern = rf"INSERT\s+INTO\s+[`'\"]?{re.escape(table_name)}[`'\"]?\s*(?:\([^)]*\))?\s*VALUES\s*"
    
    # Find all INSERT statements for this table
    for match in re.finditer(pattern, sql_content, re.IGNORECASE):
        start_pos = match.end()
        
        # Extract the values section until the statement ends with ;
        depth = 0
        in_quotes = False
        quote_char = None
        escape_next = False
        current_row = ''
        pos = start_pos
        
        while pos < len(sql_content):
            char = sql_content[pos]
            
            if escape_next:
                current_row += char
                escape_next = False
                pos += 1
                continue
            
            if char == '\\':
                current_row += char
                escape_next = True
                pos += 1
                continue
            
            if char in ("'", '"') and not in_quotes:
                in_quotes = True
                quote_char = char
                current_row += char
                pos += 1
                continue
            
            if in_quotes and char == quote_char:
                in_quotes = False
                quote_char = None
                current_row += char
                pos += 1
                continue
            
            if not in_quotes:
                if char == '(':
                    if depth == 0:
                        current_row = ''
                    else:
                        current_row += char
                    depth += 1
                elif char == ')':
                    depth -= 1
                    if depth == 0:
                        # End of a row
                        values = split_sql_values(current_row)
                        parsed_values = [parse_sql_value(v) for v in values]
                        rows.append(parsed_values)
                        current_row = ''
                    else:
                        current_row += char
                elif char == ';' and depth == 0:
                    break
                else:
                    if depth > 0:
                        current_row += char
            else:
                current_row += char
            
            pos += 1
    
    return rows



def detect_columns_from_sql(sql_content: str, table_name: str) -> list:
    """
    Try to detect column names from CREATE TABLE statement in the SQL dump.
    Falls back to the predefined schema if not found.
    """
    # Pattern for CREATE TABLE with column definitions
    pattern = rf"CREATE\s+TABLE\s+[`'\"]?{re.escape(table_name)}[`'\"]?\s*\((.*?)\)\s*(?:ENGINE|;)"
    match = re.search(pattern, sql_content, re.IGNORECASE | re.DOTALL)
    
    if match:
        create_body = match.group(1)
        columns = []
        for line in create_body.split('\n'):
            line = line.strip().rstrip(',')
            # Skip constraints, keys, indexes
            if any(kw in line.upper() for kw in ['PRIMARY KEY', 'KEY ', 'INDEX', 'UNIQUE', 'CONSTRAINT', 'FOREIGN']):
                continue
            # Extract column name
            col_match = re.match(r'[`"\']?(\w+)[`"\']?\s+', line)
            if col_match:
                columns.append(col_match.group(1))
        if columns:
            return columns
    
    # Fallback to predefined schema
    return TABLE_SCHEMAS.get(table_name, [])


def extract_columns_from_insert(sql_content: str, table_name: str) -> list:
    """
    Try to extract column names from INSERT INTO table (col1, col2, ...) VALUES
    """
    pattern = rf"INSERT\s+INTO\s+[`'\"]?{re.escape(table_name)}[`'\"]?\s*\(([^)]+)\)\s*VALUES"
    match = re.search(pattern, sql_content, re.IGNORECASE)
    
    if match:
        cols_str = match.group(1)
        columns = [c.strip().strip('`"\'') for c in cols_str.split(',')]
        return columns
    
    return []



def extract_table(sql_content: str, table_name: str) -> pd.DataFrame:
    """
    Extract a single table from the SQL dump into a pandas DataFrame.
    """
    print(f"\n{'='*60}")
    print(f"Extracting table: {table_name}")
    print(f"{'='*60}")
    
    # Get column names
    columns = extract_columns_from_insert(sql_content, table_name)
    if not columns:
        columns = detect_columns_from_sql(sql_content, table_name)
    if not columns:
        columns = TABLE_SCHEMAS.get(table_name, [])
    
    # Extract rows
    rows = extract_insert_rows(sql_content, table_name)
    
    if not rows:
        print(f"  WARNING: No data found for table '{table_name}'")
        return pd.DataFrame(columns=columns)
    
    # Handle column count mismatch
    if columns and rows:
        row_len = len(rows[0])
        col_len = len(columns)
        if row_len != col_len:
            print(f"  WARNING: Column count ({col_len}) != row value count ({row_len})")
            # Generate generic column names if mismatch
            if row_len > col_len:
                columns = columns + [f'col_{i}' for i in range(col_len, row_len)]
            else:
                columns = columns[:row_len]
    
    df = pd.DataFrame(rows, columns=columns if columns else None)
    
    print(f"  Rows extracted: {len(df)}")
    print(f"  Columns ({len(df.columns)}): {list(df.columns)}")
    print(f"  Sample (first 2 rows):")
    print(df.head(2).to_string(index=False, max_colwidth=40))
    
    return df


def main(sql_file_path: str):
    """
    Main extraction pipeline.
    Reads SQL dump and extracts all 7 tables to CSV files.
    """
    print("=" * 70)
    print("B100 INTELLIGENCE - ETL SCRIPT 1: EXTRACT FROM SQL DUMP")
    print("=" * 70)
    
    # Ensure output directory exists
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    # Read the SQL file
    sql_path = Path(sql_file_path)
    if not sql_path.exists():
        print(f"ERROR: SQL file not found: {sql_path}")
        sys.exit(1)
    
    print(f"\nReading SQL file: {sql_path}")
    print(f"File size: {sql_path.stat().st_size / (1024*1024):.2f} MB")
    
    with open(sql_path, 'r', encoding='utf-8', errors='replace') as f:
        sql_content = f.read()
    
    print(f"Content length: {len(sql_content):,} characters")


    # Tables to extract
    tables = ['companies', 'analysis', 'balancesheet', 'profitandloss',
              'cashflow', 'prosandcons', 'documents']
    
    # Also try common alternative table names from SQL dumps
    table_aliases = {
        'companies': ['companies', 'company', 'tbl_companies'],
        'analysis': ['analysis', 'tbl_analysis', 'company_analysis'],
        'balancesheet': ['balancesheet', 'balance_sheet', 'tbl_balancesheet'],
        'profitandloss': ['profitandloss', 'profit_and_loss', 'profit_loss', 'tbl_profitandloss'],
        'cashflow': ['cashflow', 'cash_flow', 'tbl_cashflow'],
        'prosandcons': ['prosandcons', 'pros_and_cons', 'pros_cons', 'tbl_prosandcons'],
        'documents': ['documents', 'document', 'tbl_documents'],
    }
    
    results = {}
    total_rows = 0
    
    for table in tables:
        df = None
        # Try the primary name first, then aliases
        names_to_try = table_aliases.get(table, [table])
        for name in names_to_try:
            df = extract_table(sql_content, name)
            if not df.empty:
                break
        
        if df is None or df.empty:
            print(f"\n  SKIPPED: No data found for table '{table}' (tried: {names_to_try})")
            df = pd.DataFrame()
        
        # Save to CSV
        output_path = RAW_DATA_DIR / f'{table}.csv'
        df.to_csv(output_path, index=False)
        results[table] = len(df)
        total_rows += len(df)
        print(f"  Saved to: {output_path}")
    
    # Summary
    print("\n" + "=" * 70)
    print("EXTRACTION SUMMARY")
    print("=" * 70)
    print(f"{'Table':<20} {'Rows':<10} {'Status'}")
    print("-" * 45)
    for table, count in results.items():
        status = "✓ OK" if count > 0 else "✗ EMPTY"
        print(f"{table:<20} {count:<10} {status}")
    print("-" * 45)
    print(f"{'TOTAL':<20} {total_rows:<10}")
    print(f"\nOutput directory: {RAW_DATA_DIR}")
    print("Extraction complete!")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Extract tables from MySQL/MariaDB SQL dump file'
    )
    parser.add_argument(
        '--input', '-i',
        type=str,
        default=str(PROJECT_ROOT / 'data' / 'raw' / 'scriptticker.sql'),
        help='Path to the SQL dump file (default: data/raw/scriptticker.sql)'
    )
    args = parser.parse_args()
    main(args.input)
