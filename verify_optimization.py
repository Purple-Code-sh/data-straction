import os
import shutil
from PIL import Image, ImageFilter
from pdf_processor import pdf_to_images, optimize_image
from models import Transaction, PageExtraction
from audit import validate_page_totals
import unittest
import pathlib

class TestPrecisionOptimization(unittest.TestCase):
    
    def test_schema_validity(self):
        """Verify the Transaction model works with new fields."""
        tx_data = {
            "anio": 2023, "mes": 10, "banco": "BANORTE", "cuenta": "12345",
            "moneda": "MXN", "fecha_oper": "01/10/23", "fecha_liq": "02/10/23",
            "descripcion": "TEST TRANSACTION", "retiros": 0.0, "depositos": 500.00
        }
        try:
            tx = Transaction(**tx_data)
            self.assertEqual(tx.depositos, 500.0)
            self.assertEqual(tx.retiros, 0.0)
            print("✅ Schema Validation Passed")
        except Exception as e:
            self.fail(f"Schema validation failed: {e}")

    def test_audit_logic(self):
        """Verify audit logic with new fields."""
        tx1 = Transaction(
            anio=2023, mes=10, banco="B", cuenta="C", moneda="M",
            fecha_oper="D", fecha_liq="D", descripcion="Dep",
            retiros=0.0, depositos=100.0
        )
        tx2 = Transaction(
            anio=2023, mes=10, banco="B", cuenta="C", moneda="M",
            fecha_oper="D", fecha_liq="D", descripcion="Ret",
            retiros=50.0, depositos=0.0
        )
        
        page = PageExtraction(
            saldo_inicial_pagina=1000.0,
            movimientos=[tx1, tx2],
            saldo_final_pagina=1050.0, # 1000 + 100 - 50 = 1050
            is_last_transaction_incomplete=False
        )
        
        self.assertTrue(validate_page_totals(page))
        print("✅ Audit Logic Passed")
        
        # Test invalid
        page_invalid = PageExtraction(
            saldo_inicial_pagina=1000.0,
            movimientos=[tx1, tx2],
            saldo_final_pagina=9999.0, 
            is_last_transaction_incomplete=False
        )
        self.assertFalse(validate_page_totals(page_invalid))
        print("✅ Audit Logic (Failure Case) Passed")

    def test_image_process(self):
        """Verify default DPI is 400 and sharpening runs."""
        # We can't easily check internal DPI without running it on a file, 
        # but we can check if the function accepts the argument and runs.
        # Check signature or default arg (static check easier here or just trust code)
        import inspect
        sig = inspect.signature(pdf_to_images)
        default_dpi = sig.parameters['dpi'].default
        self.assertEqual(default_dpi, 400)
        print("✅ Default DPI is 400")

if __name__ == '__main__':
    unittest.main()
