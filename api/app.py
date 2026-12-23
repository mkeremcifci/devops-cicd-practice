import os 
import socket
from fastapi import FastAPI
import redis

app = FastAPI()

r = redis.Redis(
    host = os.getenv("REDIS_HOST", "redis"),
    port = int(os.getenv("REDIS_PORT", "6379")),
    decode_responses = True,
)

@app.get("/health")
def health():
    r.ping()
    return {"status": "broken"}
    #return {"status": "ok"}

@app.get("/info")
def info():
    return {
    "service": "api",
    "hostname": socket.gethostname(),
    "redis_host": os.getenv("REDIS_HOST", "redis")
}

@app.get("/visits")
def visits():
    count = r.incr("portal:visits")
    return {"visits": count}

