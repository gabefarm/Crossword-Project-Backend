import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])


def fetch_word_ids() -> dict[str, int]:
    """Page through the word table (REST caps at 1000 rows) and return {TEXT: id}."""
    ids, start = {}, 0
    while True:
        page = (
            sb.table("word")
            .select("id,text")
            .order("id")
            .range(start, start + 999)
            .execute()
            .data
        )
        if not page:
            return ids
        ids.update({r["text"]: r["id"] for r in page})
        start += 1000

def fetch_clued_word_ids() -> set[int]:
    """word ids that have at least one clue."""
    out, start = set(), 0
    while True:
        page = (sb.table("clue").select("id,word_id").order("id")
                  .range(start, start + 999).execute().data)
        if not page:
            return out
        out.update(r["word_id"] for r in page)
        start += 1000