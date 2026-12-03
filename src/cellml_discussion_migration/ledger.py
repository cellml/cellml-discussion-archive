"""A persistent record of which messages have been posted where.

The ledger is an append-only JSON Lines file. A line is written and flushed
to disk immediately after each successful send, so an interrupted run (or a
Gmail daily sending limit) can be resumed without posting anything twice.

The ledger refers to archive messages, so like the archive it is kept
outside the git repository.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


class SendLedger:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._sent: dict[tuple[str, str], dict] = {}
        if self.path.exists():
            with self.path.open(encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError as error:
                        raise ValueError(f"{self.path}:{line_number}: corrupt ledger line") from error
                    self._sent[(entry["to"].lower(), entry["key"])] = entry

    def is_sent(self, to: str, key: str) -> bool:
        return (to.lower(), key) in self._sent

    def sent_count(self, to: str) -> int:
        return sum(1 for (recipient, _) in self._sent if recipient == to.lower())

    def record(self, to: str, key: str, original_message_id: str, message_id: str) -> None:
        entry = {
            "to": to,
            "key": key,
            "original_message_id": original_message_id,
            "message_id": message_id,
            "sent_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self._sent[(to.lower(), key)] = entry
