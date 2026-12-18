"""Loading and building the Beijing Subway network from ``subway_data.json``."""

from __future__ import annotations

import json
import os

from models import DataLoadError, Edge, SubwayNetwork

DATA_FILE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "subway_data.json"
)


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Read and return the JSON content of the subway data file.

    Raises:
        DataLoadError: if the file is missing, unreadable, not valid JSON,
            or lacks the required top-level structure.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise DataLoadError(f"Subway data file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from None
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from None
    validate_data_shape(data)
    return data


def save_subway_data(data: dict, path: str = DATA_FILE_PATH) -> None:
    """Write subway data back to a JSON file (UTF-8, pretty-printed)."""
    validate_data_shape(data)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from None


def validate_data_shape(data) -> None:
    """Check the top-level structure of the subway data dictionary."""
    if not isinstance(data, dict):
        raise DataLoadError("Subway data must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("Subway data must contain a 'connections' list")


def build_network(data: dict) -> SubwayNetwork:
    """Build a :class:`SubwayNetwork` from the subway data dictionary.

    Stations listed only in connections are added automatically so that the
    graph remains complete; the integrity check reports such cases.

    Raises:
        DataLoadError: if the data contains malformed entries.
    """
    validate_data_shape(data)
    network = SubwayNetwork()
    for station in data["stations"]:
        try:
            network.add_station(station["name"], station.get("lines", []))
        except (KeyError, TypeError) as exc:
            raise DataLoadError(f"Malformed station entry: {station!r}") from exc

    for conn in data["connections"]:
        try:
            source = conn["source"]
            dest = conn["dest"]
            distance = conn["distance"]
            line = conn["line"]
        except (KeyError, TypeError) as exc:
            raise DataLoadError(f"Malformed connection entry: {conn!r}") from exc
        for name in (source, dest):
            if not network.has_station(name):
                network.add_station(name, [line])
        try:
            network.graph.add_edge(
                Edge(network.number_of(source), network.number_of(dest),
                     distance, line)
            )
        except ValueError as exc:
            raise DataLoadError(f"Invalid connection {conn!r}: {exc}") from exc
    return network
