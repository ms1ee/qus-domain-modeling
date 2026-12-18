"""Recursive replacement inside nested data structures."""

from ._traverse import walk


def recursive_replace(data, target, replacement):
    """Replace every leaf element equal to ``target`` with ``replacement``.

    ``data`` may be:
      - a list or tuple (returned as the same kind, processed recursively),
      - a dict (values are processed recursively, keys are kept),
      - a single value (returned as ``replacement`` if equal to ``target``).

    Nested containers are traversed; the replacement is not traversed again.
    """

    def _replace(value):
        try:
            matched = bool(value == target)
        except Exception:
            matched = False
        return replacement if matched else value

    return walk(data, _replace)
