from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import json, os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def load_ads():
    with open("ads.json", "r") as f:
        return json.load(f)

@app.get("/ads/banner")
def banner():
    return load_ads().get("banner", {})

@app.get("/ads/interstitial")
def interstitial():
    return load_ads().get("interstitial", {})

@app.get("/ads/native")
def native():
    return load_ads().get("native", {})

@app.get("/health")
def health():
    return {"status": "ok"}
