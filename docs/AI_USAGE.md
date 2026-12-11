# AI Usage Log

This project was built with **Claude Code** (an AI coding agent) following a written,
phase-by-phase build plan. Each entry records what was asked, what the AI generated,
and what had to be checked or fixed.

| # | Phase | Prompt summary | What AI generated | Checked / fixed by hand |
|---|-------|----------------|-------------------|--------------------------|
| 1 | 0 | "Set up a safe repo skeleton: .gitignore first, FastAPI health check, React + Vite + Tailwind, env examples" | `.gitignore`, `requirements.txt`, `config.py` (fails fast without `JWT_SECRET`), `/api/health`, Vite app showing API status | Verified `git status` shows no `.env` file before each commit. The Vite template now installs React 19 — downgraded to React 18 to match the plan. Pinned `bcrypt==4.0.1` because `passlib` 1.7.4 breaks on newer bcrypt releases. |
| 2 | 1 | "Create the 11 models + product_matches exactly as Section 7, an idempotent seed and mock price data with names that differ per platform" | `database.py`, `models.py`, `seed.py`, `mock_prices.json` (18 products x 3 platforms), `DATABASE.md` with Mermaid ER diagram | Reviewed the design decision on duplicates: instead of separate catalogue copies of vendor products, the 5 PDF products are FreshFarm/Sharma marketplace products that *also* carry platform prices, so the product page can show "Compare on quick-commerce apps". Enums stored as strings (`native_enum=False`) so the same schema works on SQLite and Postgres. Moved a late `import` in the seed script to the top. Rendered the ER diagram with mermaid-cli to check it parses. |
