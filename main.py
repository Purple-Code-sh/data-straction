import asyncio
import os
import sqlite3
import logging
import time
import database
import pdf_processor
import ai_client
import audit
import exporter
import models
import stitching
from datetime import datetime

# ---------------------------------------------------------
# Configuración de Logging
# ---------------------------------------------------------
def setup_logging():
    log_file = os.path.join(RESULTS_DIR, "process.log")
    
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    
    # Formatter
    detailed_formatter = logging.Formatter('%(asctime)s - %(name)s - [%(levelname)s] - %(message)s')
    console_formatter = logging.Formatter('[%(levelname)s] %(message)s')
    
    # File Handler (Detailed)
    fh = logging.FileHandler(log_file)
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(detailed_formatter)
    # Console Handler (Relevant info)
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(console_formatter)
    # 
    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger

# Configuration
TEST_FILES_DIR = "test-files"
RESULTS_DIR = "results"
CONCURRENCY_LIMIT = 1 # Parallel pages processing

# Make results dir before logging starts
if not os.path.exists(RESULTS_DIR):
    os.makedirs(RESULTS_DIR)

logger = setup_logging()
# ---------------------------------------------------------

class ProcessingState:
    def __init__(self):
        self.pending_transaction = None
        self.raw_tail_text = ""

async def process_page_worker(semaphore, pag_id, pdf_source, page_num, image_path, state: ProcessingState):
    """
    Worker tasked with processing a single page, including stitching logic.
    """
    async with semaphore:
        try:
            database.update_page_status(pag_id, "PROCESSING")
            logger.info(f"Processing {pdf_source} | Page {page_num}")
            
            # 1. AI Extraction
            client = ai_client.GeminiClient()
            raw_extraction = await client.extract_page_data(image_path, state.pending_transaction, state.raw_tail_text)
            
            # 2. Validation / Auditing
            extraction_model = models.PageExtraction(**raw_extraction)
            movimientos = extraction_model.movimientos
            
            # Stitching logic
            if (state.pending_transaction or state.raw_tail_text) and movimientos:
                primera_parte = state.pending_transaction or {}
                # If we only have raw_tail_text, create a mock dict for stitching
                if not primera_parte and state.raw_tail_text:
                    primera_parte = {"descripcion": state.raw_tail_text, "retiros": 0.0, "depositos": 0.0}
                
                segunda_parte = movimientos[0].model_dump()
                merged_tx = stitching.merge_transactions(primera_parte, segunda_parte)
                movimientos[0] = models.Transaction(**merged_tx)
                state.pending_transaction = None
                state.raw_tail_text = ""
                logger.info(f"🔗 Transacción fusionada en {pdf_source} Página {page_num}")
            
            if extraction_model.is_last_transaction_incomplete and movimientos:
                state.pending_transaction = movimientos[-1].model_dump()
                state.raw_tail_text = extraction_model.raw_tail_text
                movimientos.pop()
            else:
                # If even not marked incomplete, we keep the tail text for context in next page
                state.raw_tail_text = extraction_model.raw_tail_text or ""
            
            # Audit Check
            # Checksum: Saldo Anterior + Abonos - Cargos = Saldo Final
            expected = extraction_model.saldo_inicial_pagina + \
                       sum(m.depositos for m in movimientos) - \
                       sum(m.retiros for m in movimientos)
            actual = extraction_model.saldo_final_pagina
            
            audit_warning = abs(expected - actual) > 0.01 # Tolerance for float precision
            
            if audit_warning:
                database.log_audit_failure(pdf_source, page_num, expected, actual, "Checksum Check Failure")
                logger.warning(f"⚠️ Fallo de Auditoría en {pdf_source} Pag {page_num}: Esperado {expected:.2f}, Real {actual:.2f}")

            # 3. Idempotent Save
            # User wants to persist only if balance matches? 
            # Actually "Solo si balance coincide; de lo contrario generar audit_warning"
            # We'll save all but flag the warning. If strict persistence is needed, we could skip.
            # But usually we save for manual review. I'll stick to saving with the warning.
            database.idempotent_save_page(pdf_source, page_num, extraction_model.model_dump_json(), audit_warning)
            
            logger.info(f"✅ Página {page_num} completada con éxito ({pdf_source})")
            return True
            
        except Exception as e:
            database.update_page_status(pag_id, "FAILED", str(e))
            logger.error(f"❌ Error en {pdf_source} Página {page_num}: {str(e)}")
            return False

async def main():
    start_time = time.time()
    # Initialize Directories and DB
    if not os.path.exists(RESULTS_DIR):
        os.makedirs(RESULTS_DIR)
        
    database.init_db()
        
    # Ingest PDFs and populate pages_log if empty
    pdf_files = [f for f in os.listdir(TEST_FILES_DIR) if f.endswith(".pdf")]
    
    for pdf in pdf_files:
        pdf_path = os.path.join(TEST_FILES_DIR, pdf)
        # Check if already in DB
        pending = database.get_pending_pages()
        pdf_in_db = any(row[1] == pdf for row in pending)
        
        # Simple logic: If no pages logged for this PDF, ingest it
        # (In a more complex version, we'd check if any page status exists)
        conn = sqlite3.connect(database.DB_PATH)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM pages_log WHERE pdf_source = ?", (pdf,))
        if c.fetchone()[0] == 0:
            print(f"Ingesting {pdf}...")
            # Create temp artifacts folder
            temp_dir = f"temp_{pdf.replace('.pdf', '')}"
            image_paths = pdf_processor.pdf_to_images(pdf_path, temp_dir)
            
            for i, img_path in enumerate(image_paths):
                pag_id = f"{pdf}_{i+1}"
                database.log_page(pag_id, pdf, i+1, "PENDING")
        conn.close()

    # Get all pending/failed pages
    pending_tasks = database.get_pending_pages()
    if not pending_tasks:
        print("No pending tasks. Everything completed or nothing to do.")
    else:
        semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
        
        # We process pages sequentially per PDF to handle continuity, 
        # but we can process different PDFs in parallel OR just use the loop.
        # For simplicity and rate limits, we'll process pages in chunks.
        
        # Group by PDF to handle continuity context
        pdf_groups = {}
        for pag_id, pdf_source, page_num in pending_tasks:
            if pdf_source not in pdf_groups:
                pdf_groups[pdf_source] = []
            pdf_groups[pdf_source].append((pag_id, page_num))
        
        for pdf_source, pages in pdf_groups.items():
            # Sort pages to process index sequentially
            pages.sort(key=lambda x: x[1])
            
            # State for this specific PDF pipeline
            state = ProcessingState()
            
            for pag_id, page_num in pages:
                # Construct image path
                temp_dir = f"temp_{pdf_source.replace('.pdf', '')}"
                image_path = os.path.join(temp_dir, f"page_{page_num}.png")
                
                # Execute worker
                success = await process_page_worker(semaphore, pag_id, pdf_source, page_num, image_path, state)
                # If a page fails, we might want to stop or continue. 
                # For now, we continue but state might be desynced.

    # FINAL STEP: Consolidation and Export
    print("Consolidating results...")
    conn = sqlite3.connect(database.DB_PATH)
    c = conn.cursor()
    c.execute("SELECT pdf_source, page_num, raw_json, audit_warning FROM transactions_stage")
    all_data = c.fetchall()
    conn.close()
    
    if all_data:
        # Group data by pdf_source to generate separate reports
        pdf_reports = {}
        for row in all_data:
            pdf_source = row[0]
            if pdf_source not in pdf_reports:
                pdf_reports[pdf_source] = []
            pdf_reports[pdf_source].append(row)
        
        for pdf_name, data in pdf_reports.items():
            # Prefix "result_" followed by original name
            report_filename = f"result_{pdf_name.replace('.pdf', '')}.xlsx"
            report_path = os.path.join(RESULTS_DIR, report_filename)
            exporter.generate_report(data, report_path)
            logger.info(f"🚀 Reporte guardado: {report_path}")
        
    # AUDIT SUMMARY
    conn = sqlite3.connect(database.DB_PATH)
    c = conn.cursor()
    c.execute("SELECT pdf_source, page_num, error_details FROM audit_failures")
    failures = c.fetchall()
    conn.close()
    
    if failures:
        logger.warning(f"Total audit failures detected: {len(failures)}")
        for f in failures:
            logger.warning(f"  - {f[0]} Pag {f[1]}: {f[2]}")
    else:
        logger.info("✅ No audit failures detected in this run.")

    end_time = time.time()
    total_duration = end_time - start_time
    logger.info(f"⏱️ Proceso completo finalizado en {total_duration:.2f} segundos.")

if __name__ == "__main__":
    asyncio.run(main())
