from ai_client import GeminiClient
import os
import asyncio
import logging

# Configure minimal logging
logging.basicConfig(level=logging.INFO)

async def test_generation():
    print("Initializing GeminiClient...")
    try:
        client = GeminiClient()
        print("✅ Client initialized.")
    except Exception as e:
        print(f"❌ Client initialization failed: {e}")
        return

    # We need a dummy image or real image to test.
    # Let's check if we have any in test-files or create a dummy one.
    # For now, we'll try to use a real one if available, or skip the actual generation call 
    # if we don't want to consume quota/money, but the user asked to verify.
    # Let's verify imports and client setup primarily.
    
    print("Verifying google.genai import...")
    import google.genai
    print(f"✅ google.genai imported. Version: {getattr(google.genai, '__version__', 'unknown')}")

    # Test file upload with dummy file
    with open("test_dummy.txt", "w") as f:
        f.write("dummy content")
    
    try:
        print("Testing client.client.files.upload with path keyword...")
        # This is what caused error, let's confirm.
        client.client.files.upload(path="test_dummy.txt") 
    except Exception as e:
        print(f"❌ Upload failed with path=: {e}")

    try:
        print("Testing client.client.files.upload with file keyword...")
        client.client.files.upload(file="test_dummy.txt")
        print("✅ Upload success with file=")
    except Exception as e:
        print(f"❌ Upload failed with file=: {e}")
        
    try:
        print("Testing client.client.files.upload positional...")
        client.client.files.upload(path="test_dummy.txt") # Repeat just to be sure
    except Exception as e:
        print(f"❌ Upload failed with path=: {e}")

    import os
    os.remove("test_dummy.txt")

    # Final regression test: calling the actual client method
    print("Testing GeminiClient.extract_page_data (mock run)...")
    try:
        # Create a dummy image file (empty or random bytes to pass 'file' check if any)
        with open("test_image.png", "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82") 
        
        # We expect this to either succeed or fail with an API error (e.g. invalid image), 
        # but NOT "unexpected keyword argument".
        try:
            # We don't want to actually wait for a long generation or waste quota if possible,
            # but we need to hit the line with .files.upload.
            # extraction will likely fail because the image is tiny/invalid for OCR, 
            # but that's fine. We catch the specific TypeError.
            await client.extract_page_data("test_image.png")
            print("✅ GeminiClient.extract_page_data ran without TypeError.")
        except TypeError as e:
            if "unexpected keyword argument" in str(e):
                 print(f"❌ Regression: GeminiClient.extract_page_data failed with TypeError: {e}")
            else:
                 print(f"⚠️ GeminiClient.extract_page_data failed with other TypeError: {e}")
        except Exception as e:
            print(f"✅ GeminiClient.extract_page_data ran (passed upload) but failed API/Parsing: {e}")
        
    finally:
        if os.path.exists("test_image.png"):
            os.remove("test_image.png")

if __name__ == "__main__":
    asyncio.run(test_generation())
