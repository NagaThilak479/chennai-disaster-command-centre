"""Build backend/data/chennai/chennai_disaster_history.csv.

Two sources are merged:
  1. EM-DAT public export (project_root/data/public_emdat_project.csv): only rows in India
     whose Location mentions Chennai / Madras or the three neighbouring districts, plus
     Tamil Nadu-wide floods and storms (which historically hit Chennai).
  2. A short curated list of well-documented Chennai events that EM-DAT records only at
     state level or not at all (e.g. 2017 Chennai Silks fire, Cyclone Fengal 2024).

Run:  python scripts/build_chennai_history.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
EMDAT_CSV = PROJECT_DIR / "data" / "public_emdat_project.csv"
OUT_CSV = BACKEND_DIR / "data" / "chennai" / "chennai_disaster_history.csv"

DIRECT_KEYS = ("chennai", "chenai", "madras")
METRO_KEYS = ("tiruvallur", "thiruvallur", "kancheepuram", "kanchipuram", "chengalpattu")
REGIONAL_TYPES = {"Flood", "Storm"}

FIELDS = [
    "event_id", "year", "month", "disaster_type", "event_name", "relevance",
    "total_deaths", "total_affected", "location_text", "source",
]

CURATED = [
    # year, month, type, name, deaths, affected, location
    (2017, 5, "Fire", "Chennai Silks building fire", "", "", "T. Nagar, Chennai"),
    (2020, 11, "Storm", "Cyclone Nivar (heavy rain, Chembarambakkam release)", "", "", "Chennai, Chengalpattu, Kancheepuram"),
    (2022, 12, "Storm", "Cyclone Mandous (landfall near Mamallapuram)", "", "", "Chennai, Chengalpattu"),
    (2023, 12, "Flood", "Cyclone Michaung extreme rainfall flooding", "", "", "Chennai, Tiruvallur, Kancheepuram, Chengalpattu"),
    (2024, 11, "Storm", "Cyclone Fengal (landfall near Puducherry)", "", "", "Chennai, Chengalpattu, Villupuram"),
]


def _relevance(location: str, dtype: str) -> str | None:
    loc = location.lower()
    if any(k in loc for k in DIRECT_KEYS):
        return "DIRECT_CHENNAI"
    if any(k in loc for k in METRO_KEYS):
        return "CHENNAI_METRO_DISTRICT"
    if "tamil" in loc and dtype in REGIONAL_TYPES:
        return "TAMIL_NADU_REGIONAL"
    return None


def build() -> int:
    rows = []
    if EMDAT_CSV.exists():
        with EMDAT_CSV.open(encoding="utf-8", errors="ignore") as fh:
            for r in csv.DictReader(fh):
                if (r.get("Country") or "") != "India":
                    continue
                dtype = (r.get("Disaster Type") or "").strip()
                rel = _relevance(r.get("Location") or "", dtype)
                if not rel:
                    continue
                rows.append({
                    "event_id": r.get("DisNo.", ""),
                    "year": r.get("Start Year", ""),
                    "month": r.get("Start Month", ""),
                    "disaster_type": dtype,
                    "event_name": (r.get("Event Name") or r.get("Disaster Subtype") or "").strip(),
                    "relevance": rel,
                    "total_deaths": r.get("Total Deaths", ""),
                    "total_affected": r.get("Total Affected", ""),
                    "location_text": (r.get("Location") or "")[:300],
                    "source": "EM-DAT (CRED/UCLouvain) public export",
                })
    else:
        print(f"WARNING: {EMDAT_CSV} not found; writing curated rows only.", file=sys.stderr)

    for i, (y, m, t, name, deaths, aff, loc) in enumerate(CURATED, start=1):
        rows.append({
            "event_id": f"CURATED-{i:03d}", "year": y, "month": m, "disaster_type": t,
            "event_name": name, "relevance": "DIRECT_CHENNAI", "total_deaths": deaths,
            "total_affected": aff, "location_text": loc,
            "source": "Curated from public news/government reports (figures left blank where unverified)",
        })

    rows.sort(key=lambda r: (int(r["year"] or 0), int(r["month"] or 0)))
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    n = build()
    print(f"Wrote {n} Chennai-relevant events to {OUT_CSV}")
