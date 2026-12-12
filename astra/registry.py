import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def record(directory: Path, report: dict, bars: list, assumptions: dict) -> Path:
    payload = "\n".join(
        f"{b.time.isoformat()},{b.instrument},{b.open},{b.high},{b.low},{b.close},{b.volume}"
        for b in bars
    )
    identity = uuid4().hex
    data = {
        **report,
        "id": identity,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset_sha256": hashlib.sha256(payload.encode()).hexdigest(),
        "dataset_rows": len(bars),
        "instrument": bars[0].instrument,
        "training": assumptions,
        "promotion": "research-only",
    }
    directory.mkdir(parents=True, exist_ok=True)
    temp = directory / f"{identity}.tmp"
    published = directory / f"{identity}.json"
    temp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    os.replace(temp, published)
    return published


def reports(directory: Path) -> list[dict]:
    entries = sorted(directory.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    return [json.loads(path.read_text(encoding="utf-8")) for path in entries[:30]]

