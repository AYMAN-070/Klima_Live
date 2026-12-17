import json
import random
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import ai_service
import database as db

app = FastAPI(title="Klima Live - Pédagogie Adaptative")

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# Initialise la base SQLite au démarrage
db.init_db()

# Thèmes du PDF fourni (Finance Durable – Article 29 LEC)
SLIDE_TOPICS = {
    1: "Introduction – Finance Durable",
    2: "Article 29 LEC – Présentation",
    3: "Rappel du cours précédent (UE & Accord de Paris)",
    4: "Cadre légal, seuil 500M€ & principe Comply or Explain",
    5: "Les 9 points obligatoires du rapport Article 29 LEC",
    6: "Point 1° : Démarche générale ESG",
    7: "Point 2° : Moyens internes déployés",
    8: "Point 3° : Gouvernance & rémunération (SFDR)",
    9: "Point 4° : Stratégie d'engagement & vote",
    10: "Point 5° : Taxonomie UE & combustibles fossiles",
    11: "Point 6° : Alignement Accord de Paris",
    14: "Point 7° : Stratégie biodiversité",
    15: "Point 8° : Gestion des risques climatiques & biodiversité",
    18: "Étude Ethifinance – Reporting biodiversité",
    22: "Étude Ethifinance – Scénarios climatiques",
    23: "TD comparatif : Louvre Banque Privée vs H2O AM",
}

QUIZ_BANK = [
    {
        "id": "q1",
        "question": "Quel principe permet à une entité de ne pas se conformer totalement à l'Art. 29 LEC si elle justifie pourquoi ?",
        "options": ["Comply or explain", "Zero tolerance", "First come, first served"],
        "correct": 0,
    },
    {
        "id": "q2",
        "question": "À partir de quel seuil d'encours un fonds d'investissement doit-il publier un rapport dédié ?",
        "options": ["50 millions €", "500 millions €", "5 milliards €"],
        "correct": 1,
    },
    {
        "id": "q3",
        "question": "Selon Ethifinance (slide 22), quelle part des établissements n'utilise PAS de scénario climatique ?",
        "options": ["25%", "50%", "75%"],
        "correct": 2,
    },
    {
        "id": "q4",
        "question": "Dans le TD final, quel point différencie Louvre Banque Privée de H2O AM ?",
        "options": [
            "Des objectifs chiffrés climat/biodiversité plus détaillés",
            "L'absence totale de rapport",
            "L'utilisation exclusive d'Excel",
        ],
        "correct": 0,
    },
]

state = {
    "pdf_url": None,
    "pdf_name": "Finance durable – Article 29 LEC",
    "current_page": 1,
    "total_pages": 25,
    "sync_enabled": True,
    "students": {},
    "questions": db.load_questions(),       # Chargé depuis SQLite
    "page_stats": db.load_page_stats(),     # Chargé depuis SQLite
    "active_quiz": None,
    "quiz_answers": {},
}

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
        await ws.send_json({"type": "state", "data": get_public_state(include_answers=True)})

    async def connect_student(self, ws: WebSocket, student_id: str) -> None:
        await ws.accept()
        self.student_sockets[student_id] = ws
        if student_id not in state["students"]:
            state["students"][student_id] = {"status": "ok", "updated_at": time.time()}
        await ws.send_json({"type": "state", "data": get_public_state(include_answers=False)})
        await self.broadcast_state()

    def disconnect_prof(self, ws: WebSocket) -> None:
        if ws in self.prof_sockets:
            self.prof_sockets.remove(ws)

    def disconnect_student(self, student_id: str) -> None:
        self.student_sockets.pop(student_id, None)

    async def broadcast_state(self) -> None:
        prof_payload = {"type": "state", "data": get_public_state(include_answers=True)}
        student_payload = {"type": "state", "data": get_public_state(include_answers=False)}

        for ws in list(self.prof_sockets):
            try:
                await ws.send_json(prof_payload)
            except Exception:
                self.disconnect_prof(ws)
        for sid, ws in list(self.student_sockets.items()):
            try:
                await ws.send_json(student_payload)
            except Exception:
                self.disconnect_student(sid)


manager = ConnectionManager()


def compute_counts():
    counts = {"ok": 0, "flou": 0, "bloque": 0}
    for s in state["students"].values():
        counts[s.get("status", "ok")] += 1
    total = sum(counts.values())
    confusion_rate = round(((counts["flou"] + counts["bloque"]) / total) * 100) if total else 0
    return counts, total, confusion_rate


def record_page_stats():
    counts, total, _ = compute_counts()
    if total > 0:
        state["page_stats"][state["current_page"]] = dict(counts)
        db.save_page_stat(state["current_page"], counts)


def get_heatmap():
    items = []
    for page, c in state["page_stats"].items():
        total = c["ok"] + c["flou"] + c["bloque"]
        if total == 0:
            continue
        conf = round(((c["flou"] + c["bloque"]) / total) * 100)
        items.append({
            "page": page,
            "topic": SLIDE_TOPICS.get(page, f"Slide {page}"),
            "confusion_rate": conf,
            "ok": c["ok"],
            "flou": c["flou"],
            "bloque": c["bloque"],
        })
    return sorted(items, key=lambda x: -x["confusion_rate"])


def get_ai_recommendation(confusion_rate: int, page: int) -> Optional[dict]:
    topic = SLIDE_TOPICS.get(page, f"la slide {page}")
    if confusion_rate >= 40:
        return {
            "level": "critical",
            "title": f"Zone de blocage sur « {topic} »",
            "message": f"{confusion_rate}% de la classe est en difficulté. Suggestion : reformulez avec un exemple concret puis lancez un Quiz Flash.",
        }
    if confusion_rate >= 25:
        return {
            "level": "warning",
            "title": f"Ralentissement conseillé sur « {topic} »",
            "message": f"{confusion_rate}% des étudiants trouvent le rythme rapide. Prenez 1 min pour clarifier le point clé.",
        }
    return None


def get_public_state(include_answers: bool = False):
    counts, total, confusion_rate = compute_counts()
    quiz_results = []
    if state["active_quiz"]:
        num_opts = len(state["active_quiz"]["options"])
        quiz_results = [0] * num_opts
        for ans in state["quiz_answers"].values():
            if 0 <= ans < num_opts:
                quiz_results[ans] += 1

    sorted_questions = sorted(state["questions"], key=lambda q: (q["answered"], -q["upvotes"]))

    # Retire la clé "correct" pour les étudiants
    active_quiz = state["active_quiz"]
    if active_quiz and not include_answers:
        active_quiz = {k: v for k, v in active_quiz.items() if k != "correct"}

    quiz_bank = QUIZ_BANK if include_answers else [
        {k: v for k, v in q.items() if k != "correct"} for q in QUIZ_BANK
    ]

    return {
        "pdf_url": state["pdf_url"],
        "pdf_name": state["pdf_name"],
        "current_page": state["current_page"],
        "current_topic": SLIDE_TOPICS.get(state["current_page"], f"Slide {state['current_page']}"),
        "total_pages": state["total_pages"],
        "sync_enabled": state["sync_enabled"],
        "counts": counts,
        "total_students": total,
        "confusion_rate": confusion_rate,
        "recommendation": get_ai_recommendation(confusion_rate, state["current_page"]),
        "heatmap": get_heatmap(),
        "questions": sorted_questions,
        "active_quiz": active_quiz,
        "quiz_results": quiz_results,
        "quiz_total_answers": len(state["quiz_answers"]),
        "quiz_bank": quiz_bank,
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
    dest.write_bytes(await file.read())
    state["pdf_url"] = f"/uploads/{safe_name}"
    state["pdf_name"] = file.filename
    state["current_page"] = 1
    await manager.broadcast_state()
    return {"ok": True, "pdf_url": state["pdf_url"], "pdf_name": state["pdf_name"]}


@app.get("/api/summary")
async def get_summary():
    heatmap = get_heatmap()
    top_issues = heatmap[:3]
    top_questions = sorted(state["questions"], key=lambda q: -q["upvotes"])[:5]

    lines = [
        f"# Synthèse de séance – {state['pdf_name']}",
        "",
        "## Points chauds détectés (à revoir au prochain cours)",
    ]
    if top_issues:
        for h in top_issues:
            lines.append(
                f"- **Page {h['page']} ({h['topic']})** : {h['confusion_rate']}% de confusion "
                f"({h['bloque']} bloqué(s), {h['flou']} flou(s))"
            )
    else:
        lines.append("- Aucune zone de blocage majeure enregistrée.")

    lines.append("")
    lines.append("## Questions les plus votées par la classe")
    if top_questions:
        for q in top_questions:
            lines.append(f"- [Slide {q['page']}] {q['text']} ({q['upvotes']} votes)")
    else:
        lines.append("- Aucune question posée.")

    return {"markdown": "\n".join(lines)}


@app.post("/api/generate-quiz")
async def api_generate_quiz():
    if not state["pdf_url"]:
        return JSONResponse({"error": "Aucun PDF chargé."}, status_code=400)

    pdf_filename = Path(state["pdf_url"]).name
    pdf_path = UPLOAD_DIR / pdf_filename
    if not pdf_path.exists():
        return JSONResponse({"error": "Fichier PDF introuvable sur le serveur."}, status_code=404)

    try:
        new_questions = ai_service.generate_quiz_from_pdf(pdf_path, num_questions=4)
        global QUIZ_BANK
        QUIZ_BANK = new_questions
        await manager.broadcast_state()
        return {"ok": True, "count": len(new_questions)}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.websocket("/ws/prof")
async def ws_prof(websocket: WebSocket):
    await manager.connect_prof(websocket)
    try:
        while True:
            msg = json.loads(await websocket.receive_text())
            action = msg.get("action")

            if action == "set_page":
                state["current_page"] = max(1, int(msg.get("page", 1)))
                await manager.broadcast_state()
            elif action == "toggle_sync":
                state["sync_enabled"] = not state["sync_enabled"]
                await manager.broadcast_state()
            elif action == "launch_quiz":
                quiz = next((q for q in QUIZ_BANK if q["id"] == msg.get("quiz_id")), None)
                if quiz:
                    state["active_quiz"] = quiz
                    state["quiz_answers"] = {}
                    await manager.broadcast_state()
            elif action == "close_quiz":
                state["active_quiz"] = None
                state["quiz_answers"] = {}
                await manager.broadcast_state()
            elif action == "mark_answered":
                for q in state["questions"]:
                    if q["id"] == msg.get("question_id"):
                        q["answered"] = not q["answered"]
                        db.save_question(q)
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
                state["page_stats"] = {}
                state["quiz_answers"] = {}
                db.clear_all()
                await manager.broadcast_state()
    except WebSocketDisconnect:
        manager.disconnect_prof(websocket)


@app.websocket("/ws/student/{student_id}")
async def ws_student(websocket: WebSocket, student_id: str):
    await manager.connect_student(websocket, student_id)
    try:
        while True:
            msg = json.loads(await websocket.receive_text())
            action = msg.get("action")

            if action == "feedback":
                st = msg.get("status")
                if st in ("ok", "flou", "bloque"):
                    state["students"][student_id] = {"status": st, "updated_at": time.time()}
                    record_page_stats()
                    await manager.broadcast_state()
            elif action == "ask":
                text = (msg.get("text") or "").strip()
                if text:
                    q = {
                        "id": uuid.uuid4().hex[:8],
                        "text": text[:240],
                        "page": state["current_page"],
                        "upvotes": 1,
                        "answered": False,
                        "time": time.strftime("%H:%M"),
                    }
                    state["questions"].append(q)
                    db.save_question(q)
                    await manager.broadcast_state()
            elif action == "upvote":
                for q in state["questions"]:
                    if q["id"] == msg.get("question_id"):
                        q["upvotes"] += 1
                        db.save_question(q)
                        break
                await manager.broadcast_state()
            elif action == "answer_quiz" and state["active_quiz"]:
                opt = int(msg.get("option", -1))
                if 0 <= opt < len(state["active_quiz"]["options"]):
                    state["quiz_answers"][student_id] = opt
                    await manager.broadcast_state()
    except WebSocketDisconnect:
        manager.disconnect_student(student_id)


async def run_simulation():
    for i in range(1, 26):
        sid = f"sim_{i}"
        state["students"][sid] = {
            "status": random.choices(["ok", "flou", "bloque"], weights=[45, 35, 20])[0],
            "updated_at": time.time(),
        }
        if state["active_quiz"]:
            state["quiz_answers"][sid] = random.choices([0, 1, 2], weights=[60, 25, 15])[0]

    record_page_stats()
    for pg, stats in [(4, {"ok": 12, "flou": 8, "bloque": 5}), (18, {"ok": 9, "flou": 9, "bloque": 7})]:
        if pg not in state["page_stats"]:
            state["page_stats"][pg] = stats
            db.save_page_stat(pg, stats)

    if len(state["questions"]) < 3:
        for txt, pg, up in [
            ("Quelle est la différence entre l'Article 29 LEC et la SFDR ?", 4, 11),
            ("Le reporting biodiversité est-il déjà obligatoire ?", 18, 8),
            ("Pouvez-vous redonner un exemple concret de risque de transition ?", 15, 6),
        ]:
            q = {
                "id": uuid.uuid4().hex[:8],
                "text": txt,
                "page": pg,
                "upvotes": up,
                "answered": False,
                "time": time.strftime("%H:%M"),
            }
            state["questions"].append(q)
            db.save_question(q)
    await manager.broadcast_state()