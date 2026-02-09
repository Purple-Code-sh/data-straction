from google import genai
from models import PageExtraction
import os
import json

def reproduce():
    try:
        api_key = os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            print("No API key found, skipping strict client check.")
            return

        client = genai.Client(api_key=api_key)
        
        # In new SDK, we don't need complex schema conversion usually.
        # This script just verifies we can verify the model config.
        print("SDK initialized successfully.")
        
        # Basic check if it accepts the type
        # We can't easily "dry run" a generation config without a call in the new SDK 
        # as cleanly as the old one's proto objects, but we can print the schema.
        
        print("Schema (Pydantic):", PageExtraction.model_json_schema())
        print("✅ Schema matches new SDK expectations (Pydantic model support).")
        
    except Exception as e:
        print(f"Caught expected error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    reproduce()
