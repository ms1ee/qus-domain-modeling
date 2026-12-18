"""Operation queue files kept in temp/ (queue_<file_id>.queue)."""

import os
import time
from datetime import datetime

from distributed_fs import settings
from distributed_fs.settings import atomic_write_json, read_json

MAX_QUEUE_ENTRIES = 100


class OperationQueue:
    """Records write/delete operations per file. Files remain after completion."""

    def path_for(self, file_id):
        return os.path.join(settings.TEMP_DIR, "queue_{}.queue".format(file_id))

    def _load(self, file_id):
        data = read_json(self.path_for(file_id), {})
        entries = data.get("entries") if isinstance(data, dict) else None
        return list(entries) if isinstance(entries, list) else []

    def _save(self, file_id, entries):
        atomic_write_json(
            self.path_for(file_id),
            {"file": file_id, "entries": entries[-MAX_QUEUE_ENTRIES:]},
        )

    def add(self, file_id, client_id, operation):
        """Append a PENDING entry and return its entry id."""
        entries = self._load(file_id)
        entry_id = "{}-{}".format(client_id, time.time_ns())
        entries.append({
            "entry_id": entry_id,
            "client_id": client_id,
            "request_timestamp": datetime.now().isoformat(timespec="seconds"),
            "operation": operation,
            "status": "PENDING",
        })
        self._save(file_id, entries)
        return entry_id

    def finish(self, file_id, entry_id, status):
        """Update the status of an entry after the operation ends."""
        entries = self._load(file_id)
        for entry in entries:
            if isinstance(entry, dict) and entry.get("entry_id") == entry_id:
                entry["status"] = status
                entry["finished_at"] = datetime.now().isoformat(timespec="seconds")
        self._save(file_id, entries)
