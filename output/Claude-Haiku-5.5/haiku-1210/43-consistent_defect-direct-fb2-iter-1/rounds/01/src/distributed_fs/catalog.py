"""File metadata catalog stored in servers/catalog.json.

Each record: name, owner, created, modified, size, checksum, replicas.
"""

from distributed_fs import config
from distributed_fs.config import load_json, save_json
from distributed_fs.locking import file_lock

LOCK_NAME = "catalog"
LOCK_TIMEOUT = 5.0


def _load():
    data = load_json(config.CATALOG_FILE, {})
    return data if isinstance(data, dict) else {}


def read_catalog():
    """Return the whole catalog as a dict identifier -> record."""
    with file_lock(LOCK_NAME, exclusive=False, timeout=LOCK_TIMEOUT):
        return _load()


def get_record(identifier):
    """Return the record of identifier or None."""
    return read_catalog().get(identifier)


def put_record(identifier, record):
    """Insert or replace the record of identifier."""
    with file_lock(LOCK_NAME, exclusive=True, timeout=LOCK_TIMEOUT):
        data = _load()
        data[identifier] = record
        save_json(config.CATALOG_FILE, data)


def delete_record(identifier):
    """Delete the record of identifier."""
    with file_lock(LOCK_NAME, exclusive=True, timeout=LOCK_TIMEOUT):
        data = _load()
        if identifier in data:
            del data[identifier]
            save_json(config.CATALOG_FILE, data)


def find_by_name(name):
    """Return identifiers of all records with the given file name."""
    return [ident for ident, rec in read_catalog().items()
            if isinstance(rec, dict) and rec.get("name") == name]
