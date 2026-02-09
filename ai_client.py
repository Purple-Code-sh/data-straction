import os
import time
import json
import random
import logging
import base64
from openai import AsyncOpenAI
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
                    retries += 1
                    if retries > max_retries:
                        logger.error(f"Max retries reached for {func.__name__}. Error: {str(e)}")
                        raise e
                    
                    delay = min(max_delay, base_delay * (2 ** retries))
                    jitter = random.uniform(0, 1)
                    final_delay = delay + jitter
                    
                    logger.warning(f"Retry {retries}/{max_retries} for {func.__name__} after {final_delay:.2f}s. Error: {str(e)}")
                    # For local inference, shorter wait might be better, but standard backoff is fine.
                    time.sleep(final_delay)
            return await func(*args, **kwargs)
        return wrapper
    return decorator

from models import PageExtraction

def encode_image_to_base64(image_path):
    """
    Reads an image file and encodes it as a base64 string.
    """
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

# Initialize AsyncOpenAI for local LM Studio
# Endpoint: http://localhost:1234/v1
client = AsyncOpenAI(
    base_url="http://localhost:1234/v1",
    api_key="not-needed" # LM Studio doesn't require an API key by default
)

# Requested Model
MODEL_NAME = "mradermacher/Qwen2.5VL-7B-Instruct-GGUF"

class LocalLMClient:
    def __init__(self):
        self.client = client
        self.model_name = MODEL_NAME

    @retry_with_backoff(max_retries=5)
    async def extract_page_data(self, image_path, prev_pending=None):
        """
        Extracts JSON data from a single page image using local LM Studio.
        """
        try:
            return await self._call_local_lm(image_path, prev_pending)
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"Error during extraction for {image_path}: {str(e)}. Retrying with stricter prompt.")
            return await self._call_local_lm(image_path, prev_pending, strict=True)

    async def _call_local_lm(self, image_path, prev_pending=None, strict=False):
        # Convert image to Base64 for the API call
        base64_image = encode_image_to_base64(image_path)
        
        # System Prompt of High Precision
        pending_context = f"La página anterior dejó un movimiento incompleto: {json.dumps(prev_pending)}. Úsalo para completar el primer movimiento de esta página." if prev_pending else ""
        
        system_instr = f"""Eres un auditor financiero experto en visión por computadora. Tu tarea es extraer con precisión absoluta los movimientos bancarios de la imagen adjunta.
**REGLAS DE ORO:**
1. **Doble Verificación:** Revisa cada carácter numérico dos veces para evitar confusiones entre '6' y '8', o '5' y '6'.
2. **Contexto de Continuidad:** {pending_context} Si el último movimiento de la página anterior quedó incompleto, utiliza los primeros datos de esta página para completarlo.
3. **Formato Numérico:** Los montos en RETIROS y DEPOSITOS deben ser números flotantes sin comas ni símbolos monetarios.
4. **Respuesta Estricta:** Devuelve únicamente un objeto JSON que valide con el esquema Pydantic definido. No incluyas texto explicativo.

Esquema JSON Requerido:
{json.dumps(PageExtraction.model_json_schema(), indent=2)}
"""

        if strict:
            system_instr += "\nRECUERDA: Tu salida debe ser UNICAMENTE el objeto JSON, sin bloques de código ```json ni comentarios."

        messages = [
            {
                "role": "system",
                "content": system_instr
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text", 
                        "text": "Extrae todos los movimientos bancarios, con sus datos exactos y sus metadatos, que están en esta página en español siguiendo el esquema JSON proporcionado."
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}"
                        }
                    }
                ]
            }
        ]

        # Call local LM Studio with high timeout
        response = await self.client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            response_format={"type": "text"},
            timeout=150.0
        )
        
        content = response.choices[0].message.content
        
        # Clean markdown if present (though response_format should help)
        if content.startswith("```json"):
            content = content[7:-3].strip()
        elif content.startswith("```"):
            content = content[3:-3].strip()
            
        return json.loads(content)

# We'll alias it as GeminiClient to avoid breaking main.py, or update main.py to use LocalLMClient
GeminiClient = LocalLMClient
