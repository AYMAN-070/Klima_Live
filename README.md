# Klima Live - Cockpit de pédagogie adaptative en temps réel

**Klima Live** est une plateforme web temps réel conçue pour les cours de **Klima School** (démo préconfigurée sur le support *Finance Durable – Article 29 LEC*). Elle permet au professeur de piloter la compréhension de sa classe en direct, d'identifier les points de blocage sans interrompre le cours et de générer automatiquement des micro-quiz à partir de n'importe quel support PDF grâce à **Google Gemini**.

---

## ✨ Fonctionnalités clés

### 1. Génération automatique de quiz par IA (`ai_service.py`)
La fonctionnalité phare du projet : en un clic sur **« ✨ Générer IA »** dans le cockpit professeur, l'application analyse le PDF actuellement chargé et génère **4 questions de QCM en français** prêtes à être diffusées en direct aux étudiants.

* **Extraction intelligente du contenu** : lecture du texte du PDF via `pypdf` avec limitation de taille pour garantir des réponses rapides et économiques.
* **Haute disponibilité & résilience** :
  * **Rotation multi-clés API** (`GEMINI_KEYS` dans `.env`) : bascule automatiquement sur la clé suivante en cas de limite de quota (`429`) ou d'erreur.
  * **Fallback multi-modèles** : tente successivement `gemini-3.5-flash-lite`, `gemini-3.5-flash` et `gemini-3.0-flash` pour éviter toute panne liée à l'indisponibilité d'un modèle.
* **Sécurité & bonnes pratiques** : les clés API ne sont jamais versionnées (`.env` exclu via `.gitignore`, fichier `.env.example` fourni). Sans clé configurée, l'application reste 100 % fonctionnelle grâce à une banque de quiz de démonstration intégrée (*fallback*).

### 2. Synchronisation PDF temps réel (Prof ↔ Étudiants)
* Navigation synchronisée par **WebSockets** (`/ws/prof` et `/ws/student/{student_id}`).
* Les étudiants suivent automatiquement les slides du professeur, tout en gardant la liberté de feuilleter le support (`←` / `→`) puis de revenir sur la slide en cours en un clic.
* Rechargement forcé de la page dans le lecteur PDF (`?p=...#page=...`) pour une compatibilité fiable sur tous les navigateurs.

### 3. Thermomètre de compréhension & alertes automatiques
* Retours **100 % anonymes** côté étudiant : `✅ Compris`, `🟡 Flou / Vite`, `🆘 Bloqué`.
* Bandeau d'alerte pédagogique automatique côté professeur dès qu'un seuil de confusion est atteint.
* **Heatmap (Points chauds par slide)** : identifie les slides ayant généré le plus de blocages et permet d'y revenir en un clic.

### 4. Questions anonymes & upvotes
* Les étudiants posent leurs questions sans frein et peuvent voter (`▲`) pour faire remonter les plus urgentes.
* Le professeur peut suivre les questions en direct et les marquer comme traitées.

### 5. Persistance des données (SQLite)
* Les **questions anonymes** et les **statistiques par page (heatmap)** sont persistées localement dans **SQLite** et conservées après un redémarrage du serveur.
* L'état temps réel des sessions WebSocket (étudiants connectés, slide courante, quiz actif) est géré en mémoire pour une latence minimale.

### 6. Outils prêts pour la démo
* **QR Code intégré** : permet à une classe entière de rejoindre `/etudiant` depuis son téléphone.
* **Synthèse de séance en Markdown** : générée automatiquement via `/api/summary` (copiable ou téléchargeable en `.md`).
* **Simulation de 25 étudiants** : bouton `🤖 Simuler 25` pour tester l'alerte, la heatmap et les graphiques même en solo.
* **Charte graphique Klima School** : thème bleu nuit / menthe (`#020624` / `emerald-400`) avec logo transparent `static/logo.png`.

---

## 🛠️ Stack technique

* **Backend** : Python, FastAPI, Uvicorn, WebSockets
* **IA & PDF** : Google Gemini (`google-genai`), `pypdf`, `python-dotenv`
* **Base de données** : SQLite
* **Frontend** : HTML5, JavaScript (Vanilla), Tailwind CSS

---

## 🚀 Installation & lancement rapide

### 1. Cloner le dépôt et installer les dépendances
```bash
git clone <URL_DU_DEPOT>
cd Klima_Live
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configurer les variables d'environnement (optionnel pour le mode démo)
Copiez `.env.example` en `.env` et renseignez une ou plusieurs clés API Gemini gratuites (séparées par des virgules) :

```bash
cp .env.example .env
```

```env
GEMINI_KEYS=cle_gemini_1,cle_gemini_2,cle_gemini_3
```

*(Si `.env` n'est pas configuré, l'application démarre normalement avec la banque de quiz de démonstration.)*

### 3. Lancer le serveur

```bash
uvicorn main:app --reload
```

### 4. Ouvrir les interfaces
* **Accueil / Hub** : `http://127.0.0.1:8000`
* **Interface Professeur** : `http://127.0.0.1:8000/prof`
* **Interface Étudiant** : `http://127.0.0.1:8000/etudiant`

---

## 📂 Structure du projet

```text
Klima_Live/
├── main.py              # Serveur FastAPI, WebSockets, routes API et état global
├── ai_service.py        # Extraction PDF & génération de quiz Gemini (multi-clés / multi-modèles)
├── requirements.txt     # Dépendances Python
├── .env.example         # Exemple de configuration des clés API
├── uploads/             # Supports de cours PDF
└── static/
    ├── index.html       # Page d'accueil (Hub)
    ├── prof.html        # Cockpit professeur
    ├── etudiant.html    # Interface étudiant temps réel
    └── logo.png         # Logo transparent Klima School
```

---

## 🔒 Sécurité

* Les clés API (`GEMINI_KEYS`) sont strictement isolées dans `.env` et ignorées par Git (`.gitignore`).
* Un fichier `.env.example` est fourni pour faciliter la prise en main sans exposer de secrets.

---

## 🔮 Pistes d'évolution

* **Intégration Google Drive OAuth2** : le bouton `☁️ Drive` est déjà présent dans l'interface professeur (actuellement en modale de démonstration), prêt à être branché sur l'API Google Drive de Klima School.
* **Historique multi-séances** : gestion de plusieurs cours/classes distincts avec tableau de bord d'analytique sur l'ensemble du semestre.
* **Authentification professeur** : ajout d'un token / JWT pour sécuriser les actions du WebSocket `/ws/prof` avant une mise en production.
