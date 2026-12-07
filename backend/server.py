import asyncio
import hashlib
import io
import json
import logging
import os
import uuid
from contextlib import suppress
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import StreamingResponse, Response
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field
from bson import ObjectId
from pymongo import DESCENDING, IndexModel
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env', override=True)

import llm  # noqa: E402  (reads API keys from the environment loaded above)
from defaults import SYSTEM_TEMPLATE, REVISE_MODES, BRIEF_PROMPT  # noqa: E402
from docreader import extract_text  # noqa: E402

client = AsyncIOMotorClient(os.environ['MONGO_URL'])
db = client[os.environ['DB_NAME']]

INDEXES: dict[str, list[IndexModel]] = {
    "exchanges": [IndexModel([("created_at", DESCENDING)], name="created_desc")],
    "turns": [IndexModel([("created_at", DESCENDING)], name="created_desc")],
}

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                logger.error("ensure_indexes(%s): %s", collection, exc)

app = FastAPI()
api = APIRouter(prefix="/api")

STT_MARKER = "Entretien d'embauche."
HALLUCINATIONS = ("sous-titr", "amara", "merci d'avoir regardé", "abonnez-vous", "radio-canada", "merci à tous",
                  "thanks for watching", "♪")


class Document(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    text: str


class Profile(BaseModel):
    cv: str = ""
    offer: str = ""
    notes: str = ""
    documents: List[Document] = []
    model: str = "gpt-5.6-terra"


MODELS = {
    "gpt-5.6-terra": "openai",
    "gpt-5.6-luna": "openai",
    "claude-sonnet-5-5": "anthropic",
    "claude-opus-5-5": "anthropic",
    "gpt-5.5": "openai",
    "gpt-6-luna": "openai",
}
LIVE = {"question": "", "answer": "", "streaming": False, "updated": "", "screen_request": ""}


class Exchange(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    question: str
    answer: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SaidRequest(BaseModel):
    text: str


class AnswerRequest(BaseModel):
    question: str
    context: List[str] = []
    save: bool = True
    mode: Optional[str] = None
    previous: Optional[str] = None
    screenshot: Optional[str] = None


CACHE: dict = {}  # single-instance app: profile and session start are kept in memory


async def get_profile_doc() -> Profile:
    if "profile" not in CACHE:
        doc = await db.profile.find_one({"_id": "default"})
        if doc:
            doc.pop("_id")
        CACHE["profile"] = Profile(**doc) if doc else Profile()
    return CACHE["profile"]


async def get_session_start() -> str:
    if "session" not in CACHE:
        doc = await db.settings.find_one({"_id": "session"})
        CACHE["session"] = doc["started_at"] if doc else ""
    return CACHE["session"]


MAX_TURNS = 120
MAX_TRANSCRIPT_CHARS = 40000


def format_transcript(turns: list) -> str:
    """The whole session in order: recruiter utterances, the answers suggested to the candidate,
    and what the candidate really said out loud (captured from their microphone)."""
    lines = []
    for t in turns:
        if t.get("said"):
            lines.append(f"Moi (ce que j'ai réellement dit à voix haute) : {t['said']}")
            continue
        lines.append(f"Recruteur : {t['heard']}")
        lines.append(f"Réponse que tu m'as proposée : {t['answer']}" if t.get("answer")
                     else "(pas de réponse proposée : il continuait de parler)")
    text = "\n".join(lines)
    if len(text) > MAX_TRANSCRIPT_CHARS:
        text = "[…début de l'entretien coupé…]\n" + text[-MAX_TRANSCRIPT_CHARS:]
    return text or "(début de l'entretien)"


def stt_prompt(p: Profile) -> str:
    return f"{STT_MARKER} {p.offer[:300]}".replace("\n", " ")


def doc_fields(p: Profile) -> dict:
    docs = "\n\n".join(f"--- {d.name} ---\n{d.text[:40000]}" for d in p.documents) or "(aucun)"
    return dict(cv=p.cv[:15000] or "(non fourni)", offer=p.offer[:15000] or "(non fournie)",
                notes=p.notes[:10000] or "(aucune)", documents=docs)


def docs_hash(p: Profile) -> str:
    return hashlib.sha256(json.dumps(doc_fields(p), sort_keys=True).encode()).hexdigest()


async def build_brief(p: Profile, h: str) -> None:
    try:
        text = await llm.complete("Tu es un coach en recrutement rigoureux.", BRIEF_PROMPT.format(**doc_fields(p)))
        text = text.replace("**", "").replace("#", "").strip()
        await db.settings.update_one({"_id": "brief"}, {"$set": {"hash": h, "text": text}}, upsert=True)
        if docs_hash(CACHE.get("profile") or p) == h:
            CACHE["brief"] = {"hash": h, "text": text}
        logger.info("brief built (%d chars)", len(text))
    except Exception as e:
        logger.error("brief failed: %s", e)
    finally:
        CACHE.pop("brief_task", None)


def schedule_brief(p: Profile) -> None:
    h = docs_hash(p)
    task = CACHE.get("brief_task")
    if task and task[0] == h:
        return
    if task:
        task[1].cancel()
    if not (p.cv.strip() or p.offer.strip()):
        CACHE["brief"] = {"hash": h, "text": ""}
        return
    CACHE["brief_task"] = (h, asyncio.create_task(build_brief(p, h)))


async def get_brief(p: Profile) -> str:
    """Prep sheet for the current documents; empty (and being rebuilt) if documents changed."""
    h = docs_hash(p)
    if "brief" not in CACHE:
        CACHE["brief"] = await db.settings.find_one({"_id": "brief"}) or {}
    if CACHE["brief"].get("hash") == h:
        return CACHE["brief"].get("text", "")
    schedule_brief(p)
    return ""


def system_prompt(p: Profile, brief: str = "") -> str:
    return SYSTEM_TEMPLATE.format(**doc_fields(p), brief=brief or "(en cours de préparation : appuie-toi sur le CV et l'offre)")


@api.get("/")
async def root():
    return {"message": "Interview copilot ready"}


@api.get("/profile", response_model=Profile)
async def read_profile():
    return await get_profile_doc()


@api.put("/profile", response_model=Profile)
async def update_profile(p: Profile):
    await db.profile.update_one({"_id": "default"}, {"$set": p.model_dump()}, upsert=True)
    CACHE["profile"] = p
    await get_brief(p)  # rebuilds the prep sheet in the background if documents changed
    return p


@api.get("/brief")
async def read_brief():
    p = await get_profile_doc()
    text = await get_brief(p)
    return {"ready": bool(text), "text": text}


@api.post("/profile/reset", response_model=Profile)
async def reset_profile():
    await db.profile.delete_one({"_id": "default"})
    CACHE.pop("profile", None)
    return await get_profile_doc()


@api.post("/extract")
async def extract(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (15 Mo max)")
    try:
        text = extract_text(file.filename or "", data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("extract failed: %s", e)
        raise HTTPException(status_code=400, detail="Fichier illisible ou corrompu")
    if not text.strip():
        raise HTTPException(status_code=422, detail="Aucun texte lisible dans ce fichier")
    return {"name": file.filename, "text": text}


@api.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    data = await audio.read()
    if len(data) < 2000:
        return {"text": ""}
    prompt = stt_prompt(await get_profile_doc())
    res = None
    for model in ("gpt-4o-transcribe", "gpt-4o-mini-transcribe", "whisper-1"):
        buf = io.BytesIO(data)
        buf.name = audio.filename or "audio.wav"
        try:
            res = await asyncio.wait_for(llm.transcribe(buf, model=model, language="fr", prompt=prompt), timeout=8)
            break
        except Exception as e:
            logger.error("transcribe failed with %s: %s", model, e)
    if res is None:
        raise HTTPException(status_code=502, detail="Transcription échouée")
    text = res.strip()
    text = text.replace(prompt, "").replace(STT_MARKER, "").strip()
    logger.info("transcript (%d bytes): %r", len(data), text[:200])
    if not text or any(h in text.lower() for h in HALLUCINATIONS):
        text = ""
    return {"text": text}


@api.post("/answer")
async def answer(req: AnswerRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question vide")
    profile, session_start = await asyncio.gather(get_profile_doc(), get_session_start())
    brief = await get_brief(profile)
    since = max((datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(), session_start)
    revise = req.mode in REVISE_MODES and bool(req.previous)
    turns = await db.turns.find({"created_at": {"$gte": since}}).sort("created_at", -1).limit(MAX_TURNS).to_list(MAX_TURNS)
    turns.reverse()
    # The page glues a fragment cut by a pause onto the previous one: drop the now-duplicated fragment.
    pending = []  # DB writes that don't need to finish before the model starts talking
    last_heard = turns[-1].get("heard") if turns else None
    if not revise and last_heard and question.startswith(last_heard) and question != last_heard:
        pending.append(db.turns.delete_one({"_id": turns.pop()["_id"]}))
    transcript = format_transcript(turns)
    screen_note = ("\n\nUne capture de l'écran partagé est jointe : si la question porte sur ce qui est affiché "
                   "(exercice, test, QCM, code, schéma, question écrite, slide), appuie-toi dessus et donne directement la réponse "
                   "avec une courte justification. Ne décris jamais d'action (pas de « je vais faire défiler », « je vais regarder ») : "
                   "si une partie est coupée, réponds au mieux avec ce qui est visible. Sinon ignore la capture."
                   if req.screenshot else "")
    prompt = (f"DÉROULÉ DE L'ENTRETIEN JUSQU'ICI (tout ce qui a été dit, dans l'ordre) :\n{transcript}\n\n"
              f"Le recruteur dit maintenant : « {question} »{screen_note}\n\n"
              "Relis tout le déroulé : si cette phrase complète un énoncé, un cas ou une question commencés plus haut, "
              "réponds à l'ensemble.\n\nCe que je dis à voix haute :")
    if revise:
        prompt = (f"DÉROULÉ DE L'ENTRETIEN JUSQU'ICI :\n{transcript}\n\n"
                  f"Question du recruteur : « {question} »\nMa réponse actuelle : « {req.previous} »\n\n"
                  f"{REVISE_MODES[req.mode]}\n\nNouvelle version, à dire à voix haute :")
    turn_id = None
    if req.save and not revise:
        turn_id = ObjectId()
        pending.append(db.turns.insert_one({"_id": turn_id, "heard": question, "answer": None,
                                            "created_at": datetime.now(timezone.utc).isoformat()}))
    writes = asyncio.gather(*pending)
    model = profile.model if profile.model in MODELS else "gpt-5.6-terra"
    images = req.screenshot.split(",")[-1] if req.screenshot else None

    def stream(img):
        return llm.stream_answer(MODELS[model], model, system_prompt(profile, brief), prompt, img)

    async def gen():
        full = ""
        LIVE.update(question=question, answer="", streaming=True, updated=datetime.now(timezone.utc).isoformat())
        try:
            for attempt, imgs in enumerate([images, None] if images else [None, None]):
                try:
                    async for content in stream(imgs):
                        delta = content.replace('`', '').replace('**', '')
                        full += delta
                        LIVE["answer"] = full
                        yield f"data: {json.dumps({'delta': delta})}\n\n"
                    break
                except Exception as e:
                    logger.error("answer failed (attempt %d): %s", attempt + 1, e)
                    if isinstance(e, llm.BudgetError):
                        yield f"data: {json.dumps({'error': 'BUDGET'})}\n\n"
                        return
                    if full or attempt == 1:
                        yield f"data: {json.dumps({'error': 'Génération échouée'})}\n\n"
                        return
        finally:
            LIVE.update(streaming=False, updated=datetime.now(timezone.utc).isoformat())
        await writes
        final = full.strip()
        if final not in ("—", "-"):
            if turn_id is not None:
                await db.turns.update_one({"_id": turn_id}, {"$set": {"answer": final}})
            elif revise and req.save:
                last = await db.turns.find_one({"heard": question}, sort=[("created_at", -1)])
                if last:
                    await db.turns.update_one({"_id": last["_id"]}, {"$set": {"answer": final}})
        if req.save and final and final not in ("—", "-"):
            latest = await db.exchanges.find_one({"question": question}, sort=[("created_at", -1)]) if revise else None
            if latest:
                await db.exchanges.update_one({"_id": latest["_id"]}, {"$set": {"answer": final}})
            else:
                await db.exchanges.insert_one(Exchange(question=question, answer=final).model_dump())
        yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@api.post("/said")
async def said(req: SaidRequest):
    """What the candidate said out loud: kept in the interview memory, never answered."""
    text = req.text.strip()
    if text and not any(h in text.lower() for h in HALLUCINATIONS):
        await db.turns.insert_one({"said": text, "created_at": datetime.now(timezone.utc).isoformat()})
    return {"ok": True}


@api.get("/live")
async def live():
    return LIVE


@api.post("/screen/request")
async def request_screen_answer():
    """Asks the open web app (which holds the screen share) to answer what is on screen."""
    LIVE["screen_request"] = datetime.now(timezone.utc).isoformat()
    return {"screen_request": LIVE["screen_request"]}


@api.post("/session/new")
async def new_session():
    started = datetime.now(timezone.utc).isoformat()
    await db.settings.update_one({"_id": "session"}, {"$set": {"started_at": started}}, upsert=True)
    CACHE["session"] = started
    LIVE.update(question="", answer="", streaming=False, updated=started)
    return {"started_at": started}


@api.get("/exchanges/export")
async def export_exchanges(format: str = Query("txt", pattern="^(txt|docx)$")):
    docs = await db.exchanges.find({}, {"_id": 0}).sort("created_at", 1).to_list(5000)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if format == "docx":
        from docx import Document as DocxDocument
        d = DocxDocument()
        d.add_heading("Historique de l'entretien", 0)
        for e in docs:
            d.add_paragraph(e["created_at"][:16].replace("T", " "), style="Caption")
            d.add_paragraph().add_run(f"Recruteur : {e['question']}").bold = True
            d.add_paragraph(f"Réponse : {e['answer']}")
        buf = io.BytesIO()
        d.save(buf)
        return Response(buf.getvalue(), headers={"Content-Disposition": f'attachment; filename="entretien-{stamp}.docx"'},
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    lines = [f"[{e['created_at'][:16].replace('T', ' ')}]\nRecruteur : {e['question']}\nRéponse : {e['answer']}\n" for e in docs]
    return Response("\n".join(lines) or "Aucun échange.", media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="entretien-{stamp}.txt"'})


@api.get("/exchanges", response_model=List[Exchange])
async def list_exchanges(limit: int = Query(50, ge=1, le=200)):
    docs = await db.exchanges.find({}, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return [Exchange(**d) for d in docs]


@api.delete("/exchanges")
async def clear_exchanges():
    await db.exchanges.delete_many({})
    await db.turns.delete_many({})
    return {"ok": True}


app.include_router(api)
app.add_middleware(CORSMiddleware, allow_credentials=True,
                   allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
                   allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
async def startup():
    app.state.index_task = asyncio.create_task(ensure_indexes())


@app.on_event("shutdown")
async def shutdown():
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()
