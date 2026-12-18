"""Loading, saving and building the Beijing Subway network from subway_data.json."""

import json
import os
from typing import Any, Dict

from models import Edge, Graph

# Absolute path of the subway dataset, valid regardless of the working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or has an invalid structure."""


def load_subway_data(path: str = DATA_FILE_PATH) -> Dict[str, Any]:
    """Load and minimally validate the subway dataset.

    Returns the JSON content of the file as a dictionary.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Subway data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Subway data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read subway data file: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Subway data root must be a JSON object")
    if not isinstance(data.get("stations"), list):
        raise DataLoadError("Subway data must contain a 'stations' list")
    if not isinstance(data.get("connections"), list):
        raise DataLoadError("Subway data must contain a 'connections' list")
    return data


def save_subway_data(data: Dict[str, Any], path: str = DATA_FILE_PATH) -> None:
    """Persist the dataset back to the JSON file."""
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise DataLoadError(f"Cannot write subway data file: {exc}") from exc


def build_graph(data: Dict[str, Any]) -> Graph:
    """Build the weighted directed graph from the dataset.

    Station numbers are assigned here (the caller of Graph), in order of first
    appearance. Each connection is added only in its listed direction, as
    required by the PRD.
    """
    graph = Graph()
    numbers: Dict[str, int] = {}

    def ensure_station(name: str, lines=None) -> int:
        """Create the station if missing; otherwise merge the given lines."""
        if name not in numbers:
            number = len(numbers)
            numbers[name] = number
            graph.add_station(name, number, list(lines or []))
        elif lines:
            current = graph.get_station_lines(name)
            merged = current + [line for line in lines if line not in current]
            graph.set_station_lines(name, merged)
        return numbers[name]

    # Stations, with the lines they belong to.
    for station in data.get("stations", []):
        name = str(station["name"])
        ensure_station(name, station.get("lines", []))

    # Connections; unknown station names are registered on the fly.
    for conn in data.get("connections", []):
        source_name = str(conn["source"])
        dest_name = str(conn["dest"])
        line = str(conn["line"])
        if source_name not in numbers:
            ensure_station(source_name, [line])
        if dest_name not in numbers:
            ensure_station(dest_name, [line])
        graph.add_edge(
            Edge(
                numbers[source_name],
                numbers[dest_name],
                float(conn["distance"]),
                line,
            )
        )
    return graph
