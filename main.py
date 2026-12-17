# **************************************************************************** #
#                                                                              #
#                                                         :::      ::::::::    #
#    main.py                                            :+:      :+:    :+:    #
#                                                     +:+ +:+         +:+      #
#    By: ayhammou <ayhammou@student.42lyon.fr>      +#+  +:+       +#+         #
#                                                 +#+#+#+#+#+   +#+            #
#    Created: 2026/12/17 19:24:12 by ayhammou          #+#    #+#              #
#    Updated: 2026/12/17 19:24:23 by ayhammou         ###   ########.fr        #
#                                                                              #
# **************************************************************************** #

import asyncio
import json
import random
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Klima Pulse - Pédagogie Adaptative")

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# ---------------------------------------------------------------------------
# État global en mémoire (idéal pour un prototype rapide et zéro config)
# ---------------------------------------------------------------------------
QUIZ_BANK = [
    {
        "id": "q1",
        "question": "Quel est l'objectif principal de l'Article 29 de la Loi Énergie-Climat (LEC) ?",
        "options": [
            "Imposer un reporting extra-financier climat & biodiversité aux investisseurs",
            "Supprimer les taxes sur les énergies fossiles",
            "Remplacer le bilan comptable des entreprises",
        ],
        "correct": 0,
    },
    {
        "id": "q2",
        "question": "Quelle est la différence clé entre risque physique et risque de transition ?",
        "options": [
            "Le risque physique vient du climat (inondations), la transition vient des lois/marchés",
            "Il n'y a aucune différence",
            "Le risque de transition ne concerne que l'agriculture",
        ],
        "correct": 0,
    },
    {
        "id": "q3",
        "question": "À partir de quel seuil d'encours sous gestion l'obligation complète s'applique-t-elle ?",
        "options": [
            "50 millions d'euros",
            "500 millions d'euros",
            "5 milliards d'euros",
        ],
        "correct": 1,
    },
]

state = {
    "pdf_url": None,
    "pdf_name": "Finance durable – Article 29 LEC (Mode Démo)",
    "current_page": 1,
    "total_pages": 6,
    "sync_enabled": True,
    # student_id -> {"status": "ok"|"flou"|"bloque", "updated_at": float, "name": str}
    "students": {},
    # list of {"id": str, "text": str, "page": int, "upvotes": int, "answered": bool, "time": str}
    "questions": [],
    # historique par page : page -> {"ok": n, "flou": n, "bloque": n}
    "page_stats": {},
    "active_quiz": None,
    # student_id -> option_index
    "quiz_answers": {},
}

# Vérifie si un PDF existe déjà dans uploads/
existing_pdfs = list(UPLOAD_DIR.glob("*.pdf"))
if existing_pdfs:
    state["pdf_url"] = f"/uploads/{existing_pdfs[0].name}"
    state["pdf_name"] = existing_pdfs[0].name


class ConnectionManager:
    def __init__(self) -> None:
        self.prof_sockets: List[WebSocket] = []
        self.student_sockets: Dict[str, WebSocket] = {}

    async def connect_prof(self, ws: WebSocket) -> None:
        await ws.accept()
        self.prof_sockets.append(ws)
        await ws.send_json({"type": "state", "data": get_public_state()})

    async def connect_student(self, ws: WebSocket, student_id: str) -> None:
        await ws.accept()
        self.student_sockets[student_id] = ws
        if student_id not in state["students"]:
            state["students"][student_id] = {
                "status": "ok",
                "updated_at": time.time(),
                "name": f"Étudiant {len(state['students']) + 1}",
            }
        await ws.send_json({"type": "state", "data": get_public_state()})
        await self.broadcast_state()

    def disconnect_prof(self, ws: WebSocket) -> None:
        if ws in self.prof_sockets:
            self.prof_sockets.remove(ws)

    def disconnect_student(self, student_id: str) -> None:
        self.student_sockets.pop(student_id, None)

    async def broadcast_state(self) -> None:
        payload = {"type": "state", "data": get_public_state()}
        dead_profs = []
        for ws in self.prof_sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead_profs.append(ws)
        for ws in dead_profs:
            self.disconnect_prof(ws)

        dead_students = []
        for sid, ws in self.student_sockets.items():
            try:
                await ws.send_json(payload)
            except Exception:
                dead_students.append(sid)
        for sid in dead_students:
            self.disconnect_student(sid)


manager = ConnectionManager()


def compute_counts():
    counts = {"ok": 0, "flou": 0, "bloque": 0}
    for s in state["students"].values():
        st = s.get("status", "ok")
        if st in counts:
            counts[st] += 1
    total = sum(counts.values())
    confusion_rate = round(((counts["flou"] + counts["bloque"]) / total) * 100) if total else 0
    return counts, total, confusion_rate


def get_ai_recommendation(confusion_rate: int, page: int) -> Optional[dict]:
    if confusion_rate >= 40:
        return {
            "level": "critical",
            "title": f"Zone de blocage détectée (page {page})",
            "message": (
                f"{confusion_rate}% de la classe indique une difficulté. "
                "Suggestion : faites une pause de 2 min, donnez un exemple concret "
                "(ex. un fonds d'investissement face aux inondations) puis lancez le Quiz Flash."
            ),
        }
    if confusion_rate >= 25:
        return {
            "level": "warning",
            "title": f"Ralentissement conseillé (page {page})",
            "message": (
                f"{confusion_rate}% des étudiants trouvent le rythme rapide. "
                "Suggestion : reformulez le point clé avant de passer à la suite."
            ),
        }
    return None


def get_public_state():
    counts, total, confusion_rate = compute_counts()
    quiz_results = []
    if state["active_quiz"]:
        num_opts = len(state["active_quiz"]["options"])
        quiz_results = [0] * num_opts
        for ans in state["quiz_answers"].values():
            if 0 <= ans < num_opts:
                quiz_results[ans] += 1

    sorted_questions = sorted(
        state["questions"],
        key=lambda q: (q["answered"], -q["upvotes"]),
    )

    return {
        "pdf_url": state["pdf_url"],
        "pdf_name": state["pdf_name"],
        "current_page": state["current_page"],
        "total_pages": state["total_pages"],
        "sync_enabled": state["sync_enabled"],
        "counts": counts,
        "total_students": total,
        "confusion_rate": confusion_rate,
        "recommendation": get_ai_recommendation(confusion_rate, state["current_page"]),
        "questions": sorted_questions,
        "active_quiz": state["active_quiz"],
        "quiz_results": quiz_results,
        "quiz_total_answers": len(state["quiz_answers"]),
        "quiz_bank": QUIZ_BANK,
    }


@app.get("/")
async def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/prof")
async def prof_page():
    return FileResponse(STATIC_DIR / "prof.html")


@app.get("/etudiant")
async def student_page():
    return FileResponse(STATIC_DIR / "etudiant.html")


@app.post("/api/upload-pdf")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse({"error": "Le fichier doit être un PDF."}, status_code=400)
    safe_name = f"cours_{uuid.uuid4().hex[:6]}.pdf"
    dest = UPLOAD_DIR / safe_name
    content = await file.read()
    dest.write_bytes(content)

    state["pdf_url"] = f"/uploads/{safe_name}"
    state["pdf_name"] = file.filename
    state["current_page"] = 1
    await manager.broadcast_state()
    return {"ok": True, "pdf_url": state["pdf_url"], "pdf_name": state["pdf_name"]}


@app.websocket("/ws/prof")
async def ws_prof(websocket: WebSocket):
    await manager.connect_prof(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            action = msg.get("action")

            if action == "set_page":
                page = int(msg.get("page", 1))
                state["current_page"] = max(1, page)
                await manager.broadcast_state()

            elif action == "set_total_pages":
                state["total_pages"] = max(1, int(msg.get("total_pages", 1)))
                await manager.broadcast_state()

            elif action == "toggle_sync":
                state["sync_enabled"] = not state["sync_enabled"]
                await manager.broadcast_state()

            elif action == "launch_quiz":
                qid = msg.get("quiz_id")
                quiz = next((q for q in QUIZ_BANK if q["id"] == qid), None)
                if quiz:
                    state["active_quiz"] = quiz
                    state["quiz_answers"] = {}
                    await manager.broadcast_state()

            elif action == "close_quiz":
                state["active_quiz"] = None
                state["quiz_answers"] = {}
                await manager.broadcast_state()

            elif action == "mark_answered":
                qid = msg.get("question_id")
                for q in state["questions"]:
                    if q["id"] == qid:
                        q["answered"] = not q["answered"]
                        break
                await manager.broadcast_state()

            elif action == "reset_feedback":
                for s in state["students"].values():
                    s["status"] = "ok"
                await manager.broadcast_state()

            elif action == "simulate_class":
                await run_simulation()

            elif action == "clear_simulation":
                state["students"] = {
                    sid: state["students"][sid]
                    for sid in manager.student_sockets
                    if sid in state["students"]
                }
                state["questions"] = []
                state["quiz_answers"] = {}
                await manager.broadcast_state()

    except WebSocketDisconnect:
        manager.disconnect_prof(websocket)


@app.websocket("/ws/student/{student_id}")
async def ws_student(websocket: WebSocket, student_id: str):
    await manager.connect_student(websocket, student_id)
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            action = msg.get("action")

            if action == "feedback":
                st = msg.get("status")
                if st in ("ok", "flou", "bloque"):
                    state["students"][student_id] = {
                        "status": st,
                        "updated_at": time.time(),
                        "name": state["students"].get(student_id, {}).get("name", "Étudiant"),
                    }
                    await manager.broadcast_state()

            elif action == "ask":
                text = (msg.get("text") or "").strip()
                if text:
                    state["questions"].append(
                        {
                            "id": uuid.uuid4().hex[:8],
                            "text": text[:240],
                            "page": state["current_page"],
                            "upvotes": 1,
                            "answered": False,
                            "time": time.strftime("%H:%M"),
                        }
                    )
                    await manager.broadcast_state()

            elif action == "upvote":
                qid = msg.get("question_id")
                for q in state["questions"]:
                    if q["id"] == qid:
                        q["upvotes"] += 1
                        break
                await manager.broadcast_state()

            elif action == "answer_quiz":
                if state["active_quiz"]:
                    opt = int(msg.get("option", -1))
                    if 0 <= opt < len(state["active_quiz"]["options"]):
                        state["quiz_answers"][student_id] = opt
                        await manager.broadcast_state()

    except WebSocketDisconnect:
        manager.disconnect_student(student_id)


async def run_simulation():
    """Simule une classe de 25 étudiants réalistes pour la démo."""
    sample_questions = [
        "Quelle est la différence entre l'Article 29 LEC et la SFDR européenne ?",
        "Est-ce que le reporting biodiversité est déjà obligatoire dès la première année ?",
        "Pouvez-vous redonner un exemple concret de risque de transition ?",
    ]
    for i in range(1, 26):
        sid = f"sim_{i}"
        status = random.choices(["ok", "flou", "bloque"], weights=[45, 35, 20])[0]
        state["students"][sid] = {
            "status": status,
            "updated_at": time.time(),
            "name": f"Étudiant Démo {i}",
        }
        if state["active_quiz"]:
            opt = random.choices([0, 1, 2], weights=[60, 25, 15])[0]
            state["quiz_answers"][sid] = opt

    if len(state["questions"]) < 3:
        for txt in sample_questions:
            state["questions"].append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "text": txt,
                    "page": state["current_page"],
                    "upvotes": random.randint(2, 11),
                    "answered": False,
                    "time": time.strftime("%H:%M"),
                }
            )
    await manager.broadcast_state()