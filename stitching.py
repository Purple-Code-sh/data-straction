from models import Transaction
import json

def merge_transactions(part_a: dict, part_b: dict) -> dict:
    """
    Combines two parts of a transaction split across pages.
    """
    # Combine descriptions
    desc_a = part_a.get("descripcion", "")
    desc_b = part_b.get("descripcion", "")
    combined_desc = f"{desc_a} {desc_b}".strip()
    
    # Financial fields: usually part_b (the continuation) might have the final numbers,
    # or they might be split. We'll prioritize non-zero values.
    # Note: New schema uses 'retiros' and 'depositos'
    retiros = part_b.get("retiros", 0.0) if part_b.get("retiros", 0.0) != 0.0 else part_a.get("retiros", 0.0)
    depositos = part_b.get("depositos", 0.0) if part_b.get("depositos", 0.0) != 0.0 else part_a.get("depositos", 0.0)
    
    # Combined transaction - defaulting strings to empty if not found
    merged = {
        "anio": part_a.get("anio") or part_b.get("anio"),
        "mes": part_a.get("mes") or part_b.get("mes"),
        "banco": part_a.get("banco") or part_b.get("banco"),
        "cuenta": part_a.get("cuenta") or part_b.get("cuenta"),
        "sucursal": part_a.get("sucursal") or part_b.get("sucursal") or "",
        "moneda": part_a.get("moneda") or part_b.get("moneda"),
        "fecha_oper": part_a.get("fecha_oper") or part_b.get("fecha_oper"),
        "fecha_liq": part_a.get("fecha_liq") or part_b.get("fecha_liq"),
        "descripcion": combined_desc,
        "referencia": part_b.get("referencia") or part_a.get("referencia") or "",
        "retiros": retiros,
        "depositos": depositos
    }
    
    # Validation flag (internal use only, though not in schema)
    if (merged["retiros"] == 0.0 and merged["depositos"] == 0.0):
        merged["audit_error"] = True
    else:
        merged["audit_error"] = False
        
    return merged
