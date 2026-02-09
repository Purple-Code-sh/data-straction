import asyncio
import os
import json
import base64
from openai import AsyncOpenAI
import logging

# Configure minimal logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("verify.local")

# Endpoint: http://localhost:1234/v1
client = AsyncOpenAI(
    base_url="http://localhost:1234/v1",
    api_key="not-needed"
)

MODEL_NAME = "mradermacher/Qwen2.5VL-7B-Instruct-GGUF"

async def test_local_connectivity():
    print(f"Testing connectivity to LM Studio at http://localhost:1234/v1...")
    try:
        # Check available models
        models = await client.models.list()
        print("✅ LM Studio is reachable.")
        print("Available models:")
        found = False
        for m in models.data:
            print(f"- {m.id}")
            if m.id == MODEL_NAME:
                found = True
        
        if found:
            print(f"✅ Model {MODEL_NAME} is loaded.")
        else:
            print(f"⚠️ Model {MODEL_NAME} NOT found in the list. Please check LM Studio.")
            
    except Exception as e:
        print(f"❌ Failed to connect to LM Studio: {e}")
        print("TIP: Make sure LM Studio is running and 'Start Server' is clicked.")
        return False
    return True

async def test_simple_extraction():
    print("\nTesting a simple text prompt (sanity check)...")
    try:
        response = await client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": "Hola, ¿puedes responder en JSON? {'status': 'ok'}"}],
            response_format={"type": "json_object"}
        )
        print(f"✅ Response received: {response.choices[0].message.content}")
    except Exception as e:
        print(f"❌ Extraction test failed: {e}")

if __name__ == "__main__":
    if asyncio.run(test_local_connectivity()):
        asyncio.run(test_simple_extraction())
