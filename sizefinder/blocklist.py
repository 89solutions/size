"""Remember shops that refuse automated checks, so later searches don't wait on them.

Stored as a small JSON file: {"domain": "ISO date it last refused us"}.
Entries expire after a few days so a shop that changes its mind gets retried.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_PATH = Path.home() / ".sizefinder" / "blocked_shops.json"


class Blocklist:
    def __init__(self, path: Path | None = DEFAULT_PATH, days: int = 7, ignore: bool = False):
        self.path = path
        self.days = days
        self.ignore = ignore          # recheck everything this run (still records new blocks)
        self._data: dict[str, str] = {}
        self._dirty = False
        if path and path.is_file():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError) as e:
                log.warning("ignoring unreadable %s: %s", path, e)

    def blocked_since(self, domain: str) -> datetime | None:
        """When the shop last refused us, if that's recent enough to skip it."""
        if self.ignore or domain not in self._data:
            return None
        try:
            when = datetime.fromisoformat(self._data[domain])
        except ValueError:
            return None
        if datetime.now(timezone.utc) - when > timedelta(days=self.days):
            return None
        return when

    def add(self, domain: str) -> None:
        self._data[domain] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._dirty = True

    def remove(self, domain: str) -> None:
        if self._data.pop(domain, None) is not None:
            self._dirty = True

    def save(self) -> None:
        if not (self._dirty and self.path):
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=1, sort_keys=True), encoding="utf-8")
            self._dirty = False
        except OSError as e:
            log.warning("could not save %s: %s", self.path, e)
