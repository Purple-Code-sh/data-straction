import os
import time
import json
import random
import logging
import base64
from openai import AsyncOpenAI
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("process.ai")

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------
EXTRACTION_MODE = os.environ.get("EXTRACTION_MODE", "local").lower() # "api" or "local"
MODEL_NAME_LOCAL = "mradermacher/Qwen2.5VL-7B-Instruct-GGUF"
MODEL_NAME_API = "gemini-2.0-flash" 

# ---------------------------------------------------------
# Shared Utilities
# ---------------------------------------------------------
def retry_with_backoff(max_retries=5, base_delay=1, max_delay=30):
    """Decorator for exponential backoff with jitter."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            retries = 0
            while retries <= max_retries:
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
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

def encode_image_to_base64(image_path):
    """Reads an image file and encodes it as a base64 string."""
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

from models import PageExtraction

# ---------------------------------------------------------
# Engines Implementation
# ---------------------------------------------------------

class LocalLMClient:
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url="http://localhost:1234/v1",
            api_key="not-needed"
        )
        self.model_name = MODEL_NAME_LOCAL

    @retry_with_backoff(max_retries=5)
    async def extract_page_data(self, image_path, prev_pending=None, prev_tail=None):
        """
        Extracts JSON data from a single page image using local LM Studio.
        """
        try:
            return await self._call_local_lm(image_path, prev_pending, prev_tail)
        except Exception as e:
            logger.warning(f"Error during local extraction: {str(e)}. Retrying.")
            return await self._call_local_lm(image_path, prev_pending, prev_tail)

    async def _call_local_lm(self, image_path, prev_pending=None, prev_tail=None):
        base64_image = encode_image_to_base64(image_path)
        pending_context = f"La página anterior dejó un movimiento incompleto: {json.dumps(prev_pending)}." if prev_pending else ""
        tail_context = f"Residuos de texto/fragmentos del final de la página anterior: '{prev_tail}'." if prev_tail else ""
        
        system_instr = f"""Eres un auditor financiero experto en visión por computadora. Tu tarea es extraer con precisión absoluta los movimientos bancarios de la imagen adjunta.
**REGLAS DE ORO:**
1. **Doble Verificación:** Revisa cada carácter numérico dos veces para evitar confusiones entre '6' y '8', o '5' y '6'.
2. **Contexto de Continuidad:** {pending_context} {tail_context} Si el último movimiento de la página anterior quedó incompleto, utiliza los primeros datos de esta página para completarlo. Prioridad absoluta a la fusión.
3. **Captura de Huérfanos:** Si una fila tiene fecha o concepto pero carece de monto al final de la página, agrégala al JSON con montos en 0.0 y marca is_last_transaction_incomplete: true.
4. **Análisis de Residuos:** Transcribe cualquier texto detectado entre el final de la tabla y el pie de página en el campo raw_tail_text.
5. **Formato Numérico:** Los montos en RETIROS y DEPOSITOS deben ser números flotantes sin comas ni símbolos monetarios.
6. **Respuesta Estricta:** Devuelve únicamente un objeto JSON que valide con el esquema Pydantic definido. No incluyas texto explicativo.

Esquema JSON Requerido:
{json.dumps(PageExtraction.model_json_schema(), indent=2)}
"""
        messages = [
            {"role": "system", "content": system_instr},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Extrae todos los movimientos bancarios, con sus datos exactos y sus metadatos, que están en esta página en español siguiendo el esquema JSON proporcionado."},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{base64_image}"}}
                ]
            }
        ]

        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            response_format={"type": "text"},
            timeout=150.0
        )
        content = response.choices[0].message.content.strip()
        if content.startswith("```json"): content = content[7:-3].strip()
        elif content.startswith("```"): content = content[3:-3].strip()
        return json.loads(content)


class GeminiAPIClient:
    def __init__(self):
        self.api_key = os.environ.get("GOOGLE_API_KEY")
        if not self.api_key:
            raise ValueError("Error: No se encontró la variable GOOGLE_API_KEY en el archivo .env")
        self.client = genai.Client(api_key=self.api_key)
        self.model_name = MODEL_NAME_API

    @retry_with_backoff(max_retries=5)
    async def extract_page_data(self, image_path, prev_pending=None, prev_tail=None):
        try:
            return await self._call_api(image_path, prev_pending, prev_tail)
        except Exception as e:
            logger.warning(f"Error during API extraction: {str(e)}. Retrying.")
            return await self._call_api(image_path, prev_pending, prev_tail)

    async def _call_api(self, image_path, prev_pending=None, prev_tail=None):
        file_ref = self.client.files.upload(file=image_path)
        pending_context = f"La página anterior dejó un movimiento incompleto: {json.dumps(prev_pending)}." if prev_pending else ""
        tail_context = f"Residuos de texto/fragmentos del final de la página anterior: '{prev_tail}'." if prev_tail else ""
        
        system_instr = f"""Eres un auditor financiero experto en visión por computadora. Tu tarea es extraer con precisión absoluta los movimientos bancarios de la imagen adjunta.
**REGLAS DE ORO:**
1. **Doble Verificación:** Revisa cada carácter numérico dos veces para evitar confusiones entre '6' y '8', o '5' y '6'.
2. **Contexto de Continuidad:** {pending_context} {tail_context} Si el último movimiento de la página anterior quedó incompleto, utiliza los primeros datos de esta página para completarlo. Prioridad absoluta a la fusión.
3. **Captura de Huérfanos:** Si una fila tiene fecha o concepto pero carece de monto al final de la página, agrégala al JSON con montos en 0.0 y marca is_last_transaction_incomplete: true.
4. **Análisis de Residuos:** Transcribe cualquier texto detectado entre el final de la tabla y el pie de página en el campo raw_tail_text.
5. **Formato Numérico:** Los montos en RETIROS y DEPOSITOS deben ser números flotantes sin comas ni símbolos monetarios.
6. **Respuesta Estricta:** Devuelve únicamente un objeto JSON que valide con el esquema Pydantic definido. No incluyas texto explicativo.
"""
        prompt_text = "Extrae todos los movimientos bancarios, con sus datos exactos y sus metadatos, que están en esta página en español siguiendo el esquema JSON proporcionado."

        response = self.client.models.generate_content(
            model=self.model_name,
            contents=[file_ref, prompt_text],
            config=types.GenerateContentConfig(
                system_instruction=system_instr,
                response_mime_type="application/json",
                response_schema=PageExtraction
            )
        )
        if response.parsed: return response.parsed.model_dump()
        text = response.text.strip()
        if text.startswith("```json"): text = text[7:-3].strip()
        return json.loads(text)

# ---------------------------------------------------------
# Dynamic Selector (Factory)
# ---------------------------------------------------------
def GeminiClient():
    """
    Factory function that returns the appropriate client based on EXTRACTION_MODE.
    """
    if EXTRACTION_MODE == "api":
        logger.info("Using ENGINE: Google Gemini API")
        return GeminiAPIClient()
    else:
        logger.info("Using ENGINE: Local LM Studio (Qwen2.5-VL)")
        return LocalLMClient()
