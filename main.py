import os
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, HTTPException
from Database.db import sb


# Lets you view the database
#Endpoint For Checks http://127.0.0.1:8000/docs
app = FastAPI(title="Nested Crossword")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message": "Nested Crossword API", "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/words/{text}")
def get_word(text: str):
    rows = sb.table("word").select("*").eq("text", text.upper()).execute().data
    if not rows:
        raise HTTPException(404, "word not found")
    w = rows[0]
    clues = sb.table("clue").select("clue_text,tier").eq("word_id", w["id"]).execute().data
    subs = (sb.table("sub_word").select("sub_word_id,start_offset,end_offset")
              .eq("parent_word_id", w["id"]).order("start_offset").execute().data)
    for s in subs:
        s["text"] = w["text"][s["start_offset"]:s["end_offset"]]
    return {**w, "clues": clues, "sub_words": subs}