"""Loading of the Beijing Subway dataset and construction of the network graph."""

import json
import os

try:
    from models import Edge, Graph
except ImportError:  # imported as part of the 'src' package
    from src.models import Edge, Graph

DATA_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "subway_data.json")

STATION_NUMBER_PREFIX = "S"


class DataLoadError(Exception):
    """Raised when the subway dataset cannot be read or is malformed."""


def load_subway_data(path=DATA_FILE_PATH):
    """Load and minimally validate the subway dataset JSON file.

    Returns:
        dict with keys "stations" and "connections".
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError as exc:
        raise DataLoadError(f"Data file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Data file is not valid JSON: {exc}") from exc
    except OSError as exc:
        raise DataLoadError(f"Cannot read data file {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise DataLoadError("Data file must contain a JSON object")
    for key in ("stations", "connections"):
        if not isinstance(data.get(key), list):
            raise DataLoadError(f"Data file must contain a list under '{key}'")
    return data


def _station_number(index):
    """Build a station number such as S0001 from a 1-based index."""
    return f"{STATION_NUMBER_PREFIX}{index:04d}"


def build_graph(data):
    """Build a weighted Graph from the loaded dataset.

    Station numbers are assigned here (the Graph itself does not assign them).
    Each listed connection is added as given. Subway segments are physically
    two-way, so a reverse connection on the same line is also added whenever
    the dataset does not already list it. Connections referring to stations
    missing from the station list register those stations automatically; the
    data checker reports such cases.
    """
    graph = Graph()

    for entry in data["stations"]:
        name = str(entry.get("name", "")).strip()
        if not name:
            continue
        lines = [str(x).strip() for x in entry.get("lines", []) if str(x).strip()]
        if not graph.has_station(name):
            graph.register_station(name, _station_number(len(graph.station_to_number) + 1))
            graph.set_station_lines(name, lines)
        else:
            # Duplicate station entry: merge the line affiliations.
            graph.set_station_lines(name, graph.lines_of(name) + lines)

    listed = []     # (source number, dest number, distance, line) as declared
    seen = set()    # (source number, dest number, line) already present

    for conn in data["connections"]:
        src = str(conn.get("source", "")).strip()
        dst = str(conn.get("dest", "")).strip()
        line = str(conn.get("line", "")).strip()
        distance = conn.get("distance")
        if not src or not dst:
            raise DataLoadError(f"Connection has missing endpoints: {conn!r}")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise DataLoadError(f"Connection distance must be numeric: {conn!r}")

        for name in (src, dst):
            if not graph.has_station(name):
                graph.register_station(name, _station_number(len(graph.station_to_number) + 1))
                graph.set_station_lines(name, [line] if line else [])

        s_no = graph.number_of(src)
        d_no = graph.number_of(dst)
        key = (s_no, d_no, line)
        if key in seen:
            continue
        seen.add(key)
        listed.append((s_no, d_no, distance, line))
        graph.add_edge(Edge(s_no, d_no, distance, line))

    # Make every connection traversable in both directions.
    for s_no, d_no, distance, line in listed:
        reverse_key = (d_no, s_no, line)
        if reverse_key in seen:
            continue
        seen.add(reverse_key)
        graph.add_edge(Edge(d_no, s_no, distance, line))

    return graph
