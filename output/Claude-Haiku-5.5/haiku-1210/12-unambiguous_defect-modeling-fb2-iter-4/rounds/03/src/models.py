"""Domain helper structures derived from the PRD domain model."""

from dataclasses import dataclass


@dataclass
class DataDetailLink:
    """Drill-down link to the simulated data detail page of a store transaction."""

    uri: str
    trans_date: str


def make_detail_uri(git_repo, store_key, store_id, trans_date_str):
    """Build a repository URI referring to the warehouse, the store and the transaction date."""
    return (f"https://repo.example.com/{git_repo}/stores/"
            f"{store_key}/{store_id}/transactions/{trans_date_str}")
