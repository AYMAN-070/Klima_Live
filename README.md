# Klima Live — Real-Time Adaptive Classroom

A lightweight web application prototype built for **Klima School** that enables teachers to monitor student comprehension in real time while presenting a PDF course (*Finance Durable – Article 29 LEC*), without interrupting the lecture.

## Key Features

* **Two distinct interfaces synced in real time (WebSockets):**
  * **Teacher Cockpit (`/prof`)**: synchronized PDF navigation, live comprehension meter (*Understood / Too fast / Stuck*), automated pedagogical alerts, **clickable slide difficulty heatmap** to jump back to tricky concepts, one-click flash quizzes, anonymous Q&A management, and a **post-class Markdown summary**.
  * **Student View (`/etudiant`)**: automatic slide synchronization, 100% anonymous 1-click feedback, anonymous Q&A with upvoting, and live quiz participation.
* **Dynamic PDF Upload**: teachers can upload any course PDF directly from the UI (the *Article 29 LEC* deck is preconfigured by default).
* **Built-in Demo Mode**: a **"Simuler 25 étudiants"** button generates realistic classroom interactions, heatmap data, and questions in one click.

## Tech Stack & Architecture

* **Backend:** Python, **FastAPI**, **WebSockets** (single-file in-memory state, fast and zero external DB setup).
* **Frontend:** HTML, **Tailwind CSS** (CDN), Vanilla JavaScript (no build step required, easy to run locally).
* **PDF Viewer:** Native browser `<iframe>` with dynamic page syncing (`#page=X`).

## Local Setup

1. **Clone the repository and install dependencies:**
   ```bash
   git clone <REPO_URL>
   cd Klima_Live
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt