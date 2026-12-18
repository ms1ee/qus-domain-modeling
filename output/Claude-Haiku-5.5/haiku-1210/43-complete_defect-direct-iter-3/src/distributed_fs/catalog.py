"""File catalog (records of owner, permission, checksum, replicas) in config/permissions.json.

Keys are file identifiers of the form "{owner_id}_{file_name}".
"""

import datetime
import os

from distributed_fs import jsonstore, settings
from distributed_fs.errors import FSError

_INVALID_CHARS = set('/\\:*?"<>|')


def file_id_for(owner, file_name):
    return "%s_%s" % (owner, file_name)


def validate_file_name(file_name):
    if (not file_name or file_name in (".", "..") or file_name != file_name.strip()
            or any(ch in _INVALID_CHARS or ord(ch) < 32 for ch in file_name)):
        raise FSError("Invalid file name.")


def now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def make_record(owner, file_name, permission, size, checksum, replicas):
    stamp = now_iso()
    return {
        "owner": owner,
        "file_name": file_name,
        "permission": permission,
        "created": stamp,
        "modified": stamp,
        "size": size,
        "checksum": checksum,
        "replicas": list(replicas),
    }


def _lock_path():
    return os.path.join(settings.TEMP_DIR, "lock_catalog.lock")


def load():
    data = jsonstore.read_json(settings.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def update(mutator):
    """Run mutator(records) under the catalog lock and persist the result."""
    return jsonstore.update_json(settings.PERMISSIONS_FILE, {}, mutator, _lock_path())


def resolve(username, file_name):
    """Find a file for a user: their own file first, else another user's file.

    Returns (file_id, record) or raises FSError("File not found.").
    """
    records = load()
    own = file_id_for(username, file_name)
    if own in records:
        return own, records[own]
    matches = sorted(
        ((fid, rec) for fid, rec in records.items()
         if isinstance(rec, dict) and rec.get("file_name") == file_name),
        key=lambda item: item[0],
    )
    if matches:
        return matches[0]
    raise FSError("File not found.")


def list_records(owner=None):
    records = load()
    result = []
    for fid in sorted(records):
        rec = records[fid]
        if not isinstance(rec, dict):
            continue
        if owner is None or rec.get("owner") == owner:
            result.append((fid, rec))
    return result
