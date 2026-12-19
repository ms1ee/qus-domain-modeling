"""Data management: loading, validating, building and saving the subway network."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from data_loader import DATA_FILE_PATH, DataFormatError, load_subway_data
from network import SubwayNetwork


class DataManager:
    """Loads subway data from a JSON file and builds a ``SubwayNetwork``.

    Attributes:
        data_source: Path of the JSON data file.
    """

    def __init__(self, data_source: str = DATA_FILE_PATH) -> None:
        self.data_source = data_source

    def load_raw(self) -> Dict[str, Any]:
        """Load and validate the raw JSON structure."""
        raw = load_subway_data(self.data_source)
        self._validate(raw)
        return raw

    def build_network(self) -> SubwayNetwork:
        """Load the data file and build the subway network from it."""
        return SubwayNetwork.from_raw(self.load_raw())

    def save_network(self, network: SubwayNetwork, path: Optional[str] = None) -> str:
        """Persist the network to a JSON file and return the path written."""
        target = path or self.data_source
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(network.to_raw(), handle, ensure_ascii=False, indent=2)
        return target

    @staticmethod
    def _validate(raw: Dict[str, Any]) -> None:
        """Check the top-level structure of the subway data."""
        for key in ("stations", "connections"):
            if key not in raw or not isinstance(raw[key], list):
                raise DataFormatError(f"Subway data must contain a list named '{key}'")
        for entry in raw["stations"]:
            if not isinstance(entry, dict) or "name" not in entry:
                raise DataFormatError("Each station entry must be an object with a 'name'")
        for entry in raw["connections"]:
            if not isinstance(entry, dict):
                raise DataFormatError("Each connection entry must be an object")
            for key in ("source", "dest", "distance", "line"):
                if key not in entry:
                    raise DataFormatError(f"Connection entry is missing '{key}'")
