"""Loading of the Beijing Subway dataset and construction of the network graph.

The dataset is stored in ``subway_data.json`` next to this module and has the
following structure::

    {"stations": [{"name": str, "lines": [str]}],
     "connections": [{"source": str, "dest": str, "distance": int, "line": str}]}

Distances are expressed in meters.
"""

import json
import os
from typing import Dict, List, Set

try:
    from .models import Edge, Graph
except ImportError:
    from models import Edge, Graph

# Absolute path of the dataset, valid regardless of the current working directory.
DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "subway_data.json")


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is structurally invalid."""


def load_subway_data(path: str = DATA_FILE_PATH) -> dict:
    """Load and return the JSON content of the subway dataset file.

    Args:
        path: Path of the JSON file. Defaults to ``DATA_FILE_PATH``.

    Returns:
        The parsed JSON content as a dictionary.

    Raises:
        DataLoadError: If the file is missing, not valid JSON, or lacks the
            ``stations`` / ``connections`` sections.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise DataLoadError(f"data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"cannot read data file: {exc}") from exc

    if not isinstance(data, dict) or "stations" not in data or "connections" not in data:
        raise DataLoadError("data file must contain 'stations' and 'connections' sections")
    return data


class SubwayNetwork:
    """In-memory representation of the subway network.

    Holds the weighted graph together with the mapping between station names
    and the integer station numbers used as graph vertices.
    """

    def __init__(self, data: dict, graph: Graph, station_to_number: Dict[str, int]) -> None:
        self.name = "Beijing Subway"
        self.data_source = DATA_FILE_PATH
        self.version = str(data.get("version", "1.0"))
        self.data = data
        self.graph = graph
        self.station_to_number = dict(station_to_number)
        self.number_to_name = {number: name for name, number in station_to_number.items()}

    def has_station(self, name: str) -> bool:
        """Return True if a station with the exact official name exists."""
        return name in self.station_to_number

    def number_of(self, name: str) -> int:
        """Return the station number for a station name (raises KeyError if unknown)."""
        return self.station_to_number[name]

    def name_of(self, number: int) -> str:
        """Return the station name for a station number (raises KeyError if unknown)."""
        return self.number_to_name[number]

    def station_names(self) -> List[str]:
        """Return all station names sorted alphabetically."""
        return sorted(self.station_to_number)

    def line_names(self) -> List[str]:
        """Return all line names in the network sorted alphabetically."""
        lines: Set[str] = set()
        for station_lines in self.graph.station_lines.values():
            lines.update(station_lines)
        return sorted(lines)


def build_network(data: dict) -> SubwayNetwork:
    """Build the weighted undirected graph and name/number mappings from raw data.

    Station numbers are assigned by the caller (this function) in the order the
    stations appear in the dataset. Duplicate connections on the same line are
    ignored, self-loops are skipped.

    Args:
        data: Dataset dictionary as returned by ``load_subway_data``.

    Returns:
        A ``SubwayNetwork`` instance.

    Raises:
        DataLoadError: On duplicate station names or connections referring to
            unknown stations.
    """
    graph = Graph()
    station_to_number: Dict[str, int] = {}

    for index, station in enumerate(data["stations"]):
        name = station["name"]
        if name in station_to_number:
            raise DataLoadError(f"duplicate station name: {name}")
        station_to_number[name] = index
        graph.add_vertex(index)
        graph.set_station_lines(name, station.get("lines", []))

    seen = set()
    for connection in data["connections"]:
        src_name = connection["source"]
        dst_name = connection["dest"]
        if src_name not in station_to_number or dst_name not in station_to_number:
            raise DataLoadError(f"connection refers to unknown station: {src_name} - {dst_name}")
        if src_name == dst_name:
            continue
        line = connection["line"]
        src = station_to_number[src_name]
        dst = station_to_number[dst_name]
        key = (min(src, dst), max(src, dst), line)
        if key in seen:
            continue
        seen.add(key)
        graph.add_edge(Edge(src, dst, float(connection["distance"]), line))

    return SubwayNetwork(data, graph, station_to_number)
