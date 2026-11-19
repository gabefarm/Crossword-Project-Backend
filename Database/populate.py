import json, re, sys, time
from pathlib import Path
import httpx
from db import sb, fetch_word_ids, fetch_clued_word_ids

MIN_LEN, MAX_LEN = 3, 15
MIN_FREQ = 1.0          #Raises frequency for more common words
MIN_SUB = 3             # shortest subword allowed
ALPHA = "abcdefghijklmnopqrstuvwxyz"
INFLECTIONS = {"S", "ES", "ED", "ING", "ER", "LY"}   #Skip singular/plural and other  inflections
# Suffix/prefix fragments and abbreviations that Datamuse lists as words but make poor hints
BAD_SUBWORDS = {"ING", "EST", "ERS", "ESS", "ION", "IES", "TED", "ISH", "ISM",
                "IST", "ITY", "OUS", "ERY"}
CACHE = Path(".cache"); CACHE.mkdir(exist_ok=True)
WORDS = Path("words.json")


def batches(rows, n=1000):
    for i in range(0, len(rows), n):
        yield i, rows[i:i + n]


#Grab the words from Datamuse and store in word json file
def fetch(client, prefix):
    f = CACHE / f"{prefix}.json"
    if f.exists():
        return json.loads(f.read_text())
    for attempt in range(5):
        try:
            r = client.get("https://api.datamuse.com/words", timeout=30,
                           params={"sp": prefix + "*", "md": "fd", "max": 1000})
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            data = r.json()
            f.write_text(json.dumps(data))
            time.sleep(0.1)
            return data
        except httpx.HTTPError:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Datamuse failed for prefix {prefix}")


def harvest():
    found = {}
    stack = [a + b for a in ALPHA for b in ALPHA]
    with httpx.Client() as client:
        while stack:
            p = stack.pop()
            data = fetch(client, p)
            for it in data:
                w = it["word"]
                if not re.fullmatch(r"[a-z]+", w) or not (MIN_LEN <= len(w) <= MAX_LEN):
                    continue
                freq = next((float(t[2:]) for t in it.get("tags", []) if t.startswith("f:")), None)
                if freq is None or freq < MIN_FREQ:
                    continue
                found[w] = {"freq": freq, "defs": it.get("defs", [])}
            if len(data) >= 1000 and len(p) < 5:      #Truncated so it goes one deeper
                stack.extend(p + c for c in ALPHA)
            print(f"{p}: {len(data)} results, {len(found)} words kept", end="\r")
    WORDS.write_text(json.dumps(found))
    print(f"\nSaved {len(found)} words to {WORDS}")


#loads from the json file into the word table in supabase
def load_words():
    found = json.loads(WORDS.read_text())
    rows = [{"text": w.upper(), "length": len(w), "frequency": d["freq"]}
            for w, d in found.items()]
    for i, b in batches(rows):
        sb.table("word").upsert(b, on_conflict="text").execute()
        print(f"word: {min(i + 1000, len(rows))}/{len(rows)}", end="\r")
    print()


# load clues from the json file into the clue table in supabase
def load_clues():
    ids = fetch_word_ids()
    found = json.loads(WORDS.read_text())
    unique = {}
    for w, d in found.items():
        wid = ids.get(w.upper())
        if not wid:
            continue
        for raw in d["defs"]:
            text = raw.split("\t", 1)[-1].strip()                  
            if not text or len(text) > 120 or w in text.lower():   # Dont show answer in clues
                continue
            unique[(wid, text)] = {"word_id": wid, "clue_text": text[0].upper() + text[1:],
                                   "tier": 1, "source": "datamuse"}
            break                                                  #One clue per word
    rows = list(unique.values())
    for i, b in batches(rows):
        sb.table("clue").upsert(b, on_conflict="word_id,clue_text").execute()
        print(f"clue: {min(i + 1000, len(rows))}/{len(rows)}", end="\r")
    print(f"\n{len(rows)} clues loaded.")


# loads subwords into the sub_word table in supabase
def max_subwords(n: int) -> int:
    """3 letters: none. 4-5: one. 6-8: up to two. 9+: up to three."""
    return 0 if n <= 3 else 1 if n <= 5 else 2 if n <= 8 else 3


def pick_subwords(w, candidates, freq):
    """Up to the allowed number of non-overlapping subwords, longest first."""
    n, cap = len(w), max_subwords(len(w))
    cands = []
    for i in range(n):
        for j in range(i + MIN_SUB, n + 1):
            s, length = w[i:j], j - i
            if s == w or s not in candidates:
                continue
            if s in BAD_SUBWORDS:                                # junk fragment
                continue
            if n <= 5 and length != 3:                           # short words: one 3-letter subword
                continue
            if w.startswith(s) and w[len(s):] in INFLECTIONS:    #Get rid of trivial inflection
                continue
            cands.append((length, freq.get(s, 0.0), i, j, s))
    cands.sort(reverse=True)                                     #longest first then most common
    picked, used, seen = [], set(), set()
    for length, f, i, j, s in cands:
        if len(picked) == cap:
            break
        if s in seen or used & set(range(i, j)):
            continue
        picked.append((i, j, s))
        used.update(range(i, j))
        seen.add(s)
    return picked


def load_subwords():
    ids = fetch_word_ids()
    clued = fetch_clued_word_ids()
    freq = {w.upper(): d["freq"] for w, d in json.loads(WORDS.read_text()).items()}
    candidates = {t for t, wid in ids.items() if wid in clued}   # only words with a clue can be hints
    rows = []
    for w, wid in ids.items():
        for i, j, s in pick_subwords(w, candidates, freq):
            rows.append({"parent_word_id": wid, "sub_word_id": ids[s],
                         "start_offset": i, "end_offset": j})    
    print(f"{len(rows)} sub-word rows for {len(ids)} words")
    for i, b in batches(rows):
        sb.table("sub_word").upsert(
            b, on_conflict="parent_word_id,sub_word_id,start_offset",
            ignore_duplicates=True).execute()
        print(f"sub_word: {min(i + 1000, len(rows))}/{len(rows)}", end="\r")
    print("\nNow run the difficulty SQL (commonness and hint_count) in Supabase.")


STEPS = {"harvest": harvest, "words": load_words, "clues": load_clues, "subwords": load_subwords}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STEPS:
        sys.exit("usage: python populate.py [harvest|words|clues|subwords]")
    STEPS[sys.argv[1]]()