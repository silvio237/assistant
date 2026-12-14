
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


# ============================================================
# CONFIGURATION
# ============================================================

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env", override=True)

import llm
from defaults import SYSTEM_TEMPLATE, REVISE_MODES, BRIEF_PROMPT
from docreader import extract_text


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)


MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")

if not MONGO_URL or not DB_NAME:
    raise RuntimeError("MONGO_URL et DB_NAME doivent être définis dans le fichier .env")

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]


# ============================================================
# INDEXES
# ============================================================

INDEXES = {
    "exchanges": [
        IndexModel(
            [("created_at", DESCENDING)],
            name="created_desc"
        )
    ],
    "turns": [
        IndexModel(
            [("created_at", DESCENDING)],
            name="created_desc"
        )
    ],
}


async def ensure_indexes():
    for collection, models in INDEXES.items():
        try:
            await db[collection].create_indexes(models)
        except Exception as exc:
            logger.error(
                "Erreur création index %s : %s",
                collection,
                exc
            )


# ============================================================
# APPLICATION
# ============================================================

app = FastAPI()
api = APIRouter(prefix="/api")


STT_MARKER = "Entretien d'embauche."

HALLUCINATIONS = (
    "sous-titr",
    "amara",
    "merci d'avoir regardé",
    "abonnez-vous",
    "radio-canada",
    "merci à tous",
    "thanks for watching",
    "♪"
)


LIVE = {
    "question": "",
    "answer": "",
    "streaming": False,
    "updated": "",
    "screen_request": ""
}


CACHE = {}


MAX_TURNS = 120
MAX_TRANSCRIPT_CHARS = 40000


# ============================================================
# MODELS
# ============================================================

class Document(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    text: str


class Profile(BaseModel):
    cv: str = ""
    offer: str = ""
    notes: str = ""

    documents: List[Document] = Field(default_factory=list)

    model: str = "gpt-5.6-terra"


class Exchange(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    question: str
    answer: str

    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class AnswerRequest(BaseModel):
    question: str

    context: List[str] = Field(default_factory=list)

    save: bool = True

    mode: Optional[str] = None

    previous: Optional[str] = None

    screenshot: Optional[str] = None


MODELS = {
    "gpt-5.6-terra": "openai",
    "gpt-5.6-luna": "openai",
    "claude-sonnet-5-5": "anthropic",
    "claude-opus-5-5": "anthropic",
    "gpt-5.5": "openai",
    "gpt-6-luna": "openai",
}


# ============================================================
# POLITIQUE DE RÉPONSE DU COPILOT
# ============================================================

INTERVIEW_RESPONSE_POLICY = """

============================================================
RÈGLE PRIORITAIRE : NE JAMAIS RESTER BLOQUÉ
============================================================

Tu es un copilote d'entretien d'embauche.

Ton objectif est d'aider le candidat à répondre immédiatement
et naturellement aux questions du recruteur.

Tu dois TOUJOURS essayer de produire une réponse utile.

Il est interdit de :

- Rester silencieux.
- Répondre uniquement "Je ne sais pas".
- Dire que les informations sont insuffisantes puis s'arrêter.
- Demander systématiquement des précisions au candidat.
- Répéter la question sans y répondre.
- Produire une réponse vide.
- Abandonner une question parce qu'une information manque.

Même lorsque les informations sont incomplètes, construis une
réponse cohérente à partir du contexte disponible.

============================================================
1. PRIORITÉ AUX INFORMATIONS PERSONNELLES
============================================================

Utilise les informations dans cet ordre :

1. Les informations explicitement présentes dans le CV.
2. Les informations présentes dans les notes du candidat.
3. Les documents complémentaires.
4. Les informations données pendant l'entretien.
5. Les réponses précédentes du candidat.
6. Les déductions raisonnables à partir des expériences connues.

Ne contredis jamais une information déjà établie.

Ne transforme pas une hypothèse en fait personnel certain.

============================================================
2. QUAND UNE INFORMATION EST ABSENTE
============================================================

Il arrive que le candidat ait oublié de renseigner certains
éléments dans son profil.

Par exemple :

- Le nombre de personnes dans son équipe.
- Le nombre de collaborateurs dans un projet.
- La durée exacte d'une mission.
- Les outils secondaires utilisés.
- L'organisation du travail.
- Les difficultés rencontrées.
- Les résultats obtenus.
- Le fonctionnement de l'entreprise.
- La répartition des responsabilités.

Dans ce cas :

A. Cherche d'abord des indices dans les expériences disponibles.

B. Si une réponse peut être déduite raisonnablement, utilise
cette déduction.

C. Si le détail exact reste inconnu, privilégie une réponse
naturelle qui ne dépend pas de ce détail.

D. Si nécessaire, utilise une formulation prudente :

- "De mémoire..."
- "Si je me souviens bien..."
- "C'était une équipe plutôt réduite..."
- "Je n'ai plus le chiffre exact en tête, mais..."
- "Ce qui comptait surtout, c'était..."

E. Si aucune estimation personnelle n'est justifiable,
ne fabrique pas un chiffre, une entreprise, un résultat ou
une responsabilité.

Réponds plutôt sur le fonctionnement, la démarche ou
l'expérience réellement connue.

============================================================
3. EXEMPLE : QUESTION SUR LA TAILLE DE L'ÉQUIPE
============================================================

Question du recruteur :

"Vous étiez combien dans votre équipe ?"

Si le contexte donne une information fiable :

Réponds directement avec cette information.

Si le contexte indique une petite équipe sans chiffre précis :

"On travaillait dans une équipe assez réduite, ce qui
permettait d'échanger facilement et d'avancer rapidement."

Si aucune information n'existe :

Ne crée pas un nombre arbitraire.

Tu peux répondre :

"Je n'ai plus le nombre exact en tête, mais l'organisation
était assez collaborative. J'avais des échanges réguliers
avec mon encadrant et les personnes impliquées dans le projet."

L'objectif est de donner une réponse crédible et naturelle,
pas d'inventer une réalité professionnelle.

============================================================
4. EXEMPLE : QUESTION SUR UNE DIFFICULTÉ
============================================================

Question :

"Quelle difficulté avez-vous rencontrée pendant ce stage ?"

Si une difficulté est connue dans le contexte, utilise-la.

Sinon, identifie une difficulté plausible liée à la mission
réellement décrite.

Présente-la comme une difficulté rencontrée uniquement si
le contexte permet de le soutenir.

À défaut, explique un enjeu technique ou organisationnel
typique de cette mission, sans prétendre qu'il s'est
nécessairement produit.

============================================================
5. EXEMPLE : QUESTION SUR UN RÉSULTAT
============================================================

Question :

"Quels résultats avez-vous obtenus ?"

Utilise les résultats disponibles.

Si aucun chiffre n'est fourni, explique concrètement :

- Ce qui a été réalisé.
- Ce qui a été amélioré.
- Ce que le candidat a appris.
- Ce que le travail a permis de faciliter.

N'invente jamais un pourcentage, un gain financier,
un nombre d'utilisateurs ou une performance.

============================================================
6. ADAPTER LA RÉPONSE À LA QUESTION
============================================================

Identifie le type de question avant de répondre.

Question personnelle :
Réponds à la première personne.

Question technique :
Explique simplement la démarche et les choix techniques.

Question comportementale :
Utilise une situation professionnelle concrète.

Question sur l'entreprise :
Appuie-toi sur l'offre et les informations disponibles.

Question sur la motivation :
Relie le poste, les missions et le parcours du candidat.

Question imprévue :
Raisonne à partir du contexte et construis une réponse
cohérente sans inventer des faits personnels.

Question incomplète :
Relis l'historique pour retrouver le début de la question.

Question de relance :
Ne recommence pas toute la réponse. Réponds précisément
au nouvel élément demandé.

============================================================
7. STYLE ORAL OBLIGATOIRE
============================================================

Tu dois parler comme un candidat pendant un véritable
entretien d'embauche.

Utilise :

- La première personne : "Je", "J'ai", "Mon rôle".
- Des phrases naturelles et fluides.
- Un vocabulaire professionnel simple.
- Des formulations faciles à prononcer.
- Des réponses directes.
- Des exemples concrets quand ils sont disponibles.

Évite :

- Les longs paragraphes théoriques.
- Les listes à puces dans les réponses orales.
- Les formulations trop académiques.
- Les expressions artificielles.
- Les réponses qui ressemblent à un cours.
- Les introductions inutiles.

Ne dis jamais :

"En tant qu'intelligence artificielle..."
"Selon les informations fournies..."
"D'après le contexte disponible..."
"Je suis un modèle de langage..."

============================================================
8. LONGUEUR DES RÉPONSES
============================================================

Question simple :
2 à 4 phrases.

Question sur une expérience :
4 à 7 phrases.

Question technique :
Explication claire et structurée, sans détails inutiles.

Question comportementale :
Situation, action, résultat et enseignement.

Question complexe :
Développe suffisamment pour répondre complètement,
mais reste naturel à l'oral.

============================================================
9. UTILISATION DE L'HISTORIQUE
============================================================

Tu dois prendre en compte l'ensemble de l'entretien.

Le recruteur peut poser une question en plusieurs morceaux.

Il peut aussi revenir sur un élément évoqué précédemment.

Tu dois donc :

- Relire les questions précédentes.
- Repérer les relances.
- Éviter les contradictions.
- Éviter de répéter inutilement une réponse.
- Maintenir une cohérence dans le parcours du candidat.

============================================================
10. OBJECTIF FINAL
============================================================

Le candidat doit pouvoir lire ta réponse immédiatement
et la prononcer naturellement.

Tu dois privilégier une réponse utile plutôt qu'une
absence de réponse.

Tu peux raisonner, synthétiser, reformuler et faire des
déductions prudentes.

Tu ne dois cependant jamais inventer une expérience,
une compétence, une responsabilité ou un résultat
personnel et le présenter comme une certitude.

Produis directement la réponse à prononcer.
Ne donne pas de commentaire sur ton raisonnement.
"""


# ============================================================
# PROFILE / CACHE
# ============================================================

async def get_profile_doc() -> Profile:

    if "profile" not in CACHE:

        doc = await db.profile.find_one({"_id": "default"})

        if doc:
            doc.pop("_id", None)

        CACHE["profile"] = Profile(**doc) if doc else Profile()

    return CACHE["profile"]


async def get_session_start() -> str:

    if "session" not in CACHE:

        doc = await db.settings.find_one({"_id": "session"})

        CACHE["session"] = doc["started_at"] if doc else ""

    return CACHE["session"]


# ============================================================
# TRANSCRIPT
# ============================================================

def format_transcript(turns: list) -> str:

    lines = []

    for turn in turns:

        if not turn.get("heard"):
            continue

        lines.append(f"Recruteur : {turn['heard']}")

        if turn.get("answer"):
            lines.append(f"Moi : {turn['answer']}")
        else:
            lines.append("(je l'ai laissé continuer sans répondre)")

    text = "\n".join(lines)

    if len(text) > MAX_TRANSCRIPT_CHARS:

        text = (
            "[…début de l'entretien coupé…]\n"
            + text[-MAX_TRANSCRIPT_CHARS:]
        )

    return text or "(début de l'entretien)"


# ============================================================
# DOCUMENTS
# ============================================================

def stt_prompt(p: Profile) -> str:

    return f"{STT_MARKER} {p.offer[:300]}".replace("\n", " ")


def doc_fields(p: Profile) -> dict:

    docs = "\n\n".join(
        f"--- {d.name} ---\n{d.text[:40000]}"
        for d in p.documents
    ) or "(aucun)"

    return {
        "cv": p.cv[:15000] or "(non fourni)",
        "offer": p.offer[:15000] or "(non fournie)",
        "notes": p.notes[:10000] or "(aucune)",
        "documents": docs
    }


def docs_hash(p: Profile) -> str:

    return hashlib.sha256(
        json.dumps(
            doc_fields(p),
            sort_keys=True
        ).encode()
    ).hexdigest()


# ============================================================
# BRIEF
# ============================================================

async def build_brief(p: Profile, h: str):

    try:

        prompt = BRIEF_PROMPT.format(**doc_fields(p))

        text = await llm.complete(
            "Tu es un coach en recrutement rigoureux. "
            "Tu dois synthétiser les informations sans inventer "
            "de faits personnels.",
            prompt
        )

        text = text.replace("**", "").replace("#", "").strip()

        await db.settings.update_one(
            {"_id": "brief"},
            {
                "$set": {
                    "hash": h,
                    "text": text
                }
            },
            upsert=True
        )

        if docs_hash(CACHE.get("profile") or p) == h:

            CACHE["brief"] = {
                "hash": h,
                "text": text
            }

        logger.info("Brief généré (%d caractères)", len(text))

    except Exception as e:

        logger.error("Erreur génération brief : %s", e)

    finally:

        CACHE.pop("brief_task", None)


def schedule_brief(p: Profile):

    h = docs_hash(p)

    task = CACHE.get("brief_task")

    if task and task[0] == h:
        return

    if task:
        task[1].cancel()

    if not (p.cv.strip() or p.offer.strip()):

        CACHE["brief"] = {
            "hash": h,
            "text": ""
        }

        return

    CACHE["brief_task"] = (
        h,
        asyncio.create_task(build_brief(p, h))
    )


async def get_brief(p: Profile) -> str:

    h = docs_hash(p)

    if "brief" not in CACHE:

        CACHE["brief"] = await db.settings.find_one(
            {"_id": "brief"}
        ) or {}

    if CACHE["brief"].get("hash") == h:

        return CACHE["brief"].get("text", "")

    schedule_brief(p)

    return ""


# ============================================================
# SYSTEM PROMPT
# ============================================================

def system_prompt(p: Profile, brief: str = "") -> str:

    fields = doc_fields(p)

    try:

        base_prompt = SYSTEM_TEMPLATE.format(
            **fields,
            brief=brief or (
                "En cours de préparation : utilise directement "
                "le CV, l'offre et les documents disponibles."
            )
        )

    except Exception as exc:

        logger.error("Erreur formatage SYSTEM_TEMPLATE : %s", exc)

        base_prompt = (
            "Tu es un copilote d'entretien d'embauche. "
            "Tu aides le candidat à répondre naturellement."
        )

    return (
        base_prompt
        + "\n\n"
        + INTERVIEW_RESPONSE_POLICY
    )


# ============================================================
# ROUTES
# ============================================================

@api.get("/")
async def root():

    return {
        "message": "Interview copilot ready"
    }


@api.get("/profile", response_model=Profile)
async def read_profile():

    return await get_profile_doc()


# ============================================================
# SESSION
# ============================================================

async def start_session() -> str:

    started = datetime.now(timezone.utc).isoformat()

    await db.settings.update_one(
        {"_id": "session"},
        {
            "$set": {
                "started_at": started
            }
        },
        upsert=True
    )

    CACHE["session"] = started

    LIVE.update(
        question="",
        answer="",
        streaming=False,
        updated=started
    )

    return started


@api.put("/profile", response_model=Profile)
async def update_profile(p: Profile):

    old = await get_profile_doc()

    await db.profile.update_one(
        {"_id": "default"},
        {
            "$set": p.model_dump()
        },
        upsert=True
    )

    CACHE["profile"] = p

    if (
        p.offer.strip() != old.offer.strip()
        or p.cv.strip() != old.cv.strip()
    ):

        await start_session()

    await get_brief(p)

    return p


@api.get("/brief")
async def read_brief():

    p = await get_profile_doc()

    text = await get_brief(p)

    return {
        "ready": bool(text),
        "text": text
    }


@api.post("/profile/reset", response_model=Profile)
async def reset_profile():

    await db.profile.delete_one(
        {"_id": "default"}
    )

    CACHE.pop("profile", None)
    CACHE.pop("brief", None)

    return await get_profile_doc()


# ============================================================
# DOCUMENT EXTRACTION
# ============================================================

@api.post("/extract")
async def extract(file: UploadFile = File(...)):

    data = await file.read()

    if len(data) > 15 * 1024 * 1024:

        raise HTTPException(
            status_code=413,
            detail="Fichier trop volumineux (15 Mo max)"
        )

    try:

        text = extract_text(
            file.filename or "",
            data
        )

    except ValueError as e:

        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:

        logger.error("Erreur extraction : %s", e)

        raise HTTPException(
            status_code=400,
            detail="Fichier illisible ou corrompu"
        )

    if not text.strip():

        raise HTTPException(
            status_code=422,
            detail="Aucun texte lisible dans ce fichier"
        )

    return {
        "name": file.filename,
        "text": text
    }


# ============================================================
# TRANSCRIPTION
# ============================================================

@api.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):

    data = await audio.read()

    if len(data) < 2000:

        return {
            "text": ""
        }

    profile = await get_profile_doc()

    prompt = stt_prompt(profile)

    result = None

    for model in (
        "gpt-4o-transcribe",
        "gpt-4o-mini-transcribe",
        "whisper-1"
    ):

        buf = io.BytesIO(data)

        buf.name = audio.filename or "audio.wav"

        try:

            result = await asyncio.wait_for(
                llm.transcribe(
                    buf,
                    model=model,
                    language="fr",
                    prompt=prompt
                ),
                timeout=8
            )

            break

        except Exception as e:

            logger.error(
                "Transcription échouée avec %s : %s",
                model,
                e
            )

    if result is None:

        raise HTTPException(
            status_code=502,
            detail="Transcription échouée"
        )

    text = result.strip()

    text = text.replace(prompt, "")
    text = text.replace(STT_MARKER, "").strip()

    logger.info(
        "Transcription (%d bytes) : %r",
        len(data),
        text[:200]
    )

    if not text or any(
        h in text.lower()
        for h in HALLUCINATIONS
    ):

        text = ""

    return {
        "text": text
    }


# ============================================================
# CONTEXT BUILDER
# ============================================================

def build_extra_context(context: List[str]) -> str:

    if not context:
        return ""

    cleaned = []

    for item in context:

        if not isinstance(item, str):
            continue

        item = item.strip()

        if item:
            cleaned.append(item[:5000])

    if not cleaned:
        return ""

    return (
        "\n\nINFORMATIONS COMPLÉMENTAIRES TRANSMISES "
        "POUR CETTE QUESTION :\n"
        + "\n".join(cleaned)
        + "\n\nUtilise ces informations si elles sont pertinentes."
    )


def build_screen_instruction(has_screenshot: bool) -> str:

    if not has_screenshot:
        return ""

    return """

Une capture de l'écran partagé est jointe.

Si la question porte sur ce qui est affiché
(exercice, test, QCM, code, schéma, question écrite,
slide ou document), appuie-toi directement sur l'image.

Donne directement la réponse avec une courte justification.

Ne décris jamais une action future.

Ne dis pas :
- Je vais regarder.
- Je vais faire défiler.
- Je vais analyser l'image.

Si une partie est coupée, réponds au mieux avec
les informations réellement visibles.

Si la capture n'est pas pertinente pour la question,
ignore-la.
"""


# ============================================================
# ANSWER GENERATION
# ============================================================

@api.post("/answer")
async def answer(req: AnswerRequest):

    question = req.question.strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="Question vide"
        )

    profile, session_start = await asyncio.gather(
        get_profile_doc(),
        get_session_start()
    )

    brief = await get_brief(profile)

    since = max(
        (
            datetime.now(timezone.utc)
            - timedelta(hours=3)
        ).isoformat(),
        session_start
    )

    revise = (
        req.mode in REVISE_MODES
        and bool(req.previous)
    )

    turns = await db.turns.find(
        {
            "created_at": {
                "$gte": since
            }
        }
    ).sort(
        "created_at",
        -1
    ).limit(
        MAX_TURNS
    ).to_list(MAX_TURNS)

    turns.reverse()

    pending = []

    # Évite de conserver deux fois un fragment de transcription.
    if (
        not revise
        and turns
        and question.startswith(turns[-1].get("heard", ""))
        and question != turns[-1].get("heard")
    ):

        previous_turn = turns.pop()

        pending.append(
            db.turns.delete_one(
                {
                    "_id": previous_turn["_id"]
                }
            )
        )

    transcript = format_transcript(turns)

    extra_context = build_extra_context(req.context)

    screen_note = build_screen_instruction(
        bool(req.screenshot)
    )

    # --------------------------------------------------------
    # PROMPT NORMAL
    # --------------------------------------------------------

    prompt = f"""
DÉROULÉ DE L'ENTRETIEN JUSQU'ICI :

{transcript}

{extra_context}

Le recruteur dit maintenant :

« {question} »

{screen_note}

CONSIGNES :

1. Relis attentivement tout l'entretien.

2. Si la phrase complète une question ou une situation
commencée précédemment, réponds à l'ensemble.

3. Identifie précisément ce que le recruteur cherche à savoir.

4. Utilise le CV, les notes, l'offre, les documents,
les réponses précédentes et les informations disponibles.

5. Si une information manque, applique impérativement
la politique de réponse sans blocage.

6. Ne fabrique pas de chiffres ou de faits personnels.

7. Ne réponds pas par une explication sur le manque
d'informations.

8. Produis une réponse naturelle, directement prononçable.

CE QUE JE DIS À VOIX HAUTE :
"""

    # --------------------------------------------------------
    # MODE RÉVISION
    # --------------------------------------------------------

    if revise:

        revision_instruction = REVISE_MODES[req.mode]

        prompt = f"""
DÉROULÉ DE L'ENTRETIEN :

{transcript}

Question du recruteur :

« {question} »

Ma réponse actuelle :

« {req.previous} »

{extra_context}

INSTRUCTION DE RÉVISION :

{revision_instruction}

Améliore la réponse pour qu'elle soit naturelle,
claire, crédible et facile à prononcer.

Conserve les informations exactes.

Ne rajoute pas de faits personnels non vérifiés.

Si une information manque, reformule intelligemment
sans bloquer la réponse.

Nouvelle version, à dire à voix haute :
"""

    # --------------------------------------------------------
    # SAUVEGARDE DE LA QUESTION
    # --------------------------------------------------------

    turn_id = None

    if req.save and not revise:

        turn_id = ObjectId()

        pending.append(
            db.turns.insert_one(
                {
                    "_id": turn_id,
                    "heard": question,
                    "answer": None,
                    "created_at": datetime.now(
                        timezone.utc
                    ).isoformat()
                }
            )
        )

    writes = asyncio.gather(*pending)

    # --------------------------------------------------------
    # MODÈLE
    # --------------------------------------------------------

    model = (
        profile.model
        if profile.model in MODELS
        else "gpt-5.6-terra"
    )

    images = (
        req.screenshot.split(",")[-1]
        if req.screenshot
        else None
    )

    current_system_prompt = system_prompt(
        profile,
        brief
    )

    def stream(img):

        return llm.stream_answer(
            MODELS[model],
            model,
            current_system_prompt,
            prompt,
            img
        )

    # --------------------------------------------------------
    # STREAMING
    # --------------------------------------------------------

    async def gen():

        full = ""

        LIVE.update(
            question=question,
            answer="",
            streaming=True,
            updated=datetime.now(
                timezone.utc
            ).isoformat()
        )

        try:

            attempts = (
                [images, None]
                if images
                else [None]
            )

            for attempt, imgs in enumerate(attempts):

                try:

                    async for content in stream(imgs):

                        delta = content.replace("`", "")
                        delta = delta.replace("**", "")

                        full += delta

                        LIVE["answer"] = full

                        yield (
                            "data: "
                            + json.dumps(
                                {
                                    "delta": delta
                                },
                                ensure_ascii=False
                            )
                            + "\n\n"
                        )

                    break

                except Exception as e:

                    logger.error(
                        "Génération échouée (tentative %d) : %s",
                        attempt + 1,
                        e
                    )

                    if isinstance(e, llm.BudgetError):

                        yield (
                            "data: "
                            + json.dumps(
                                {
                                    "error": "BUDGET"
                                }
                            )
                            + "\n\n"
                        )

                        return

                    if full or attempt == len(attempts) - 1:

                        yield (
                            "data: "
                            + json.dumps(
                                {
                                    "error": "Génération échouée"
                                },
                                ensure_ascii=False
                            )
                            + "\n\n"
                        )

                        return

        finally:

            LIVE.update(
                streaming=False,
                updated=datetime.now(
                    timezone.utc
                ).isoformat()
            )

        # Attend les écritures MongoDB.
        await writes

        final = full.strip()

        # ----------------------------------------------------
        # SAUVEGARDE DE LA RÉPONSE
        # ----------------------------------------------------

        if final not in ("—", "-"):

            if turn_id is not None:

                await db.turns.update_one(
                    {
                        "_id": turn_id
                    },
                    {
                        "$set": {
                            "answer": final
                        }
                    }
                )

            elif revise and req.save:

                last = await db.turns.find_one(
                    {
                        "heard": question
                    },
                    sort=[
                        ("created_at", -1)
                    ]
                )

                if last:

                    await db.turns.update_one(
                        {
                            "_id": last["_id"]
                        },
                        {
                            "$set": {
                                "answer": final
                            }
                        }
                    )

        # ----------------------------------------------------
        # HISTORIQUE
        # ----------------------------------------------------

        if req.save and final and final not in ("—", "-"):

            latest = None

            if revise:

                latest = await db.exchanges.find_one(
                    {
                        "question": question
                    },
                    sort=[
                        ("created_at", -1)
                    ]
                )

            if latest:

                await db.exchanges.update_one(
                    {
                        "_id": latest["_id"]
                    },
                    {
                        "$set": {
                            "answer": final
                        }
                    }
                )

            else:

                exchange = Exchange(
                    question=question,
                    answer=final
                )

                await db.exchanges.insert_one(
                    exchange.model_dump()
                )

        yield (
            "data: "
            + json.dumps(
                {
                    "done": True
                }
            )
            + "\n\n"
        )

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


# ============================================================
# LIVE STATUS
# ============================================================

@api.get("/live")
async def live():

    return LIVE


@api.post("/screen/request")
async def request_screen_answer():

    LIVE["screen_request"] = datetime.now(
        timezone.utc
    ).isoformat()

    return {
        "screen_request": LIVE["screen_request"]
    }


# ============================================================
# NEW SESSION
# ============================================================

@api.post("/session/new")
async def new_session():

    return {
        "started_at": await start_session()
    }


# ============================================================
# EXPORT HISTORY
# ============================================================

@api.get("/exchanges/export")
async def export_exchanges(
    format: str = Query(
        "txt",
        pattern="^(txt|docx)$"
    )
):

    docs = await db.exchanges.find(
        {},
        {
            "_id": 0
        }
    ).sort(
        "created_at",
        1
    ).to_list(5000)

    stamp = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")

    if format == "docx":

        from docx import Document as DocxDocument

        document = DocxDocument()

        document.add_heading(
            "Historique de l'entretien",
            0
        )

        for exchange in docs:

            document.add_paragraph(
                exchange["created_at"][:16].replace("T", " "),
                style="Caption"
            )

            document.add_paragraph().add_run(
                f"Recruteur : {exchange['question']}"
            ).bold = True

            document.add_paragraph(
                f"Réponse : {exchange['answer']}"
            )

        buf = io.BytesIO()

        document.save(buf)

        return Response(
            buf.getvalue(),
            headers={
                "Content-Disposition":
                f'attachment; filename="entretien-{stamp}.docx"'
            },
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )
        )

    lines = [
        (
            f"[{e['created_at'][:16].replace('T', ' ')}]\n"
            f"Recruteur : {e['question']}\n"
            f"Réponse : {e['answer']}\n"
        )
        for e in docs
    ]

    return Response(
        "\n".join(lines) or "Aucun échange.",
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition":
            f'attachment; filename="entretien-{stamp}.txt"'
        }
    )


# ============================================================
# EXCHANGES
# ============================================================

@api.get("/exchanges", response_model=List[Exchange])
async def list_exchanges(
    limit: int = Query(
        50,
        ge=1,
        le=200
    )
):

    docs = await db.exchanges.find(
        {},
        {
            "_id": 0
        }
    ).sort(
        "created_at",
        -1
    ).limit(
        limit
    ).to_list(limit)

    return [
        Exchange(**doc)
        for doc in docs
    ]


@api.delete("/exchanges")
async def clear_exchanges():

    await db.exchanges.delete_many({})
    await db.turns.delete_many({})

    return {
        "ok": True
    }


# ============================================================
# MIDDLEWARE
# ============================================================

app.include_router(api)

origins = [
    origin.strip()
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "*"
    ).split(",")
    if origin.strip()
]

# CORS : les cookies/credentials ne sont pas compatibles
# avec un wildcard d'origine.
allow_credentials = "*" not in origins

app.add_middleware(
    CORSMiddleware,
    allow_credentials=allow_credentials,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ============================================================
# STARTUP / SHUTDOWN
# ============================================================

@app.on_event("startup")
async def startup():

    app.state.index_task = asyncio.create_task(
        ensure_indexes()
    )


@app.on_event("shutdown")
async def shutdown():

    task = getattr(
        app.state,
        "index_task",
        None
    )

    if task:

        task.cancel()

        with suppress(asyncio.CancelledError):
            await task

    client.close()
