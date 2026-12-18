"""Build the weighted subway graph from the raw dataset dictionary."""

from models import Edge, Graph


def build_graph(data):
    """Create a ``Graph`` from the dataset produced by ``data_loader``.

    Station numbers are assigned sequentially in the order stations are first
    seen. Stations referenced only by connections are registered automatically.
    A station's served lines are the union of its declared lines and the lines
    of connections touching it.

    Args:
        data: dict with ``stations`` and ``connections`` lists.

    Returns:
        Graph: The populated graph.

    Raises:
        ValueError: If a station name or connection is malformed.
    """
    graph = Graph()

    for entry in data.get("stations", []):
        name = _clean_name(entry.get("name"))
        if not graph.has_station(name):
            graph.add_station(name, graph.station_count)
        for line in entry.get("lines", []):
            graph.add_station_line(name, str(line).strip())

    for conn in data.get("connections", []):
        src = _clean_name(conn.get("source"))
        dst = _clean_name(conn.get("dest"))
        line = str(conn.get("line", "")).strip()
        if not line:
            raise ValueError(f"Connection {src} -> {dst} has no line name")
        distance = conn.get("distance")
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise ValueError(f"Connection {src} -> {dst} has a non-numeric distance")
        if distance <= 0:
            raise ValueError(f"Connection {src} -> {dst} has a non-positive distance")

        for name in (src, dst):
            if not graph.has_station(name):
                graph.add_station(name, graph.station_count)
            graph.add_station_line(name, line)

        graph.add_edge(
            Edge(
                graph.station_to_number[src],
                graph.station_to_number[dst],
                int(distance),
                line,
            )
        )
    return graph


def _clean_name(value):
    """Return a stripped station name or raise if it is empty/invalid."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Invalid station name: {value!r}")
    return value.strip()
