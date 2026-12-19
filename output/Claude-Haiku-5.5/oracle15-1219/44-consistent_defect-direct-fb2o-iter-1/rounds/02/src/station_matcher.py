"""Station name standardisation and nearest-name matching."""

import difflib
import re


class StationNotFoundError(Exception):
    """Raised when no station name is close enough to the user input."""


# Minimum similarity ratio (0..1) for an inexact name to be accepted.
NEAREST_MATCH_CUTOFF = 0.5


def normalize_name(name):
    """Normalise a station name for comparison.

    Removes whitespace, ignores case and drops a trailing '站' suffix.
    """
    text = re.sub(r"\s+", "", str(name)).casefold()
    if text.endswith("站") and len(text) > 1:
        text = text[:-1]
    return text


class StationMatcher:
    """Maps user-provided station names onto official station names."""

    def __init__(self, station_names):
        self._index = {}
        for name in station_names:
            self._index.setdefault(normalize_name(name), name)

    def match(self, raw):
        """Return ``(official_name, is_exact)`` for the user input ``raw``.

        Exact (normalised) matches return ``is_exact=True``. Otherwise the
        most similar station name is returned with ``is_exact=False``.

        Raises:
            StationNotFoundError: If the input is empty or no name is similar enough.
        """
        if raw is None or not str(raw).strip():
            raise StationNotFoundError("Station name cannot be empty")
        key = normalize_name(raw)
        if key in self._index:
            return self._index[key], True

        best_key = None
        best_ratio = 0.0
        for candidate in self._index:
            ratio = difflib.SequenceMatcher(None, key, candidate).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_key = candidate
        if best_key is None or best_ratio < NEAREST_MATCH_CUTOFF:
            raise StationNotFoundError(str(raw).strip())
        return self._index[best_key], False
