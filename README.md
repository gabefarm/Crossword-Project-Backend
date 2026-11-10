# Crossword-Project-Backend
This is the repository for the backend team of the crossword puzzle project for CMSC 447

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
API docs: http://127.0.0.1:8000/docs

## Test

```
pytest
```
Tests use a fake database, so no keys are needed.