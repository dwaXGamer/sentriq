import json
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).parent.parent / "frameworks"
DEFAULT = "zw-cdpa"


@lru_cache
def frameworks() -> dict[str, dict]:
    return {f["id"]: f for f in (json.loads(p.read_text()) for p in sorted(FOLDER.glob("*.json")))}
