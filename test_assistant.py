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


def ask(
    client: genai.Client,
    store_name: str,
    question: str,
    previous_id: str | None = None,
) -> str | None:
    kwargs = {
        "model": MODEL_NAME,
        "system_instruction": SYSTEM_PROMPT,
        "input": question,
        "tools": [
            {
                "type": "file_search",
                "file_search_store_names": [store_name],
            }
        ],
    }
    if previous_id:
        kwargs["previous_interaction_id"] = previous_id

    interaction = client.interactions.create(**kwargs)
    print(f"\nOptiBot:\n{interaction.output_text or interaction}\n")
    return interaction.id


if __name__ == "__main__":
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in .env or environment variables!")

    client = genai.Client(api_key=api_key)
    store_name = get_store_name()

    if len(sys.argv) > 1:
        ask(client, store_name, " ".join(sys.argv[1:]))
    else:
        print(
            "OptiBot: Hi! I'm OptiBot, your AI assistant for OptiSigns. "
            "I can help you with setup, troubleshooting, managing your screens, "
            "playlists, and schedules. How can I help you today? "
            "(Type 'exit' to quit)\n"
        )
        last_id = None
        while True:
            query = input("You: ").strip()
            if not query or query.lower() in {"exit", "quit"}:
                break
            last_id = ask(client, store_name, query, last_id)