import fitz  # PyMuPDF
from PIL import Image, ImageOps, ImageEnhance, ImageFilter
import os
import pathlib

def pdf_to_images(pdf_path, output_dir, dpi=600):
    """
    Converts each page of a PDF into a high-resolution image.
    """
    pathlib.Path(output_dir).mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    image_paths = []
    
    for i in range(len(doc)):
        page = doc.load_page(i)
        pix = page.get_pixmap(matrix=fitz.Matrix(dpi/72, dpi/72))
        
        image_name = f"page_{i+1}.png"
        image_path = os.path.join(output_dir, image_name)
        pix.save(image_path)
        
        # Optimize image immediately after saving
        optimized_path = optimize_image(image_path)
        image_paths.append(optimized_path)
        
    doc.close()
    return image_paths

def optimize_image(image_path):
    """
    Applies grayscale, cropping, and contrast enhancement for better OCR.
    """
    with Image.open(image_path) as img:
        # Step 1: Safety Crop (Márgenes 2%, Footer 2%)
        width, height = img.size
        # Crop: left, top, right, bottom
        left = width * 0.02
        top = 0 # Keep header for context
        right = width * 0.98
        bottom = height * 0.98 # Much more visibility at the bottom
        
        img_cropped = img.crop((left, top, right, bottom))
        
        # Step 2: Grayscale
        img_gray = ImageOps.grayscale(img_cropped)
        
        # Step 3: Sharpening
        img_sharpened = img_gray.filter(ImageFilter.SHARPEN)

        # Step 4: Increase Contrast
        enhancer = ImageEnhance.Contrast(img_sharpened)
        img_high_contrast = enhancer.enhance(2.0)
        
        # Save back to the same path
        img_high_contrast.save(image_path, "PNG")
        
    return image_path

if __name__ == "__main__":
    # Test snippet
    test_pdf = "/Users/javiershmin/PROJECTS/data-straction/test-files/santander.pdf"
    test_output = "temp_santander"
    if os.path.exists(test_pdf):
        print(f"Testing PDF conversion for {test_pdf}...")
        results = pdf_to_images(test_pdf, test_output)
        print(f"Created {len(results)} images in {test_output}")
