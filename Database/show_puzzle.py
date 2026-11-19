"""Print a saved puzzle in the terminal, with nested (sub) words highlighted.

Run from the Database folder with the venv active:
    python show_puzzle.py            # newest puzzle
    python show_puzzle.py 12         # puzzle with id 12
    python show_puzzle.py --list     # list recent puzzles
    python show_puzzle.py 12 --only-nested   # show just the nested words
    python show_puzzle.py 12 --mono          # no colours: nested squares shown as [X]
    python show_puzzle.py --test-color       # check your terminal supports colours
"""
import argparse
import os
import sys

from db import sb

os.system("")   # turns on ANSI colours in older Windows consoles (harmless elsewhere)

SHADES = [43, 46, 45, 42, 47]          # background: yellow, cyan, magenta, green, white
DIRS = {0: ("ACROSS", 0, 1), 1: ("DOWN", 1, 0)}


def paint(text, shade, color=True):
    return f"\033[1;30;{shade}m{text}\033[0m" if color and shade else text


def clip(text, n=72):
    return text if not text or len(text) <= n else text[: n - 3] + "..."


def load(pid=None):
    q = sb.table("puzzle").select("*")
    rows = (q.order("id", desc=True).limit(1) if pid is None else q.eq("id", pid)).execute().data
    if not rows:
        sys.exit("No puzzle found. Run make_puzzles.py first.")
    puzzle = rows[0]
    ans = (sb.table("puzzle_answer").select("word_id,row,col,direction")
             .eq("puzzle_id", puzzle["id"]).execute().data)
    wids = [a["word_id"] for a in ans]
    subs = (sb.table("sub_word").select("parent_word_id,sub_word_id,start_offset,end_offset")
              .in_("parent_word_id", wids).execute().data)
    ids = list(set(wids) | {s["sub_word_id"] for s in subs})
    words = {w["id"]: w["text"] for w in sb.table("word").select("id,text").in_("id", ids).execute().data}
    clues = {}
    for c in sb.table("clue").select("word_id,clue_text").in_("word_id", ids).execute().data:
        clues.setdefault(c["word_id"], c["clue_text"])

    answers = []
    for a in ans:
        mine = sorted((s for s in subs if s["parent_word_id"] == a["word_id"]),
                      key=lambda s: s["start_offset"])
        answers.append({
            "text": words[a["word_id"]], "row": a["row"], "col": a["col"], "dir": a["direction"],
            "clue": clues.get(a["word_id"]),
            "subs": [{"text": words[s["sub_word_id"]], "start": s["start_offset"],
                      "end": s["end_offset"], "clue": clues.get(s["sub_word_id"])} for s in mine],
        })
    return puzzle, answers


def render(puzzle, answers, color=True, only_nested=False, mono=False):
    h, w = puzzle["height"], puzzle["width"]
    letters = [[None] * w for _ in range(h)]
    shade = [[None] * w for _ in range(h)]

    # Number the answers the usual way: reading order of their starting squares
    starts = sorted({(a["row"], a["col"]) for a in answers})
    number = {cell: i + 1 for i, cell in enumerate(starts)}
    answers = sorted(answers, key=lambda a: (number[(a["row"], a["col"])], a["dir"]))

    n_shade = 0
    for a in answers:
        _, dr, dc = DIRS[a["dir"]]
        for k, ch in enumerate(a["text"]):
            letters[a["row"] + dr * k][a["col"] + dc * k] = ch
        for s in a["subs"]:
            s["shade"] = SHADES[n_shade % len(SHADES)]
            n_shade += 1
            for k in range(s["start"], s["end"]):
                r, c = a["row"] + dr * k, a["col"] + dc * k
                if shade[r][c] is None:
                    shade[r][c] = s["shade"]

    out = [f"{puzzle['title']}   [{puzzle['difficulty']}, {h}x{w}]", ""]
    for r in range(h):
        cells = []
        for c in range(w):
            ch, sh = letters[r][c], shade[r][c]
            if mono:                                  # no colour needed: [A] marks a nested square
                if ch is None or (only_nested and sh is None):
                    cells.append(" . ")
                else:
                    cells.append(f"[{ch}]" if sh else f" {ch} ")
            elif ch is None or (only_nested and sh is None):
                cells.append(" . " if not color else "\033[90m . \033[0m")
            elif sh:
                cells.append(paint(f" {ch} ", sh, color))
            else:                                     # ordinary letter: grey so nested ones stand out
                cells.append(f" {ch} " if not color else f"\033[90m {ch} \033[0m")
        out.append("".join(cells))
    out.append("")
    out.append("[X] = nested square." if mono else "Coloured squares are nested words (each colour is one hint word); grey letters are not nested.")

    for heading, d in (("ACROSS", 0), ("DOWN", 1)):
        out += ["", heading]
        for a in answers:
            if a["dir"] != d:
                continue
            n = number[(a["row"], a["col"])]
            out.append(f"  {n:>2}. {a['text']} ({len(a['text'])})   starts row {a['row'] + 1}, col {a['col'] + 1}")
            if a["clue"]:
                out.append(f"      clue:   {clip(a['clue'])}")
            for s in a["subs"]:
                tag = paint(f" {s['text']} ", s["shade"], color)
                out.append(f"      nested: {tag} letters {s['start'] + 1}-{s['end']}"
                           + (f"  {clip(s['clue'], 55)}" if s["clue"] else ""))
    return "\n".join(out)


def list_recent():
    rows = (sb.table("puzzle").select("id,title,difficulty,height,width")
              .order("id", desc=True).limit(30).execute().data)
    for p in rows:
        print(f"{p['id']:>5}  {p['difficulty']:<7} {p['height']}x{p['width']:<3} {p['title']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("puzzle_id", nargs="?", type=int, help="default: newest puzzle")
    ap.add_argument("--list", action="store_true", help="list recent puzzles")
    ap.add_argument("--no-color", action="store_true")
    ap.add_argument("--mono", action="store_true", help="no colours: mark nested squares as [X]")
    ap.add_argument("--only-nested", action="store_true", help="hide letters that are not part of a nested word")
    ap.add_argument("--test-color", action="store_true", help="check your terminal shows colours")
    args = ap.parse_args()
    if args.test_color:
        print("If you can read these as coloured blocks, colours work:")
        print("".join(paint(f" {t} ", sh) for t, sh in zip("ABCDE", SHADES)))
    elif args.list:
        list_recent()
    else:
        p, a = load(args.puzzle_id)
        print(render(p, a, color=not (args.no_color or args.mono), only_nested=args.only_nested, mono=args.mono))