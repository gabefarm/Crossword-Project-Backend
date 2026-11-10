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