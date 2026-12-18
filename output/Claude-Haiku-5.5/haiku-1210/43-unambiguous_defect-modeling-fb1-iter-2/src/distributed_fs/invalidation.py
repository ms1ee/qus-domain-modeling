"""Cross-process cache invalidation stamps kept in temp/stamps/.

Every write or delete touches a stamp for the file name. A client cache copy
older than the stamp is considered stale.
"""

import hashlib
import os
import time

from distributed_fs.paths import TEMP_DIR

STAMP_DIR = os.path.join(TEMP_DIR, "stamps")


def _stamp_path(file_name):
    digest = hashlib.sha1(file_name.encode("utf-8")).hexdigest()
    return os.path.join(STAMP_DIR, digest + ".stamp")


def touch_stamp(file_name):
    """Record that file_name has changed now."""
    os.makedirs(STAMP_DIR, exist_ok=True)
    with open(_stamp_path(file_name), "w", encoding="utf-8") as handle:
        handle.write(str(time.time()))


def is_stale(file_name, cached_mtime):
    """Return True if the file changed after the cached copy was written."""
    try:
        return os.path.getmtime(_stamp_path(file_name)) > cached_mtime
    except OSError:
        return False
