# Crossword-Project-Backend

Backend API for the CMSC 447 nested crossword project.

The API is built with FastAPI and Supabase, and exposes endpoints for:
- system checks (`/`, `/health`)
- word lookup (`/words/{text}`)
- puzzle listing, loading, and answer checking (`/puzzles*`)

## Production Base URL

`https://crossword-project-backend-9q0w.onrender.com`

## Setup

1. Create a virtual environment and install packages:
   ```
   python -m venv .venv
   .venv\Scripts\activate        # Mac/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and fill in the Supabase values
   (Supabase dashboard → Project Settings → API Keys). Never commit `.env`.
3. `CORS_ORIGINS` in `.env` lists the frontend URLs allowed to call the API,
   comma-separated (default: `http://localhost:3000,http://localhost:5173`).

## Run

```
uvicorn main:app --reload
```

## API Docs

- Swagger UI: https://crossword-project-backend-9q0w.onrender.com/docs
- ReDoc: https://crossword-project-backend-9q0w.onrender.com/redoc
- OpenAPI JSON: https://crossword-project-backend-9q0w.onrender.com/openapi.json

Yes — all current endpoints are included in docs automatically.

## Endpoints

### 1) `GET /`

Quick root endpoint to verify the API is reachable.

**Example response**

```json
{
   "message": "Nested Crossword API",
   "docs": "/docs"
}
```

---

### 2) `GET /health`

Lightweight health check for monitoring and environment checks.

**Example response**

```json
{
   "status": "ok"
}
```

---

### 3) `GET /words/{text}`

Returns one word by text (case-insensitive input), plus clues and sub-words.

**Path params**
- `text` (string): target word text

**Example request**
- `GET https://crossword-project-backend-9q0w.onrender.com/words/carpet`

**Example response**

```json
{
   "id": 1,
   "text": "CARPET",
   "length": 6,
   "frequency": 12.34,
   "clues": [
      { "clue_text": "A floor covering", "tier": 1 }
   ],
   "sub_words": [
      {
         "sub_word_id": 2,
         "start_offset": 0,
         "end_offset": 3,
         "text": "CAR",
         "number": 1,
         "answer_length": 3
      }
   ]
}
```

---

### 4) `GET /puzzles`

Returns playable puzzles (currently words with `hint_count > 0`) with simple pagination.

**Query params**
- `limit` (int, default `50`, min `1`, max `200`)
- `offset` (int, default `0`, min `0`)

**Example request**
- `GET https://crossword-project-backend-9q0w.onrender.com/puzzles?limit=20&offset=0`

**Example response**

```json
{
   "items": [
      {
         "id": 1,
         "title": "CARPET",
         "answer_length": 6,
         "hint_count": 2,
         "commonness": 1
      }
   ],
   "total": 120,
   "limit": 20,
   "offset": 0
}
```

---

### 5) `GET /puzzles/{puzzle_id}`

Returns a single-puzzle summary payload by ID
**Path params**
- `puzzle_id` (int): puzzle/word id

**Example request**
- `GET https://crossword-project-backend-9q0w.onrender.com/puzzles/1`

**Example response**

```json
{
   "puzzle_id": 1,
   "title": "CARPET",
   "answer_length": 6,
   "metadata": {
      "commonness": 1,
      "hint_count": 2
   },
   "clues": [
      { "clue_text": "A floor covering", "tier": 1 }
   ],
   "sub_words": [
      {
         "sub_word_id": 2,
         "start_offset": 0,
         "end_offset": 3,
         "text": "CAR",
         "number": 1,
         "answer_length": 3
      }
   ]
}
```

---

### 6) `POST /puzzles/{puzzle_id}/check`

Checks submitted answers for the root puzzle word and each sub-word.

**Path params**
- `puzzle_id` (int): puzzle/word id

**Example request URL**
- `POST https://crossword-project-backend-9q0w.onrender.com/puzzles/1/check`

**Request body**

```json
{
   "guess": "carpet",
   "sub_guesses": [
      { "sub_word_id": 2, "guess": "car" },
      { "sub_word_id": 3, "guess": "pet" }
   ]
}
```

---

### 7) `GET /puzzles/{puzzle_id}/full`

Returns the entire nested puzzle tree in one 

**Path params**
- `puzzle_id` (int): puzzle/word id

**Example request**
- `GET https://crossword-project-backend-9q0w.onrender.com/puzzles/1/full`

**Example response (shape)**

```json
{
   "puzzle_id": 1,
   "root": {
      "id": 1,
      "text": "CARPET",
      "answer_length": 6,
      "metadata": {
         "commonness": 1,
         "hint_count": 2
      },
      "clues": [
         { "clue_text": "A floor covering", "tier": 1 }
      ],
      "sub_words": [
         {
            "number": 1,
            "sub_word_id": 2,
            "text": "CAR",
            "start_offset": 0,
            "end_offset": 3,
            "answer_length": 3,
            "child": {
               "id": 2,
               "text": "CAR",
               "answer_length": 3,
               "metadata": {
                  "commonness": 1,
                  "hint_count": 0
               },
               "clues": [
                  { "clue_text": "Vehicle", "tier": 1 }
               ],
               "sub_words": []
            }
         }
      ]
   }
}
```

**Response body**

```json
{
   "puzzle_id": 1,
   "root": {
      "expected_length": 6,
      "correct": true
   },
   "sub_words": [
      {
         "number": 1,
         "sub_word_id": 2,
         "start_offset": 0,
         "end_offset": 3,
         "expected_length": 3,
         "correct": true
      }
   ],
   "solved": true
}
```

## Frontend quick start

Set a frontend env var to your API base URL:

- local: `http://127.0.0.1:8000`
- deployed: `https://crossword-project-backend-9q0w.onrender.com`

Frontend env example:

`VITE_API_URL=https://crossword-project-backend-9q0w.onrender.com`

Recommended request flow:
1. `GET /puzzles` to list available puzzles
2. `GET /puzzles/{id}/full` to load full nested puzzle for UI in one call
3. `POST /puzzles/{id}/check` when user submits guesses

## Test

```
pytest
```
Tests use a fake database, so no keys are needed.