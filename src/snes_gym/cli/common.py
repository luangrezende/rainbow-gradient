from __future__ import annotations

import json
from typing import Any

EXIT_OK, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 3


def emit(payload: dict[str, Any] | list[Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return
    if isinstance(payload, list):
        for item in payload:
            print(item)
        return
    for key, value in payload.items():
        print(f"{key:>18}: {value}")


def blocked(reason: str, as_json: bool) -> int:
    emit({"status": "BLOCKED", "reason": reason}, as_json)
    return EXIT_BLOCKED
