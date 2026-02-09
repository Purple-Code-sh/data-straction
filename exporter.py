import pandas as pd
import json
import os

def generate_report(db_rows, output_path):
    """
    Main entry point for report generation from DB rows.
    db_rows: rows from transactions_stage (pdf_source, page_num, raw_json, audit_warning)
    """
    transactions = []
    audit_results = []
    
    for row in db_rows:
        pdf_source, page_num, raw_json, audit_warning = row
        data = json.loads(raw_json)
        
        # Extract individual transactions
        movimientos = data.get('movimientos', [])
        for tx in movimientos:
            # Flatten transaction data according to new schema
            flat_tx = {
                'AÑO': tx.get('anio'),
                'MES': tx.get('mes'),
                'BANCO': tx.get('banco'),
                'CUENTA': tx.get('cuenta'),
                'SUCURSAL': tx.get('sucursal', ''),
                'MONEDA': tx.get('moneda'),
                'FECHA_OPER': tx.get('fecha_oper'),
                'FECHA_LIQ': tx.get('fecha_liq'),
                'DESCRIPCION': tx.get('descripcion'),
                'REFERENCIA': tx.get('referencia', ''),
                'RETIROS': tx.get('retiros', 0.0),
                'DEPOSITOS': tx.get('depositos', 0.0),
                'PDF_SOURCE': pdf_source,
                'PAGE_NUM': page_num
            }
            
            # 4. Auditoría Interna: Check for zero-rows
            if flat_tx['RETIROS'] == 0.0 and flat_tx['DEPOSITOS'] == 0.0:
                flat_tx['NOTAS_AUDITORIA'] = "Posible fila omitida (Montos en 0)"
            else:
                flat_tx['NOTAS_AUDITORIA'] = ""
                
            transactions.append(flat_tx)
            
        # Extract audit summary info from page metadata
        audit_results.append({
            'pdf_source': pdf_source,
            'page_num': page_num,
            'saldo_inicial': data.get('saldo_inicial_pagina'),
            'saldo_final': data.get('saldo_final_pagina'),
            'status': 'WARNING' if audit_warning else 'OK'
        })
    
    # Export using Pandas
    # Define column order as requested + internal tracking
    cols = ['AÑO', 'MES', 'BANCO', 'CUENTA', 'SUCURSAL', 'MONEDA', 
            'FECHA_OPER', 'FECHA_LIQ', 'DESCRIPCION', 'REFERENCIA', 
            'RETIROS', 'DEPOSITOS', 'NOTAS_AUDITORIA', 'PDF_SOURCE', 'PAGE_NUM']
            
    df_tx = pd.DataFrame(transactions)
    # Reorder columns if they exist
    existing_cols = [c for c in cols if c in df_tx.columns]
    df_tx = df_tx[existing_cols]
    
    df_audit = pd.DataFrame(audit_results)
    
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        df_tx.to_excel(writer, sheet_name='Transactions', index=False)
        df_audit.to_excel(writer, sheet_name='Audit Summary', index=False)
    
    return output_path
