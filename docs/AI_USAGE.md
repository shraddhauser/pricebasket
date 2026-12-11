# AI Usage Log

This project was built with **Claude Code** (an AI coding agent) following a written,
phase-by-phase build plan. Each entry records what was asked, what the AI generated,
and what had to be checked or fixed.

| # | Phase | Prompt summary | What AI generated | Checked / fixed by hand |
|---|-------|----------------|-------------------|--------------------------|
| 1 | 0 | "Set up a safe repo skeleton: .gitignore first, FastAPI health check, React + Vite + Tailwind, env examples" | `.gitignore`, `requirements.txt`, `config.py` (fails fast without `JWT_SECRET`), `/api/health`, Vite app showing API status | Verified `git status` shows no `.env` file before each commit. The Vite template now installs React 19 — downgraded to React 18 to match the plan. Pinned `bcrypt==4.0.1` because `passlib` 1.7.4 breaks on newer bcrypt releases. |
