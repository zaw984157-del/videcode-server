import os, subprocess, tempfile, uuid, asyncio
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
import edge_tts

app = FastAPI(title="VideCode Server")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
WORK = Path(tempfile.gettempdir()) / "videcode-server"
WORK.mkdir(parents=True, exist_ok=True)

@app.get("/")
def root():
    return {"ok": True, "name": "VideCode Server"}

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/audio-chunks")
async def audio_chunks(file: UploadFile = File(...)):
    job = uuid.uuid4().hex
    jobdir = WORK / job
    jobdir.mkdir(parents=True, exist_ok=True)
    src = jobdir / "input.bin"
    with open(src, "wb") as f:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
    pattern = str(jobdir / "chunk%03d.mp3")
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
         "-b:a", "32k", "-f", "segment", "-segment_time", "300", pattern],
        capture_output=True, text=True, timeout=1800,
    )
    chunks = sorted(jobdir.glob("chunk*.mp3"))
    try:
        src.unlink()
    except Exception:
        pass
    if r.returncode != 0 or not chunks:
        raise HTTPException(400, (r.stderr or "audio extract failed")[-500:])
    return {"ok": True, "job": job, "chunks": [f"/files/{job}/{p.name}" for p in chunks]}

@app.get("/files/{job}/{name}")
def get_file(job: str, name: str):
    if "/" in job or "/" in name or ".." in job or ".." in name:
        raise HTTPException(400, "bad path")
    path = WORK / job / name
    if not path.exists():
        raise HTTPException(404, "not found")
    return FileResponse(path, media_type="audio/mpeg", filename=name)

class TTS(BaseModel):
    text: str
    voice: str = "thiha"

@app.post("/tts")
async def tts(data: TTS):
    voice = "my-MM-NilarNeural" if data.voice == "nilar" else "my-MM-ThihaNeural"
    out = WORK / f"tts-{uuid.uuid4().hex}.mp3"
    await edge_tts.Communicate(data.text, voice).save(str(out))
    return FileResponse(out, media_type="audio/mpeg", filename="voice.mp3")
