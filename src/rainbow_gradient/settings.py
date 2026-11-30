from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


def data_home() -> Path:
    override = os.environ.get("RAINBOW_GRADIENT_HOME")
    if override:
        return Path(override)
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RainbowGradient"


@dataclass(slots=True)
class Settings:
    emuhawk_path: str = ""
    rom_path: str = ""

    @classmethod
    def load(cls, home: Path | None = None) -> Settings:
        path = (home or data_home()) / "settings.json"
        if not path.is_file():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})

    def save(self, home: Path | None = None) -> Path:
        root = home or data_home()
        root.mkdir(parents=True, exist_ok=True)
        path = root / "settings.json"
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return path
