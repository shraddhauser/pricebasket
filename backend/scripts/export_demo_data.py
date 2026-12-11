"""Export a static snapshot of the price-comparison data for the GitHub Pages demo.

GitHub Pages only serves static files, so the live demo there cannot run this FastAPI
backend. This script runs the real pricing service against a freshly seeded database and
writes everything the public comparison pages need (platforms, every product with its
per-platform prices, and 7-day price history) to one JSON file. The frontend's demo mode
reads that file instead of calling the API.

The data is the same simulated demo data as the seed (no real platform prices, no secrets).

Run from the backend/ folder after seeding:  python -m scripts.export_demo_data ../frontend/dist/demo/snapshot.json
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Platform
from app.schemas import CompareResult, HistorySeries, PlatformOut
from app.services import pricing


def build_snapshot() -> dict:
    with SessionLocal() as db:
        platforms = db.scalars(select(Platform).where(Platform.is_active.is_(True)).order_by(Platform.name)).all()
        results = pricing.search(db, "")
        history = {
            str(r["product_id"]): [
                HistorySeries.model_validate(s).model_dump(mode="json")
                for s in pricing.price_history(db, r["product_id"], 7)
            ]
            for r in results
        }
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "last_refreshed_at": pricing.as_utc(pricing.last_refreshed_at(db)).isoformat(),
            "platforms": [PlatformOut.model_validate(p).model_dump(mode="json") for p in platforms],
            "results": [CompareResult.model_validate(r).model_dump(mode="json") for r in results],
            "history": history,
        }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.export_demo_data <output.json>")
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    snapshot = build_snapshot()
    out.write_text(json.dumps(snapshot, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(snapshot['results'])} products and {len(snapshot['platforms'])} platforms to {out}")


if __name__ == "__main__":
    main()
