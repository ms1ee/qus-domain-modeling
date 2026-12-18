"""Query orchestration: runs the path search and assembles the query result."""

from dataclasses import dataclass, field
from typing import List, Optional

from models import Path, TransferInfo
from network import SubwayNetwork
from path_report import PathSummary, summarize_path
from pathfinding import PathfindingConfig, ShortestPath


class PathNotFoundError(Exception):
    """Raised when no route exists between two stations under the constraints."""


@dataclass
class QueryResult:
    """Everything produced by one query, ready for rendering."""

    start: str
    end: str
    mode: str
    path: Path
    summary: PathSummary
    max_transfers: Optional[int] = None
    preferred_lines: List[str] = field(default_factory=list)


def build_path(network: SubwayNetwork, search: ShortestPath, target: int) -> Path:
    """Convert the search result for ``target`` into a Path with transfer details."""
    nodes, edges = search.path_with_edges(target)
    names = [network.number_to_station[n].name for n in nodes]
    total = sum(e.distance for e in edges)

    involved: List[str] = []
    for edge in edges:
        if edge.line not in involved:
            involved.append(edge.line)

    transfers: List[TransferInfo] = []
    for i in range(1, len(edges)):
        if edges[i - 1].line != edges[i].line:
            transfers.append(TransferInfo(names[i], [edges[i - 1].line, edges[i].line]))

    return Path(
        stations=names,
        edges=edges,
        total_distance_m=total,
        transfer_count=search.get_transfer_count(target),
        involved_lines=involved,
        transfers=transfers,
    )


def run_query(network: SubwayNetwork, start: str, end: str,
              config: PathfindingConfig) -> QueryResult:
    """Compute the optimal route between two official station names.

    Raises:
        ValueError: if start and end are the same station.
        KeyError: if a station name is unknown.
        PathNotFoundError: if no route satisfies the constraints.
    """
    if start == end:
        raise ValueError("Starting station cannot be the same as the ending station")
    src = network.get_number(start)
    dst = network.get_number(end)
    search = ShortestPath(network.graph, src, config)
    if not search.has_path_to(dst):
        raise PathNotFoundError(
            f"No route found from '{start}' to '{end}' under the current settings")
    path = build_path(network, search, dst)
    summary = summarize_path(path)
    return QueryResult(
        start=start,
        end=end,
        mode=config.mode,
        path=path,
        summary=summary,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
    )
