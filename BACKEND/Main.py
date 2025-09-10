import os
import json
import faiss
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sentence_transformers import SentenceTransformer
import requests

# === Load environment ===
load_dotenv()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

# === Setup app ===
app = FastAPI()

# Allow frontend to talk to backend
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # You can restrict to ["http://localhost:3000"] if needed
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# === Load JSON data ===
with open("real_estate_data.json", "r", encoding="utf-8") as f:
    data = json.load(f)

texts = [entry["text"][:2000] for entry in data if "text" in entry]
urls = [entry["url"] for entry in data if "url" in entry]

# === Create embeddings ===
model = SentenceTransformer("all-MiniLM-L6-v2")
embeddings = model.encode(texts)

# === Create FAISS index ===
dimension = embeddings.shape[1]
index = faiss.IndexFlatL2(dimension)
index.add(np.array(embeddings))

# === Search relevant context ===
def search_context(query, top_k=3):
    query_embed = model.encode([query])
    distances, indices = index.search(np.array(query_embed), top_k)
    results = []
    for idx in indices[0]:
        snippet = texts[idx][:500]
        source = urls[idx]
        results.append(f"From {source}:\n{snippet}")
    return "\n\n".join(results)

# === Call OpenRouter API ===
def call_openrouter(prompt):
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "mistralai/mistral-7b-instruct",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3
    }
    try:
        response = requests.post(url, headers=headers, json=payload)
        data = response.json()
        if 'choices' in data:
            return data['choices'][0]['message']['content']
        elif 'error' in data:
            return f"❌ API Error: {data['error']}"
        else:
            return "❌ Unexpected API response"
    except Exception as e:
        return f"❌ Failed to connect to OpenRouter: {str(e)}"

# === Chat endpoint ===
@app.post("/chat")
async def chat(request: Request):
    body = await request.json()
    question = body.get("message", "")

    if not question:
        return {"response": "❌ No question provided"}

    context = search_context(question)
    prompt = f"""Use the information below to answer the question in a helpful and concise way.
Respond in the same language as the question and include useful details.

Context:
{context}

Question: {question}
Answer:"""

    answer = call_openrouter(prompt)
    return {"response": answer}