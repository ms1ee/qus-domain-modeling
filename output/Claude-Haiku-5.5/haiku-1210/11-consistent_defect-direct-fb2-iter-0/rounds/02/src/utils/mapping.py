"""Batch mapping and replacement."""

from ._traverse import walk


def batch_map_replace(data, mapping):
    """Replace elements of ``data`` according to ``mapping`` in a single pass.

    ``mapping`` is a dict of ``{old: new}`` pairs. Each element is looked up
    once, so replacement values are never mapped again (no chaining).

    ``data`` may be:
      - a list or tuple (returned as the same kind, processed recursively),
      - a dict (values are processed recursively, keys are kept),
      - a single value (returned mapped if present in ``mapping``).

    Raises TypeError if ``mapping`` is not a dict.
    """
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")

    def _lookup(value):
        try:
            if value in mapping:
                return mapping[value]
        except TypeError:
            # Unhashable value cannot be a key of the mapping.
            pass
        return value

    return walk(data, _lookup)
