"""Deterministic, user-scoped paths for offline application data."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved paths; creating the object does not create directories."""

    root: Path
    database: Path
    backups: Path
    exports: Path
    logs: Path
    assets: Path

    def ensure_directories(self) -> None:
        """Create required local directories without touching existing data."""
        for path in (self.root, self.database.parent, self.backups, self.exports, self.logs, self.assets):
            path.mkdir(parents=True, exist_ok=True)


def resolve_app_paths(
    app_name: str = "UICMP", *, env: Mapping[str, str] | None = None, home: Path | None = None
) -> AppPaths:
    """Resolve paths using an explicit override, then platform conventions.

    UICMP_DATA_DIR is intended for managed deployments and tests. No network
    location is accepted: the resolved root must be a local filesystem path.
    """
    if not app_name or app_name in {".", ".."} or any(c in app_name for c in "/\\\\"):
        raise ValueError("app_name must be a single safe path component")
    values = os.environ if env is None else env
    override = values.get("UICMP_DATA_DIR")
    if override:
        root = Path(override).expanduser()
    elif values.get("LOCALAPPDATA"):
        root = Path(values["LOCALAPPDATA"]) / app_name
    elif values.get("XDG_DATA_HOME"):
        root = Path(values["XDG_DATA_HOME"]) / app_name.lower()
    else:
        root = (home or Path.home()) / ".local" / "share" / app_name.lower()
    root = root.resolve()
    return AppPaths(
        root=root,
        database=root / "data" / "identity_credential.sqlite3",
        backups=root / "backups",
        exports=root / "exports",
        logs=root / "logs",
        assets=root / "assets",
    )
