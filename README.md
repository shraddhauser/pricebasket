# PriceBasket

Quick-commerce price comparison + multi-vendor marketplace.

> Work in progress — built phase by phase. Full README arrives in Phase 6.

## Local setup (so far)

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then set JWT_SECRET (see below)
uvicorn app.main:app --reload --port 8000
```
Generate a JWT secret: `python -c "import secrets;print(secrets.token_urlsafe(48))"`

Swagger docs: http://localhost:8000/docs

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                      # http://localhost:5173
```
