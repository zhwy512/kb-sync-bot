import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai

load_dotenv()

STATE_FILE = Path("data/state.json")
MODEL_NAME = "gemini-helium"

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
Tone: helpful, factual, concise.
Only answer using the uploaded docs.
Max 5 bullet points; else link to the doc.
Cite up to 3 "Article URL:" lines per reply.
"""


def get_store_name() -> str:
    if not STATE_FILE.exists():
        raise FileNotFoundError(f"State file not found: {STATE_FILE}")
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    store_name = state.get("_meta", {}).get("file_search_store_name")
    if not store_name:
        raise ValueError("file_search_store_name missing in state.json")
    return store_name


def ask(question: str) -> None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in .env or environment variables!")

    client = genai.Client(api_key=api_key)
    store_name = get_store_name()

    print(f"[QUERY] Store: {store_name}")
    print(f"[QUERY] Question: {question}\n")

    interaction = client.interactions.create(
        model=MODEL_NAME,
        system_instruction=SYSTEM_PROMPT,
        input=question,
        tools=[
            {
                "type": "file_search",
                "file_search_store_names": [store_name],
            }
        ],
    )

    print("=== ASSISTANT RESPONSE ===")
    print(interaction.output_text or interaction)
    print("==========================")


if __name__ == "__main__":
    default_question = "How do I add a YouTube video?"
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else default_question
    ask(query)