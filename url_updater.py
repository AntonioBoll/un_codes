from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from dotenv import load_dotenv
import os

load_dotenv()

SERVICE_ENDPOINT = os.environ["SERVICE_ENDPOINT"]
INDEX_NAME = os.environ["INDEX_NAME"]
ADMIN_KEY = os.environ["ADMIN_KEY"]

KEY_FIELD = os.environ["KEY_FIELD"]
URL_FIELD = os.environ["URL_FIELD"]

OLD_PREFIX = os.environ["OLD_PREFIX"]
NEW_PREFIX = os.environ["NEW_PREFIX"]

PAGE_SIZE = 1000

client = SearchClient(
    endpoint=SERVICE_ENDPOINT,
    index_name=INDEX_NAME,
    credential=AzureKeyCredential(ADMIN_KEY)
)

processed = 0
updated = 0
skip = 0

while True:
    results = client.search(
        search_text="*",
        select=[KEY_FIELD, URL_FIELD],
        top=PAGE_SIZE,
        skip=skip
    )

    batch = []
    count_this_page = 0

    for doc in results:
        count_this_page += 1
        processed += 1

        current_url = doc.get(URL_FIELD)
        if current_url and current_url.startswith(OLD_PREFIX):
            new_url = current_url.replace(OLD_PREFIX, NEW_PREFIX, 1)
            batch.append({
                "@search.action": "merge",
                KEY_FIELD: doc[KEY_FIELD],
                URL_FIELD: new_url
            })

    if batch:
        client.upload_documents(documents=batch)
        updated += len(batch)
        print(f"Updated {len(batch)} documents at skip={skip}")

    if count_this_page < PAGE_SIZE:
        break

    skip += PAGE_SIZE

print(f"Finished. Processed={processed}, Updated={updated}")