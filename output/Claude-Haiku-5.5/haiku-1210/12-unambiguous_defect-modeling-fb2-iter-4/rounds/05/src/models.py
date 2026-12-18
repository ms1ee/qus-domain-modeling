"""Domain helper structures derived from the PRD domain model."""

from dataclasses import dataclass


@dataclass
class DataDetailLink:
    """Drill-down link to the simulated data detail page of a store transaction."""

    uri: str
    trans_date: str


def make_detail_uri(git_repo, store_key, store_id, trans_date_str):
    """
    Build a repository URI referring to the warehouse, the store and the transaction date.

    Format: git://<warehouse code>/<store id>/<YYYY-MM-DD>
    store_key is accepted for call compatibility but is not part of the URI.
    """
    return f"git://{git_repo}/{store_id}/{trans_date_str}"
