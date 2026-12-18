"""File-name helpers shared by the session and splitting modules."""
import os
import re

INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def safe_stem(text, max_length=80):
    """Turn arbitrary text into a file-name-safe stem."""
    stem = INVALID_FILENAME_CHARS.sub("_", str(text)).strip("._")
    return stem[:max_length]


def unique_path(directory, stem, ext, reserved=None):
    """Return a path in directory that does not exist yet and is not reserved."""
    reserved = reserved if reserved is not None else set()
    index = 0
    while True:
        suffix = "" if index == 0 else "_" + str(index)
        path = os.path.join(directory, stem + suffix + ext)
        if path not in reserved and not os.path.exists(path):
            reserved.add(path)
            return path
        index += 1
