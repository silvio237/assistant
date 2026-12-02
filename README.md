# Souffleur d'entretien

Assistant qui écoute l'audio d'un onglet (Teams…), transcrit les questions et propose une réponse en direct.

- `backend/` — FastAPI + MongoDB, OpenAI (transcription + modèles GPT) et Anthropic (modèles Claude)
- `frontend/` — React (CRA + craco, Tailwind, shadcn/ui)
- `extension/` — extension Chrome qui affiche la réponse en bulle (zip généré automatiquement au build du frontend)

## Lancer en local

```bash
# MongoDB (si pas déjà lancé)
docker run -d --name mongo -p 27017:27017 mongo:7

# Backend
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # renseigner OPENAI_API_KEY et/ou ANTHROPIC_API_KEY
.venv/bin/uvicorn server:app --port 8001 --reload

# Frontend
cd frontend
cp .env.example .env        # REACT_APP_BACKEND_URL=http://localhost:8001
yarn install && yarn start  # http://localhost:3000
```

La transcription audio nécessite une clé OpenAI. Les modèles `claude-*` nécessitent une clé Anthropic.

## Hébergement (Render + MongoDB Atlas)

1. **MongoDB Atlas** : créer un cluster gratuit (M0), un utilisateur de base de données, autoriser l'accès réseau `0.0.0.0/0`, puis copier l'URL `mongodb+srv://…`.
2. **Render** : *New → Blueprint*, choisir ce dépôt. Render lit `render.yaml` et crée :
   - `souffleur-api` (backend) → renseigner `MONGO_URL`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` ;
   - `souffleur` (site statique).
3. Si Render attribue d'autres URL (ex. `souffleur-p3z7.onrender.com`), mettre à jour `CORS_ORIGINS` (backend) et `REACT_APP_BACKEND_URL` (site), puis redéployer le site.

Le plan gratuit de Render met le backend en veille après 15 min d'inactivité : ouvrir l'app quelques minutes avant de s'en servir.
