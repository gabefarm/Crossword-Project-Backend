"""Generate nested crossword puzzles and save them to Supabase.

Examples (run from this folder with the venv active):
    python make_puzzles.py --dry-run                 # generate and print, save nothing
    python make_puzzles.py                           # 5 puzzles per difficulty, saved
    python make_puzzles.py --difficulty Easy --count 3
    python make_puzzles.py --difficulty Easy --seed-words CARPET,MARKET --count 1
"""
import argparse
import random
import sys

from db import sb
from generator import generate, validate

# Sizes to cycle through for each difficulty: (height, width)
PLAN = {
    "Easy":   [(5, 5), (6, 6), (7, 7), (8, 8), (8, 8)],
    "Medium": [(9, 9), (10, 10), (11, 11), (10, 10), (11, 11)],
    "Hard":   [(12, 12), (13, 13), (14, 14), (15, 15), (15, 15)],
}
MAX_LEN = {"Easy": 8, "Medium": 11, "Hard": 15}          # longest answer allowed
MAX_COMMONNESS = {"Easy": 1, "Medium": 2, "Hard": 3}     # 1 = common ... 3 = rare
MIN_ANSWER_LEN = 4        # 3-letter words have no subwords, so they never carry hints


def load_pool(difficulty: str) -> dict[str, int]:
    """{TEXT: id} of words that have a hint and suit this difficulty."""
    ids, start = {}, 0
    while True:
        page = (sb.table("word").select("id,text")
                  .gt("hint_count", 0)
                  .lte("commonness", MAX_COMMONNESS[difficulty])
                  .gte("length", MIN_ANSWER_LEN)
                  .lte("length", MAX_LEN[difficulty])
                  .order("id").range(start, start + 999).execute().data)
        if not page:
            return ids
        ids.update({r["text"]: r["id"] for r in page})
        start += 1000


def save_puzzle(difficulty: str, g, ids: dict[str, int], title: str) -> int:
    puzzle = sb.table("puzzle").insert({
        "title": title,
        "difficulty": difficulty,
        "height": g.h,
        "width": g.w,
        "grid_size": max(g.h, g.w),
        "solve_progress": 0,
        "solve_total": len(g.filled),        # number of letter squares
        "hints_used": 0,
    }).execute().data[0]
    rows = [{"puzzle_id": puzzle["id"], "word_id": ids[word], "row": r, "col": c, "direction": d}
            for word, r, c, d in g.placed]
    try:
        sb.table("puzzle_answer").insert(rows).execute()
    except Exception:
        sb.table("puzzle").delete().eq("id", puzzle["id"]).execute()   # don't leave an empty puzzle
        raise
    return puzzle["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--difficulty", choices=list(PLAN), help="default: all three")
    ap.add_argument("--count", type=int, default=5, help="puzzles per difficulty")
    ap.add_argument("--seed-words", default="", help="comma-separated words that must appear")
    ap.add_argument("--dry-run", action="store_true", help="print grids, save nothing")
    ap.add_argument("--rng-seed", type=int, help="make results repeatable")
    args = ap.parse_args()

    rng = random.Random(args.rng_seed)
    seeds = [s.strip().upper() for s in args.seed_words.split(",") if s.strip()]
    saved = 0

    for difficulty in ([args.difficulty] if args.difficulty else list(PLAN)):
        ids = load_pool(difficulty)
        print(f"\n== {difficulty}: {len(ids)} usable words")
        if not ids:
            sys.exit("Pool is empty. Run the difficulty SQL (commonness and hint_count) in Supabase first.")
        missing = [s for s in seeds if s not in ids]
        if missing:
            sys.exit(f"Seed words not in the {difficulty} pool (need a hint and the right commonness): {missing}")

        sizes = PLAN[difficulty]
        for i in range(args.count):
            h, w = sizes[i % len(sizes)]
            pool = [t for t in ids if len(t) <= max(h, w)]
            g = generate(pool, h, w, seeds=seeds, rng=rng)
            if g is None or not validate(g):
                print(f"  {h}x{w}: could not build a grid, skipped")
                continue
            title = f"{difficulty} Nested {h}x{w} #{i + 1}"
            if args.dry_run:
                print(f"\n{title}  ({len(g.placed)} words)\n{g.render()}")
            else:
                pid = save_puzzle(difficulty, g, ids, title)
                saved += 1
                print(f"  saved puzzle {pid}: {title} ({len(g.placed)} words)")

    if not args.dry_run:
        print(f"\nDone. {saved} puzzles saved.")


if __name__ == "__main__":
    main()