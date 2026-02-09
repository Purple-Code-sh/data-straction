from models import PageExtraction

def validate_page_totals(extraction: PageExtraction) -> bool:
    """
    Validates the mathematical consistency of a page:
    Saldo Inicial + Sum(Depositos) - Sum(Retiros) == Saldo Final
    """
    # Calculate totals from the list of movements
    total_depositos = sum(m.depositos for m in extraction.movimientos)
    total_retiros = sum(m.retiros for m in extraction.movimientos)
    
    expected_final = extraction.saldo_inicial_pagina + total_depositos - total_retiros
    
    # Use a small epsilon for float comparison
    is_valid = abs(expected_final - extraction.saldo_final_pagina) < 0.01
    return is_valid

def audit_record(extraction: PageExtraction):
    """
    Returns a flag indicating if an audit warning should be raised.
    """
    if not validate_page_totals(extraction):
        return True
    return False
