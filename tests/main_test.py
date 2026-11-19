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
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.order.return_value = query
        query.range.return_value = query
        query.execute.return_value.data = rows_by_table.get(name, [])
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
        clue=[{"clue_text": "A floor covering", "tier": 1}],
        sub_word=[
            {"sub_word_id": 2, "start_offset": 0, "end_offset": 3},
            {"sub_word_id": 3, "start_offset": 3, "end_offset": 6},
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


def test_list_puzzles_returns_playable_only(db):
    # Only puzzles with at least one hint should be listed.
    fake_tables(
        db,
        word=[
            {"id": 1, "text": "CARPET", "length": 6, "hint_count": 2, "commonness": 1},
            {"id": 2, "text": "XYZ", "length": 3, "hint_count": 0, "commonness": 3},
        ],
    )

    r = client.get("/puzzles")
    assert r.status_code == 200
    body = r.json()

    assert body["total"] == 1
    assert body["items"][0]["id"] == 1
    assert body["items"][0]["title"] == "CARPET"


def test_get_puzzle_by_id(db):
    # Pull a single puzzle payload and make sure key fields are present.
    fake_tables(
        db,
        word=[
            {"id": 1, "text": "CARPET", "length": 6, "hint_count": 2, "commonness": 1}
        ],
        clue=[{"clue_text": "A floor covering", "tier": 1}],
        sub_word=[{"sub_word_id": 2, "start_offset": 0, "end_offset": 3}],
    )

    r = client.get("/puzzles/1")
    assert r.status_code == 200
    body = r.json()

    assert body["puzzle_id"] == 1
    assert body["title"] == "CARPET"
    assert body["sub_words"][0]["number"] == 1
    assert body["sub_words"][0]["answer_length"] == 3


def test_check_puzzle_answers(db):
    # A fully correct submission should come back solved.
    fake_tables(
        db,
        word=[
            {"id": 1, "text": "CARPET", "length": 6, "hint_count": 2, "commonness": 1}
        ],
        clue=[{"clue_text": "A floor covering", "tier": 1}],
        sub_word=[
            {"sub_word_id": 2, "start_offset": 0, "end_offset": 3},
            {"sub_word_id": 3, "start_offset": 3, "end_offset": 6},
        ],
    )

    r = client.post(
        "/puzzles/1/check",
        json={
            "guess": "carpet",
            "sub_guesses": [
                {"sub_word_id": 2, "guess": "car"},
                {"sub_word_id": 3, "guess": "pet"},
            ],
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["root"]["correct"] is True
    assert all(s["correct"] for s in body["sub_words"])
    assert body["solved"] is True


def test_get_full_puzzle_tree(db):
    # Full endpoint should return nested child nodes in one response.
    fake_tables(
        db,
        word=[
            {"id": 1, "text": "CARPET", "length": 6, "hint_count": 2, "commonness": 1},
            {"id": 2, "text": "CAR", "length": 3, "hint_count": 0, "commonness": 1},
            {"id": 3, "text": "PET", "length": 3, "hint_count": 0, "commonness": 1},
        ],
        clue=[
            {"word_id": 1, "clue_text": "A floor covering", "tier": 1},
            {"word_id": 2, "clue_text": "Vehicle", "tier": 1},
            {"word_id": 3, "clue_text": "Animal companion", "tier": 1},
        ],
        sub_word=[
            {"parent_word_id": 1, "sub_word_id": 2, "start_offset": 0, "end_offset": 3},
            {"parent_word_id": 1, "sub_word_id": 3, "start_offset": 3, "end_offset": 6},
        ],
    )

    r = client.get("/puzzles/1/full")
    assert r.status_code == 200
    body = r.json()

    assert body["puzzle_id"] == 1
    root = body["root"]
    assert root["text"] == "CARPET"
    assert len(root["sub_words"]) == 2
    assert root["sub_words"][0]["child"]["text"] == "CAR"
    assert root["sub_words"][1]["child"]["text"] == "PET"
