from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def fake_tables(db, **rows_by_table):
    """Make the fake Supabase client return the given rows for each table.

    Example:
        fake_tables(db, word=[{...}], clue=[{...}], sub_word=[])

    Any chain like sb.table("word").select(...).eq(...).order(...).execute().data
    returns the rows given for that table name ([] if none were given).
    Returns a dict of {table name: query} so tests can check what was asked for.
    """
    queries = {}

    def table(name):
        conditions = []
        order_key = None

        query = MagicMock()
        query.select.return_value = query

        def eq(field, value):
            conditions.append((field, value))
            return query

        def order(field):
            nonlocal order_key
            order_key = field
            return query

        def execute():
            rows = [dict(r) for r in rows_by_table.get(name, [])]
            for field, value in conditions:
                rows = [r for r in rows if r.get(field) == value]
            if order_key is not None:
                rows.sort(key=lambda r: r.get(order_key))

            result = MagicMock()
            result.data = rows
            return result

        query.eq.side_effect = eq
        query.order.side_effect = order
        query.range.return_value = query
        query.execute.side_effect = execute
        queries[name] = query
        return query

    db.table.side_effect = table
    return queries


# basic endpoints


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["docs"] == "/docs"


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# /words/{text}


def test_word_not_found(db):
    fake_tables(db, word=[])
    r = client.get("/words/xyzzy")
    assert r.status_code == 404


def test_word_found_with_clues_and_sub_words(db):
    fake_tables(
        db,
        word=[{"id": 1, "text": "CARPET", "length": 6}],
        clue=[{"word_id": 1, "clue_text": "A floor covering", "tier": 1}],
        sub_word=[
            {"parent_word_id": 1, "sub_word_id": 2, "start_offset": 0, "end_offset": 3},
            {"parent_word_id": 1, "sub_word_id": 3, "start_offset": 3, "end_offset": 6},
        ],
    )
    r = client.get("/words/carpet")
    assert r.status_code == 200

    body = r.json()
    assert body["text"] == "CARPET"
    assert body["clues"][0]["clue_text"] == "A floor covering"
    # end_offset is exclusive, so CARPET[0:3] = CAR and CARPET[3:6] = PET
    assert [s["text"] for s in body["sub_words"]] == ["CAR", "PET"]


def test_word_lookup_uses_uppercase(db):
    queries = fake_tables(db, word=[])
    client.get("/words/carpet")
    # Words are stored in uppercase, so lowercase input must be converted
    queries["word"].eq.assert_called_with("text", "CARPET")


# CORS


def test_cors_allows_frontend_origin():
    r = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_blocks_unknown_origin():
    r = client.options(
        "/health",
        headers={
            "Origin": "http://evil-site.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in r.headers


# /puzzles


def test_list_puzzles_reads_puzzle_table(db):
    # Puzzles list should come from puzzle rows, not word rows.
    fake_tables(
        db,
        puzzle=[
            {
                "id": 16,
                "title": "Puzzle 16",
                "difficulty": "Easy",
                "height": 8,
                "width": 8,
                "grid_size": 64,
            },
            {
                "id": 17,
                "title": "Puzzle 17",
                "difficulty": "Hard",
                "height": 15,
                "width": 15,
                "grid_size": 225,
            },
        ],
    )

    r = client.get("/puzzles")
    assert r.status_code == 200
    body = r.json()

    assert body["total"] == 2
    assert body["items"][0]["id"] == 16
    assert body["items"][0]["difficulty"] == "Easy"


def test_list_puzzles_filters_by_difficulty(db):
    fake_tables(
        db,
        puzzle=[
            {
                "id": 1,
                "title": "Easy One",
                "difficulty": "Easy",
                "height": 8,
                "width": 8,
                "grid_size": 64,
            },
            {
                "id": 2,
                "title": "Medium One",
                "difficulty": "Medium",
                "height": 11,
                "width": 11,
                "grid_size": 121,
            },
            {
                "id": 3,
                "title": "Hard One",
                "difficulty": "Hard",
                "height": 15,
                "width": 15,
                "grid_size": 225,
            },
        ],
    )

    r = client.get("/puzzles?difficulty=hard")
    assert r.status_code == 200
    body = r.json()
    assert body["difficulty"] == "Hard"
    assert body["total"] == 1
    assert body["items"][0]["id"] == 3


def test_list_puzzles_by_difficulty_endpoint(db):
    fake_tables(
        db,
        puzzle=[
            {
                "id": 1,
                "title": "Easy One",
                "difficulty": "Easy",
                "height": 8,
                "width": 8,
                "grid_size": 64,
            },
            {
                "id": 2,
                "title": "Medium One",
                "difficulty": "Medium",
                "height": 11,
                "width": 11,
                "grid_size": 121,
            },
            {
                "id": 3,
                "title": "Hard One",
                "difficulty": "Hard",
                "height": 15,
                "width": 15,
                "grid_size": 225,
            },
        ],
    )

    r = client.get("/puzzles/difficulty/medium")
    assert r.status_code == 200
    body = r.json()
    assert body["difficulty"] == "Medium"
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Medium One"


def test_get_puzzle_by_id(db):
    # Puzzle payload should be assembled from puzzle + puzzle_answer + word tables.
    fake_tables(
        db,
        puzzle=[
            {
                "id": 42,
                "title": "Nested #42",
                "difficulty": "Easy",
                "height": 8,
                "width": 8,
                "grid_size": 64,
                "solve_progress": 0,
                "solve_total": 6,
                "hints_used": 0,
                "created_at": "2026-11-19T00:00:00Z",
            }
        ],
        puzzle_answer=[
            {
                "id": 500,
                "puzzle_id": 42,
                "word_id": 1,
                "row": 0,
                "col": 0,
                "direction": 0,
            }
        ],
        word=[
            {"id": 1, "text": "CARPET", "length": 6, "hint_count": 2, "commonness": 1},
            {"id": 2, "text": "CAR", "length": 3},
        ],
        clue=[{"word_id": 1, "clue_text": "A floor covering", "tier": 1}],
        sub_word=[
            {"parent_word_id": 1, "sub_word_id": 2, "start_offset": 0, "end_offset": 3}
        ],
    )

    r = client.get("/puzzles/42")
    assert r.status_code == 200
    body = r.json()

    assert body["puzzle_id"] == 42
    assert body["title"] == "Nested #42"
    assert body["difficulty"] == "Easy"
    assert body["answers"][0]["answer_id"] == 500
    assert body["answers"][0]["number"] == 1
    assert body["answers"][0]["hints"][0]["answer_length"] == 3


def test_check_puzzle_answers(db):
    # A fully correct placed-answer submission should come back solved.
    fake_tables(
        db,
        puzzle=[
            {
                "id": 9,
                "title": "P9",
                "difficulty": "Hard",
                "height": 15,
                "width": 15,
                "grid_size": 225,
            }
        ],
        puzzle_answer=[
            {
                "id": 100,
                "puzzle_id": 9,
                "word_id": 1,
                "row": 0,
                "col": 0,
                "direction": 0,
            },
            {
                "id": 101,
                "puzzle_id": 9,
                "word_id": 3,
                "row": 1,
                "col": 0,
                "direction": 1,
            },
        ],
        word=[
            {"id": 1, "text": "CARPET", "length": 6},
            {"id": 3, "text": "PET", "length": 3},
        ],
        clue=[{"word_id": 1, "clue_text": "A floor covering", "tier": 1}],
        sub_word=[],
    )

    r = client.post(
        "/puzzles/9/check",
        json={
            "answers": [
                {"answer_id": 100, "guess": "carpet"},
                {"answer_id": 101, "guess": "pet"},
            ],
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["expected"] == 2
    assert body["submitted"] == 2
    assert all(s["correct"] for s in body["answers"])
    assert body["solved"] is True


def test_get_full_puzzle_tree(db):
    # Full endpoint should return full puzzle payload using puzzle tables.
    fake_tables(
        db,
        puzzle=[
            {
                "id": 7,
                "title": "P7",
                "difficulty": "Medium",
                "height": 11,
                "width": 11,
                "grid_size": 121,
            }
        ],
        puzzle_answer=[
            {
                "id": 900,
                "puzzle_id": 7,
                "word_id": 1,
                "row": 0,
                "col": 0,
                "direction": 0,
            }
        ],
        word=[
            {"id": 1, "text": "CARPET", "length": 6, "hint_count": 2, "commonness": 1},
            {"id": 2, "text": "CAR", "length": 3, "hint_count": 0, "commonness": 1},
        ],
        clue=[
            {"word_id": 1, "clue_text": "A floor covering", "tier": 1},
            {"word_id": 2, "clue_text": "Vehicle", "tier": 1},
        ],
        sub_word=[
            {"parent_word_id": 1, "sub_word_id": 2, "start_offset": 0, "end_offset": 3}
        ],
    )

    r = client.get("/puzzles/7/full")
    assert r.status_code == 200
    body = r.json()

    assert body["puzzle_id"] == 7
    assert body["title"] == "P7"
    assert len(body["answers"]) == 1
    assert body["answers"][0]["hints"][0]["sub_word_id"] == 2
