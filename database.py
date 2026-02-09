import sqlite3
import os
from datetime import datetime

# RESULTS_DIR is ensured in main.py
DB_PATH = os.path.join("results", "processing_state.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Page log for checkpoints
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pages_log (
            pag_id TEXT PRIMARY KEY,
            pdf_source TEXT,
            page_num INTEGER,
            status TEXT DEFAULT 'PENDING',
            error_msg TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Staging table for raw transactions
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions_stage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pdf_source TEXT,
            page_num INTEGER,
            raw_json TEXT,
            audit_warning BOOLEAN DEFAULT 0,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Audit failures for non-stopping errors
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_failures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pdf_source TEXT,
            page_num INTEGER,
            expected_balance FLOAT,
            actual_balance FLOAT,
            error_details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.commit()
    conn.close()

def log_page(pag_id, pdf_source, page_num, status='PENDING', error_msg=None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO pages_log (pag_id, pdf_source, page_num, status, error_msg, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (pag_id, pdf_source, page_num, status, error_msg, datetime.now()))
    conn.commit()
    conn.close()

def idempotent_save_page(pdf_source, page_num, raw_json, audit_warning=False):
    """
    Ensures that saving a page is idempotent by deleting old data before inserting.
    Uses a transaction to ensure atomicity.
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        cursor.execute("BEGIN TRANSACTION")
        
        # 1. Delete old data for this same page
        cursor.execute("DELETE FROM transactions_stage WHERE pdf_source = ? AND page_num = ?", (pdf_source, page_num))
        
        # 2. Insert new data
        cursor.execute("""
            INSERT INTO transactions_stage (pdf_source, page_num, raw_json, audit_warning)
            VALUES (?, ?, ?, ?)
        """, (pdf_source, page_num, raw_json, audit_warning))
        
        # 3. Update status in pages_log
        pag_id = f"{pdf_source}_{page_num}"
        cursor.execute("""
            UPDATE pages_log 
            SET status = 'COMPLETED', error_msg = NULL, updated_at = ?
            WHERE pag_id = ?
        """, (datetime.now(), pag_id))
        
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def log_audit_failure(pdf_source, page_num, expected, actual, details):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_failures (pdf_source, page_num, expected_balance, actual_balance, error_details)
        VALUES (?, ?, ?, ?, ?)
    """, (pdf_source, page_num, expected, actual, details))
    conn.commit()
    conn.close()

def get_pending_pages():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT pag_id, pdf_source, page_num FROM pages_log WHERE status IN ('PENDING', 'FAILED')")
    rows = cursor.fetchall()
    conn.close()
    return rows

def update_page_status(pag_id, status, error_msg=None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE pages_log 
        SET status = ?, error_msg = ?, updated_at = ?
        WHERE pag_id = ?
    """, (status, error_msg, datetime.now(), pag_id))
    conn.commit()
    conn.close()
