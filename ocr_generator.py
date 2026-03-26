import fitz  # PyMuPDF
import base64
import io
import requests
from azure.storage.blob import BlobServiceClient, ContentSettings
import os
from dotenv import load_dotenv


load_dotenv()
# ==============================
# CONFIG
# ==============================
AZURE_CONNECTION_STRING = os.environ["BLOB_CONNECTION_STRING"]
CONTAINER_NAME = os.environ["BLOB_CONTAINER_NAME"]

MISTRAL_API_KEY = os.environ["model_key"]
MISTRAL_ENDPOINT = os.environ["mistral_model_endpoint"]

MAX_PAGES_PER_CHUNK = 30


# ==============================
# OCR FUNCTION (Mistral)
# ==============================
def call_ocr_api_pdf(pdf_bytes: bytes) -> str:
    pdf_base64 = base64.b64encode(pdf_bytes).decode("utf-8")

    headers = {
        "Authorization": f"Bearer {MISTRAL_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": "mistral-document-ai-2505",
        "document": {
            "base64": pdf_base64 
        },
        "output_format": "markdown"
    }

    response = requests.post(MISTRAL_ENDPOINT, headers=headers, json=payload)

    if response.status_code != 200:
        raise RuntimeError(f"OCR failed: {response.status_code} - {response.text}")

    data = response.json()

    # Handle possible formats
    if "markdown" in data:
        return data["markdown"]
    elif "text" in data:
        return data["text"]
    elif "pages" in data:
        return "\n\n".join(p.get("markdown", "") for p in data["pages"])
    else:
        return str(data)
    

def generateMarkdownByCallingOCR(pdf_bytes: bytes, max_pages=MAX_PAGES_PER_CHUNK):
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = doc.page_count

    if total_pages == 0:
        doc.close()
        return ""

    # Small PDF → single call
    if total_pages <= max_pages:
        result = call_ocr_api_pdf(pdf_bytes)
        doc.close()
        return result

    # Large PDF → chunked OCR
    chunk_markdowns = []

    for start in range(0, total_pages, max_pages):
        end = min(start + max_pages - 1, total_pages - 1)

        new_doc = fitz.open()
        new_doc.insert_pdf(doc, from_page=start, to_page=end)

        buf = io.BytesIO()
        new_doc.save(buf)
        chunk_bytes = buf.getvalue()

        new_doc.close()
        buf.close()

        chunk_md = call_ocr_api_pdf(chunk_bytes)

        chunk_markdowns.append(chunk_md)

    doc.close()
    return "\n\f\n".join(chunk_markdowns)


blob_service_client = BlobServiceClient.from_connection_string(AZURE_CONNECTION_STRING)
container_client = blob_service_client.get_container_client(CONTAINER_NAME)


# ==============================
# MAIN PIPELINE
# ==============================
updated = 0
missing_txt = 0
failed = 0
processed = 0

for blob in container_client.list_blobs(name_starts_with="HR/", include=["metadata"]):
    if not blob.name.lower().endswith(".pdf"):
        continue

    try:
        print(f"\n📄 Processing {blob.name}")

        pdf_blob_client = container_client.get_blob_client(blob.name)
        pdf_metadata = blob.metadata or {}

        # Target OCR file
        ocr_blob_name = f"{blob.name.rsplit('.', 1)[0]}.ocr.txt"
        ocr_blob_client = container_client.get_blob_client(ocr_blob_name)

        # Skip if already exists
        if ocr_blob_client.exists():
            print(f"⏭️ Skipping (already OCRed): {blob.name}")
            skipped += 1
            continue

        # Download PDF
        pdf_bytes = pdf_blob_client.download_blob().readall()

        # Run OCR (base64)
        markdown_text = generateMarkdownByCallingOCR(pdf_bytes)

        if not markdown_text.strip():
            print(f"⚠️ Empty OCR result: {blob.name}")
            continue

        # Upload OCR result
        ocr_blob_client.upload_blob(
            markdown_text.encode("utf-8"),
            overwrite=True,
            content_settings=ContentSettings(content_type="text/plain; charset=utf-8")
        )

        print(f"📝 OCR saved → {ocr_blob_name}")

        # Copy metadata
        new_metadata = {k.lower(): v for k, v in pdf_metadata.items()}
        new_metadata["source"] = "ocr"

        ocr_blob_client.set_blob_metadata(new_metadata)

        print(f"✅ Metadata copied")

        updated += 1

    except Exception as e:
        print(f"❌ Failed on {blob.name}: {e}")
        failed += 1


# ==============================
# SUMMARY
# ==============================
print("\n====================")
print(f"Processed: {processed}")
print(f"Updated: {updated}")
print(f"Missing OCR: {missing_txt}")
print(f"Failed: {failed}")
print("====================")