import os
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from Database.db import sb


# Lets you view the database
# Endpoint For Checks http://127.0.0.1:8000/docs
app = FastAPI(
    title="Nested Crossword",
    description="Backend API for nested crossword puzzle retrieval and answer checking.",
)


class SubGuess(BaseModel):
    # One guessed placed answer from the client.
    answer_id: int
    guess: str


class PuzzleCheckRequest(BaseModel):
    # List of guesses keyed by puzzle_answer id.
    answers: list[SubGuess] = Field(default_factory=list)


DIFFICULTY_MAP = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
DIR_MAP = {0: "across", 1: "down"}


def _normalize_guess(text: str | None) -> str:
    return (text or "").strip().upper()


def _parse_difficulty(value: str) -> str:
    raw = value.strip().lower()
    if raw not in DIFFICULTY_MAP:
        raise HTTPException(400, "difficulty must be easy, medium, or hard")
    return DIFFICULTY_MAP[raw]


def _fetch_word_row(*, text: str | None = None, word_id: int | None = None):
    query = sb.table("word").select("*")
    if text is not None:
        query = query.eq("text", text.upper())
    if word_id is not None:
        query = query.eq("id", word_id)
    rows = query.execute().data
    if not rows:
        return None
    return rows[0]


def _fetch_first_clue(word_id: int):
    rows = (
        sb.table("clue")
        .select("clue_text,tier")
        .eq("word_id", word_id)
        .order("id")
        .execute()
        .data
    )
    if not rows:
        return None
    return rows[0]


def _list_puzzle_rows(*, difficulty: str | None = None):
    rows = (
        sb.table("puzzle")
        .select(
            "id,title,difficulty,height,width,grid_size,solve_progress,solve_total,hints_used,created_at"
        )
        .order("id")
        .execute()
        .data
    )
    if difficulty:
        rows = [r for r in rows if r.get("difficulty") == difficulty]
    return rows


def _fetch_puzzle_row(puzzle_id: int):
    rows = sb.table("puzzle").select("*").eq("id", puzzle_id).execute().data
    if not rows:
        return None
    return rows[0]


def _build_puzzle_payload(puzzle_id: int):
    puzzle = _fetch_puzzle_row(puzzle_id)
    if not puzzle:
        return None

    answers = (
        sb.table("puzzle_answer")
        .select("id,puzzle_id,word_id,row,col,direction")
        .eq("puzzle_id", puzzle_id)
        .execute()
        .data
    )

    numbering: dict[tuple[int, int], int] = {}
    next_number = 1
    sorted_answers = sorted(
        answers, key=lambda a: (a["row"], a["col"], a["direction"], a["id"])
    )
    for a in sorted_answers:
        key = (a["row"], a["col"])
        if key not in numbering:
            numbering[key] = next_number
            next_number += 1

    word_cache: dict[int, dict | None] = {}

    def get_word(word_id: int):
        if word_id not in word_cache:
            word_cache[word_id] = _fetch_word_row(word_id=word_id)
        return word_cache[word_id]

    entries = []
    for a in sorted_answers:
        w = get_word(a["word_id"])
        if not w:
            continue

        clue = _fetch_first_clue(w["id"])
        sub_defs = (
            sb.table("sub_word")
            .select("sub_word_id,start_offset,end_offset")
            .eq("parent_word_id", w["id"])
            .order("start_offset")
            .execute()
            .data
        )

        hints = []
        for idx, s in enumerate(sub_defs, start=1):
            hint_word = get_word(s["sub_word_id"])
            hint_clue = _fetch_first_clue(s["sub_word_id"])

            if a["direction"] == 0:
                hint_row = a["row"]
                hint_col = a["col"] + s["start_offset"]
            else:
                hint_row = a["row"] + s["start_offset"]
                hint_col = a["col"]

            hints.append(
                {
                    "number": idx,
                    "sub_word_id": s["sub_word_id"],
                    "start_offset": s["start_offset"],
                    "end_offset": s["end_offset"],
                    "answer_length": s["end_offset"] - s["start_offset"],
                    "row": hint_row,
                    "col": hint_col,
                    "direction": DIR_MAP.get(a["direction"], "across"),
                    "clue": hint_clue,
                    "word": {
                        "id": hint_word["id"],
                        "length": hint_word["length"],
                    }
                    if hint_word
                    else None,
                }
            )

        entries.append(
            {
                "answer_id": a["id"],
                "word_id": w["id"],
                "number": numbering[(a["row"], a["col"])],
                "row": a["row"],
                "col": a["col"],
                "direction": DIR_MAP.get(a["direction"], "across"),
                "answer_length": w["length"],
                "clue": clue,
                "hints": hints,
            }
        )

    return {
        "puzzle_id": puzzle["id"],
        "title": puzzle.get("title"),
        "difficulty": puzzle.get("difficulty"),
        "height": puzzle.get("height"),
        "width": puzzle.get("width"),
        "grid_size": puzzle.get("grid_size"),
        "created_at": puzzle.get("created_at"),
        "progress": {
            "solve_progress": puzzle.get("solve_progress"),
            "solve_total": puzzle.get("solve_total"),
            "hints_used": puzzle.get("hints_used"),
        },
        "answer_count": len(entries),
        "answers": entries,
    }


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
    ).split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", summary="API root", tags=["System"])
def root():
    # Quick hello endpoint so clients can verify the API is up.
    return {"message": "Nested Crossword API", "docs": "/docs"}


@app.get("/health", summary="Health check", tags=["System"])
def health():
    # Lightweight health check for monitoring and uptime checks.
    return {"status": "ok"}


@app.get(
    "/words/{text}",
    summary="Get word by text",
    description="Returns a word with clues and extracted sub-words.",
    tags=["Words"],
)
def get_word(text: str):
    # Fetch a word by text with clues and nested sub-words.
    w = _fetch_word_row(text=text)
    if not w:
        raise HTTPException(404, "word not found")
    clues = (
        sb.table("clue").select("clue_text,tier").eq("word_id", w["id"]).execute().data
    )
    subs = (
        sb.table("sub_word")
        .select("sub_word_id,start_offset,end_offset")
        .eq("parent_word_id", w["id"])
        .order("start_offset")
        .execute()
        .data
    )
    for idx, s in enumerate(subs, start=1):
        s["text"] = w["text"][s["start_offset"] : s["end_offset"]]
        s["number"] = idx
        s["answer_length"] = s["end_offset"] - s["start_offset"]
    return {**w, "clues": clues, "sub_words": subs}


@app.get(
    "/puzzles",
    summary="List puzzles",
    description="Returns a paged list of playable puzzles.",
    tags=["Puzzles"],
)
def list_puzzles(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    difficulty: str | None = Query(default=None),
):
    # Return a paged list of puzzle rows.
    parsed = _parse_difficulty(difficulty) if difficulty else None
    rows = _list_puzzle_rows(difficulty=parsed)
    items = [
        {
            "id": r["id"],
            "title": r.get("title"),
            "difficulty": r.get("difficulty"),
            "height": r.get("height"),
            "width": r.get("width"),
            "grid_size": r.get("grid_size"),
        }
        for r in rows
    ]
    total = len(items)
    page = items[offset : offset + limit]
    return {
        "items": page,
        "total": total,
        "limit": limit,
        "offset": offset,
        "difficulty": parsed,
    }


@app.get(
    "/puzzles/difficulty/{difficulty}",
    summary="Get all puzzles by difficulty",
    description="Returns all playable puzzles for one difficulty bucket.",
    tags=["Puzzles"],
)
def list_puzzles_by_difficulty(difficulty: str):
    # Return all puzzles for easy/medium/hard selection screens.
    parsed = _parse_difficulty(difficulty)
    rows = _list_puzzle_rows(difficulty=parsed)
    items = [
        {
            "id": r["id"],
            "title": r.get("title"),
            "difficulty": r.get("difficulty"),
            "height": r.get("height"),
            "width": r.get("width"),
            "grid_size": r.get("grid_size"),
        }
        for r in rows
    ]
    return {
        "difficulty": parsed,
        "total": len(items),
        "items": items,
    }


@app.get(
    "/puzzles/{puzzle_id}",
    summary="Get puzzle by id",
    description="Returns full puzzle payload used by frontend rendering.",
    tags=["Puzzles"],
)
def get_puzzle(puzzle_id: int):
    # Return one full puzzle payload by puzzle id.
    payload = _build_puzzle_payload(puzzle_id)
    if not payload:
        raise HTTPException(404, "puzzle not found")
    return payload


@app.get(
    "/puzzles/{puzzle_id}/full",
    summary="Get full nested puzzle tree",
    description="Returns full recursive puzzle structure in one response.",
    tags=["Puzzles"],
)
def get_full_puzzle(puzzle_id: int):
    # Return same full puzzle payload from puzzle + puzzle_answer tables.
    payload = _build_puzzle_payload(puzzle_id)
    if not payload:
        raise HTTPException(404, "puzzle not found")
    return payload


@app.post(
    "/puzzles/{puzzle_id}/check",
    summary="Check puzzle guesses",
    description="Checks root and sub-word guesses and returns correctness.",
    tags=["Puzzles"],
)
def check_puzzle(puzzle_id: int, body: PuzzleCheckRequest):
    # Check submitted placed answers against puzzle_answer rows.
    payload = _build_puzzle_payload(puzzle_id)
    if not payload:
        raise HTTPException(404, "puzzle not found")

    answer_rows = (
        sb.table("puzzle_answer")
        .select("id,word_id")
        .eq("puzzle_id", puzzle_id)
        .execute()
        .data
    )
    expected: dict[int, str] = {}
    for a in answer_rows:
        w = _fetch_word_row(word_id=a["word_id"])
        if w:
            expected[a["id"]] = w["text"]

    guess_map = {g.answer_id: _normalize_guess(g.guess) for g in body.answers}
    checks = []
    all_correct = True
    for answer_id, answer_text in expected.items():
        provided = guess_map.get(answer_id)
        correct = provided == answer_text if provided is not None else False
        all_correct = all_correct and correct
        checks.append(
            {
                "answer_id": answer_id,
                "expected_length": len(answer_text),
                "correct": correct,
            }
        )

    solved = bool(expected) and all_correct

    return {
        "puzzle_id": puzzle_id,
        "answers": checks,
        "submitted": len(body.answers),
        "expected": len(expected),
        "solved": solved,
    }
