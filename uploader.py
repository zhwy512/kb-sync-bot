import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

load_dotenv()

ARTICLES_DIR = Path("data/articles")
STATE_FILE = Path("data/state.json")
STORE_DISPLAY_NAME = "kb-sync-store"
EMBEDDING_MODEL = "models/gemini-embedding-2"

# Chunking configuration per Gemini File Search docs
CHUNKING_CONFIG = {
    "white_space_config": {
        "max_tokens_per_chunk": 500,
        "max_overlap_tokens": 50,
    }
}


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_or_create_store(client: genai.Client, state: dict) -> str:
    # 1. Reuse the store name saved in state if it still exists
    saved_store = state.get("_meta", {}).get("file_search_store_name")
    if saved_store:
        try:
            store = client.file_search_stores.get(name=saved_store)
            print(f"[STORE] Reusing existing store: {store.name}")
            return store.name
        except Exception:
            print(f"[STORE] Saved store {saved_store} not found, checking list...")

    # 2. Check existing stores by display name
    for store in client.file_search_stores.list():
        if store.display_name == STORE_DISPLAY_NAME:
            print(f"[STORE] Found existing store by display_name: {store.name}")
            return store.name

    # 3. Create a new store if none exists
    store = client.file_search_stores.create(
        config={
            "display_name": STORE_DISPLAY_NAME,
            "embedding_model": EMBEDDING_MODEL,
        }
    )
    print(f"[STORE] Created new store: {store.name}")
    return store.name


def list_remote_docs(client: genai.Client, store_name: str) -> dict[str, str]:
    """Map display_name -> remote document resource name for safe deletion."""
    docs_map: dict[str, str] = {}
    for doc in client.file_search_stores.documents.list(parent=store_name):
        if doc.display_name and doc.name:
            docs_map[doc.display_name] = doc.name
    return docs_map


def delete_remote_doc(client: genai.Client, doc_name: str, label: str) -> None:
    """Delete an outdated document from the File Search store."""
    try:
        client.file_search_stores.documents.delete(
            name=doc_name,
            config={"force": True},
        )
        print(f"[DELETE] Removed outdated doc for {label}: {doc_name}")
    except Exception as e:
        print(f"[WARN] Could not delete old doc {doc_name}: {e}")


def upload_articles() -> dict[str, int]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in .env or environment variables!")

    client = genai.Client(api_key=api_key)
    state = load_state()

    store_name = get_or_create_store(client, state)
    state.setdefault("_meta", {})["file_search_store_name"] = store_name
    save_state(state)

    remote_docs = list_remote_docs(client, store_name)

    added = 0
    updated = 0
    skipped = 0
    failed = 0

    for article_id, info in state.items():
        if article_id.startswith("_"):
            continue

        slug = info.get("slug", "")
        filename = slug if slug.endswith(".md") else f"{slug}.md"
        file_path = ARTICLES_DIR / filename
        if not file_path.exists():
            print(f"[WARN] Missing local file: {file_path}")
            failed += 1
            continue

        current_hash = info.get("hash")
        last_uploaded_hash = info.get("uploaded_hash")
        is_existing_remote = filename in remote_docs

        # Skip unchanged files that are already uploaded
        if last_uploaded_hash == current_hash and (is_existing_remote or info.get("remote_doc_name")):
            skipped += 1
            continue

        is_update = bool(last_uploaded_hash) or is_existing_remote

        try:
            # Remove outdated version before uploading the updated file
            if is_update and is_existing_remote:
                delete_remote_doc(client, remote_docs[filename], filename)

            action_label = "UPDATE" if is_update else "ADD"
            print(f"[{action_label}] Uploading {filename}...")
            operation = client.file_search_stores.upload_to_file_search_store(
                file=str(file_path),
                file_search_store_name=store_name,
                config={
                    "display_name": filename,
                    "chunking_config": CHUNKING_CONFIG,
                },
            )

            while not operation.done:
                time.sleep(2)
                operation = client.operations.get(operation)

            info["uploaded_hash"] = current_hash
            info["remote_doc_name"] = getattr(operation, "name", "uploaded")
            save_state(state)

            if is_update:
                updated += 1
            else:
                added += 1
            print(f"[OK] Embedded ({action_label}): {filename}")

        except Exception as e:
            print(f"[ERROR] Failed to upload {filename}: {e}")
            failed += 1

    # Refresh state timestamp/summary for logs
    summary = {
        "added": added,
        "updated": updated,
        "skipped": skipped,
        "failed": failed,
    }
    print("\n" + "=" * 50)
    print(f"SYNC SUMMARY | Store: {store_name}")
    print(f"  Added   : {added}")
    print(f"  Updated : {updated}")
    print(f"  Skipped : {skipped}")
    print(f"  Failed  : {failed}")
    print("=" * 50)
    return summary


if __name__ == "__main__":
    upload_articles()