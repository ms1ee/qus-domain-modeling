"""JSON persistence helpers with atomic replacement and locked read-modify-write."""
import json
import os
import uuid

from distributed_fs.locks import GENERIC_BUSY_MESSAGE, ResourceLock


def load_json(path, default=None):
    """Load a JSON file; return the default (an empty dict if None) when missing or broken."""
    fallback = {} if default is None else default
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback


def save_json(path, data):
    """Write JSON atomically (temporary file followed by os.replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def update_json(path, lock_name, mutate, timeout=30.0, busy_message=GENERIC_BUSY_MESSAGE):
    """Lock, load, apply mutate(data), save, and return mutate's result.

    If mutate raises, nothing is saved.
    """
    with ResourceLock(lock_name, owner="proxy", timeout=timeout, wait=5.0,
                      busy_message=busy_message):
        data = load_json(path, {})
        result = mutate(data)
        save_json(path, data)
        return result
