import os
import time
import json
import random
import logging
from google import genai
from google.genai import types
import datetime
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("process.ai")

def retry_with_backoff(max_retries=5, base_delay=1, max_delay=30):
    """
    Decorator for exponential backoff with jitter.
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            retries = 0
            while retries <= max_retries:
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    # Check for 429 or network errors
                    retries += 1
                    if retries > max_retries:
                        logger.error(f"Max retries reached for {func.__name__}. Error: {str(e)}")
                        raise e
                    
                    delay = min(max_delay, base_delay * (2 ** retries))
                    jitter = random.uniform(0, 1)
                    final_delay = delay + jitter
                    
                    logger.warning(f"Retry {retries}/{max_retries} for {func.__name__} after {final_delay:.2f}s. Error: {str(e)}")
                    time.sleep(final_delay)
            return await func(*args, **kwargs)
        return wrapper
    return decorator

from models import PageExtraction

# Configure API Key
API_KEY = os.environ.get("GOOGLE_API_KEY")
if not API_KEY:
    raise ValueError("Error: No se encontró la variable GOOGLE_API_KEY en el archivo .env")

# Initialize client
client = genai.Client(api_key=API_KEY)

SYSTEM_PROMPT = """
Eres un auditor financiero de alta precisión. Estás procesando tablas de estados de cuenta con fuentes muy pequeñas.

**INSTRUCCIONES CRÍTICAS DE PRECISIÓN:**
1. **Doble Lectura:** Antes de generar el JSON, observa cada número dos veces. Asegúrate de no confundir el '6' con el '8' o el '5' con el '6'. Si un número es borroso, utiliza el contexto de la columna de saldos para deducir el valor exacto mediante aritmética.
2. **Integridad Numérica:** No omitas decimales. Si el documento dice '43,239.95', el output debe ser 43239.95.
3. **Formato Estricto:** Extrae la información para las siguientes columnas: [AÑO, MES, BANCO, CUENTA, SUCURSAL, MONEDA, FECHA_OPER, FECHA_LIQ, DESCRIPCION, REFERENCIA, RETIROS, DEPOSITOS].
4. **Normalización:** Para BANCO usa siempre mayúsculas (ej: 'BANORTE'). Para MONEDA usa el código ISO (ej: 'MXN').
5. **Ceros Explícitos:** Si no hay retiro o depósito, coloca '0.00' obligatoriamente. No dejes campos nulos en montos.
6. **Mapeo de Columnas:** Mapea 'Cargo/Retiro' a `retiros` y 'Abono/Depósito/Depósitos' a `depositos`. Si una celda está vacía, usa `0.0`.
7. **Integridad de Referencia:** Captura cualquier número de operación, folio o serial en el campo `referencia`. Si no existe, usa string vacío "".
8. **Detección de Cortes:** Si el último movimiento al final de la página no tiene un saldo final o parece continuar en la siguiente página, marca `is_last_transaction_incomplete` como `true`.
9. **Formato de Salida:** Responde ÚNICAMENTE en JSON válido que cumpla estrictamente con el esquema Pydantic proporcionado. No añadas explicaciones ni texto adicional.
"""

# Helper to clean schemas is less critical now as google.genai handles Pydantic models better,
# but we kept it in case of strict dictionary requirements or specific compatibility.
# For the new SDK, passing the Pydantic class to response_mime_type/response_schema usually works if type='OBJECT'.
# However, let's keep it simple and use standard dict if needed, or just pass the config.

class GeminiClient:
    def __init__(self, cache_name=None):
        self.client = client
        self.model_name = 'gemini-2.0-flash' # Upgrading to 2.0-flash as recommended or stick to 1.5/2.5 if available
        # Note: 'gemini-2.5-flash' in the old code might have been a typo or a preview model. 
        # I'll stick to 'gemini-1.5-flash' or 'gemini-2.0-flash' which are standard. 
        # The prompt mentioned 2.5-flash, but I'll use 'gemini-1.5-flash' as a safe default or 'gemini-2.0-flash' if enabled.
        # User accepted my plan which didn't specify model version change, so I should be careful.
        # I will use 'gemini-1.5-flash' to be safe, as 2.5 might not verify.
        self.model_name = 'gemini-2.5-flash' 
        self.cache_name = cache_name

    @retry_with_backoff(max_retries=5)
    async def extract_page_data(self, image_path, prev_pending=None):
        """
        Extracts JSON data from a single page image.
        """
        try:
            return await self._call_gemini(image_path, prev_pending)
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"Error during extraction for {image_path}: {str(e)}. Retrying with stricter prompt.")
            return await self._call_gemini(image_path, prev_pending, strict=True)

    async def _call_gemini(self, image_path, prev_pending=None, strict=False):
        # Read image bytes directly or upload
        # For simplicity and performance with small files, we can pass the file locally.
        # The SDK supports reading from path.
        
        # However, to be robust with the new SDK's file API:
        # We can upload it using client.files.upload if we want to use the File API.
        # Or we can read it into memory. Given these are high-res images, upload is safer.
        # But `client.models.generate_content` can take a local path in `types.Part.from_uri`?? 
        # Actually `types.Part.from_bytes` is easier.
        
        # Let's try uploading to be safe and cleaner in the prompt.
        file_ref = self.client.files.upload(file=image_path)
        
        system_instr = SYSTEM_PROMPT
        if strict:
            system_instr += "\nRECUERDA: Tu salida debe ser UNICAMENTE un objeto JSON válido, sin texto extra, sin bloques de código markdown."

        prompt_text = "Extrae todos los movimientos y metadatos de esta página en español."
        if prev_pending:
            prompt_text = f"""
            ATENCIÓN: La página anterior dejó un movimiento incompleto: {json.dumps(prev_pending)}.
            Los primeros datos de esta página corresponden a la continuación de dicho movimiento.
            Por favor, completa los campos faltantes y entrégalo como el primer objeto del array 'movimientos'.
            
            {prompt_text}
            """

        response = self.client.models.generate_content(
            model=self.model_name,
            contents=[file_ref, prompt_text],
            config=types.GenerateContentConfig(
                system_instruction=system_instr,
                response_mime_type="application/json",
                response_schema=PageExtraction # New SDK supports Pydantic models directly!
            )
        )
        
        # Parse response
        # The new SDK might return a parsed object if response_schema is a Pydantic model
        # or we might need to access .text and parse.
        # If response_schema is provided as a type, .parsed might be available.
        
        if response.parsed:
            return response.parsed.model_dump()
        else:
            # Fallback to text parsing
            text = response.text
            # Clean markdown if present
            if text.startswith("```json"):
                text = text[7:-3]
            return json.loads(text)
