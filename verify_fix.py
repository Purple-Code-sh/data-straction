from ai_client import clean_schema
from models import PageExtraction
import json

def verify():
    schema = PageExtraction.model_json_schema()
    print("Original Schema keys (fragment):")
    print(json.dumps(schema, indent=2)[:500])
    
    cleaned = clean_schema(schema)
    print("\nCleaned Schema keys (fragment):")
    cleaned_str = json.dumps(cleaned, indent=2)
    print(cleaned_str[:500])
    
    # Check for problematic keys
    bad_keys = ["default", "title", "additionalProperties", "$defs", "$ref", "anyOf", "oneOf", "allOf"]
    for key in bad_keys:
        if f'"{key}":' in cleaned_str:
            print(f"❌ ERROR: Found prohibited key '{key}' in cleaned schema.")
            return
    
    print("\n✅ Verification SUCCESS: No prohibited keys (anyOf, $defs, $ref, default) found.")

if __name__ == "__main__":
    verify()
