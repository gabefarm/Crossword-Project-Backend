# Crossword-Project-Backend

FastAPI + Supabase backend for nested crossword puzzles.

## Base URL

- Deployed: https://crossword-project-backend-9q0w.onrender.com
- Docs: https://crossword-project-backend-9q0w.onrender.com/docs

## Frontend quick steps

1. Get puzzle options:
   - `GET /puzzles`
   - or `GET /puzzles/difficulty/easy|medium|hard`
2. Pick an `id` from `items[]`.
3. Load the puzzle payload:
   - `GET /puzzles/{id}` (same payload as `/puzzles/{id}/full`)
4. Submit user guesses:
   - `POST /puzzles/{id}/check`

Frontend env:

`VITE_API_URL=https://crossword-project-backend-9q0w.onrender.com`

## Puzzle API calls

### `GET /puzzles`

Use this for the puzzle picker/list screen.

- Query params:
  - `limit` (default `50`, max `200`)
  - `offset` (default `0`)
  - `difficulty` (optional: `easy|medium|hard`)

Example:

`GET /puzzles?limit=20&offset=0&difficulty=easy`

Returns:
- `items[]` with puzzle metadata (`id`, `title`, `difficulty`, `height`, `width`, `grid_size`)
- paging fields (`total`, `limit`, `offset`)

### `GET /puzzles/difficulty/{difficulty}`

Use this when you want all puzzles in one difficulty bucket in one call.

Example:

`GET /puzzles/difficulty/medium`

Returns:
- `difficulty`
- `total`
- `items[]` (same puzzle metadata shape as `/puzzles`)

### `GET /puzzles/{puzzle_id}`

Use this to load a selected puzzle for gameplay/rendering.

Example:

`GET /puzzles/16`

Returns:
- puzzle metadata (`puzzle_id`, `title`, `difficulty`, `height`, `width`, `grid_size`)
- progress block (`solve_progress`, `solve_total`, `hints_used`)
- `answers[]` with placed entries:
  - `answer_id`, `row`, `col`, `direction`, `answer_length`, `clue`
  - nested `hints[]` with offsets and hint clue data

### `POST /puzzles/{puzzle_id}/check`

Use this to validate user input.

Example request:

```json
{
  "answers": [
    { "answer_id": 500, "guess": "CARPET" },
    { "answer_id": 501, "guess": "PET" }
  ]
}
```

Returns:
- `answers[]` with correctness per `answer_id`
- `submitted`, `expected`, `solved`

## Less-used calls

- `GET /puzzles/{puzzle_id}/full`
  - Alias of `GET /puzzles/{puzzle_id}`.
- `GET /words/{text}`
  - Word lookup/debug endpoint (not required for normal puzzle flow).
- `GET /health`
  - Basic uptime check.

## Local run

```bash
uvicorn main:app --reload
```

## Tests

```bash
pytest
```