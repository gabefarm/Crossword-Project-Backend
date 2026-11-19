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
    # One guessed nested word from the client.
    sub_word_id: int
    guess: str


class PuzzleCheckRequest(BaseModel):
    # Root guess plus optional guesses for each sub-word.
    guess: str | None = None
    sub_guesses: list[SubGuess] = Field(default_factory=list)


def _normalize_guess(text: str | None) -> str:
    return (text or "").strip().upper()


def _fetch_word_row(*, text: str | None = None, puzzle_id: int | None = None):
    query = sb.table("word").select("*")
    if text is not None:
        query = query.eq("text", text.upper())
    if puzzle_id is not None:
        query = query.eq("id", puzzle_id)
    rows = query.execute().data
    if not rows:
        return None
    return rows[0]


def _build_word_payload(w: dict):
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


def _build_full_puzzle_tree(puzzle_id: int):
    words = (
        sb.table("word").select("id,text,length,commonness,hint_count").execute().data
    )
    if not words:
        return None

    by_id = {w["id"]: w for w in words}
    if puzzle_id not in by_id:
        return None

    clue_rows = sb.table("clue").select("word_id,clue_text,tier").execute().data
    sub_rows = (
        sb.table("sub_word")
        .select("parent_word_id,sub_word_id,start_offset,end_offset")
        .order("start_offset")
        .execute()
        .data
    )

    clues_by_word: dict[int, list[dict]] = {}
    for c in clue_rows:
        clues_by_word.setdefault(c["word_id"], []).append(
            {"clue_text": c["clue_text"], "tier": c["tier"]}
        )

    subs_by_parent: dict[int, list[dict]] = {}
    for s in sub_rows:
        subs_by_parent.setdefault(s["parent_word_id"], []).append(s)

    def build_node(word_id: int, path: set[int]):
        w = by_id[word_id]
        sub_defs = subs_by_parent.get(word_id, [])
        sub_words = []
        for idx, s in enumerate(sub_defs, start=1):
            child_id = s["sub_word_id"]
            start, end = s["start_offset"], s["end_offset"]
            text = w["text"][start:end]

            if child_id in by_id and child_id not in path:
                child = build_node(child_id, path | {word_id})
            else:
                child = None

            sub_words.append(
                {
                    "number": idx,
                    "sub_word_id": child_id,
                    "text": text,
                    "start_offset": start,
                    "end_offset": end,
                    "answer_length": end - start,
                    "child": child,
                }
            )

        return {
            "id": w["id"],
            "text": w["text"],
            "answer_length": w["length"],
            "metadata": {
                "commonness": w.get("commonness"),
                "hint_count": w.get("hint_count", 0),
            },
            "clues": clues_by_word.get(word_id, []),
            "sub_words": sub_words,
        }

    return build_node(puzzle_id, set())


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
    return _build_word_payload(w)


@app.get(
    "/puzzles",
    summary="List puzzles",
    description="Returns a paged list of playable puzzles.",
    tags=["Puzzles"],
)
def list_puzzles(
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0)
):
    # Return a paged list of playable puzzles (words that have hints).
    rows = (
        sb.table("word")
        .select("id,text,length,hint_count,commonness")
        .order("id")
        .execute()
        .data
    )
    playable = [r for r in rows if (r.get("hint_count") or 0) > 0]
    total = len(playable)
    page = playable[offset : offset + limit]
    items = [
        {
            "id": r["id"],
            "title": r["text"],
            "answer_length": r["length"],
            "hint_count": r.get("hint_count", 0),
            "commonness": r.get("commonness"),
        }
        for r in page
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@app.get(
    "/puzzles/{puzzle_id}",
    summary="Get puzzle by id",
    description="Returns full puzzle payload used by frontend rendering.",
    tags=["Puzzles"],
)
def get_puzzle(puzzle_id: int):
    # Return one puzzle payload by id for rendering in the frontend.
    w = _fetch_word_row(puzzle_id=puzzle_id)
    if not w:
        raise HTTPException(404, "puzzle not found")

    payload = _build_word_payload(w)
    return {
        "puzzle_id": payload["id"],
        "title": payload["text"],
        "answer_length": payload["length"],
        "metadata": {
            "commonness": payload.get("commonness"),
            "hint_count": payload.get("hint_count", 0),
        },
        "clues": payload["clues"],
        "sub_words": payload["sub_words"],
    }


@app.get(
    "/puzzles/{puzzle_id}/full",
    summary="Get full nested puzzle tree",
    description="Returns full recursive puzzle structure in one response.",
    tags=["Puzzles"],
)
def get_full_puzzle(puzzle_id: int):
    # Return entire nested puzzle tree so frontend can render in one request.
    tree = _build_full_puzzle_tree(puzzle_id)
    if not tree:
        raise HTTPException(404, "puzzle not found")
    return {"puzzle_id": puzzle_id, "root": tree}


@app.post(
    "/puzzles/{puzzle_id}/check",
    summary="Check puzzle guesses",
    description="Checks root and sub-word guesses and returns correctness.",
    tags=["Puzzles"],
)
def check_puzzle(puzzle_id: int, body: PuzzleCheckRequest):
    # Check submitted guesses and report correctness for solve flow.
    w = _fetch_word_row(puzzle_id=puzzle_id)
    if not w:
        raise HTTPException(404, "puzzle not found")

    payload = _build_word_payload(w)
    expected_root = payload["text"]
    root_guess = _normalize_guess(body.guess)
    root_correct = None if body.guess is None else (root_guess == expected_root)

    guess_map = {g.sub_word_id: _normalize_guess(g.guess) for g in body.sub_guesses}
    checks = []
    all_sub_correct = True
    for s in payload["sub_words"]:
        expected = s["text"]
        provided = guess_map.get(s["sub_word_id"])
        correct = provided == expected if provided is not None else False
        all_sub_correct = all_sub_correct and correct
        checks.append(
            {
                "number": s["number"],
                "sub_word_id": s["sub_word_id"],
                "start_offset": s["start_offset"],
                "end_offset": s["end_offset"],
                "expected_length": s["answer_length"],
                "correct": correct,
            }
        )

    solved = (root_correct is True) and all_sub_correct

    return {
        "puzzle_id": puzzle_id,
        "root": {
            "expected_length": len(expected_root),
            "correct": root_correct,
        },
        "sub_words": checks,
        "solved": solved,
    }
