"""Lightweight record type returned by the services."""


class Record(dict):
    """A dictionary whose keys can also be read as attributes (record.BookName)."""

    def __getattr__(self, item):
        try:
            return self[item]
        except KeyError as exc:
            raise AttributeError(item) from exc
