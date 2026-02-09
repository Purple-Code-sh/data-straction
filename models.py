from pydantic import BaseModel, Field
from typing import List, Optional

class Transaction(BaseModel):
    anio: int = Field(..., description="Year of the transaction (YYYY)")
    mes: int = Field(..., description="Month of the transaction (1-12)")
    banco: str = Field(..., description="Name of the bank (e.g., BANORTE)")
    cuenta: str = Field(..., description="Account number")
    sucursal: str = Field("", description="Branch name or code")
    moneda: str = Field(..., description="Currency ISO code (e.g., MXN)")
    fecha_oper: str = Field(..., description="Operation date in DD/MM/YY format")
    fecha_liq: str = Field(..., description="Liquidation date")
    descripcion: str = Field(..., description="Description of the transaction")
    referencia: str = Field("", description="Reference number")
    retiros: float = Field(..., description="Withdrawal amount")
    depositos: float = Field(..., description="Deposit amount")

class PageExtraction(BaseModel):
    saldo_inicial_pagina: float = Field(..., description="Starting balance for this page")
    movimientos: List[Transaction] = Field(..., description="List of transaction movements")
    saldo_final_pagina: float = Field(..., description="Ending balance for this page")
    is_last_transaction_incomplete: bool = Field(..., description="True if the last movement seems cut off or continues on the next page")
    raw_tail_text: str = Field("", description="Fragments of text or partial rows detected after the last complete movement")
