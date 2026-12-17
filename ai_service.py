import json
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pypdf import PdfReader
from google import genai

load_dotenv()


def get_gemini_keys() -> List[str]:
    raw = os.getenv("GEMINI_KEYS", "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def extract_pdf_text(pdf_path: Path, max_chars: int = 12000) -> str:
    reader = PdfReader(str(pdf_path))
    chunks = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            chunks.append(text.strip())
        if sum(len(c) for c in chunks) >= max_chars:
            break
    return "\n\n".join(chunks)[:max_chars]


def generate_quiz_from_pdf(pdf_path: Path, num_questions: int = 4) -> List[dict]:
    keys = get_gemini_keys()
    if not keys:
        raise ValueError("Aucune clé GEMINI_KEYS trouvée dans le fichier .env")

    text = extract_pdf_text(pdf_path)
    if not text:
        raise ValueError("Impossible d'extraire du texte depuis ce PDF.")

    prompt = f"""
Tu es un professeur à Klima School. À partir du texte de cours ci-dessous, génère exactement {num_questions} questions de QCM en français.
Réponds UNIQUEMENT avec un tableau JSON valide, sans texte autour ni balises markdown, au format :
[
  {{
    "id": "ai_q1",
    "question": "Question claire et précise ?",
    "options": ["Option A", "Option B", "Option C"],
    "correct": 0
  }}
]
(Note : "correct" est l'index 0, 1 ou 2 de la bonne réponse.)

TEXTE DU COURS :
{text}
"""

    last_error = None
    for idx, api_key in enumerate(keys):
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            raw = (response.text or "").strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            questions = json.loads(raw.strip())
            if isinstance(questions, list) and len(questions) > 0:
                return questions
        except Exception as e:
            print(f"[Gemini] Clé #{idx + 1} indisponible ({e}), passage à la suivante...")
            last_error = e

    raise RuntimeError(f"Toutes les clés Gemini ont échoué. Dernière erreur : {last_error}")