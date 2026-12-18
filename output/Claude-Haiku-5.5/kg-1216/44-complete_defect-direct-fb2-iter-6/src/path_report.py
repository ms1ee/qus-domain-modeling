"""Path summary generation, visualization and export.

The functions here turn a shortest-path result into a summary dictionary,
then render it either as human-readable console text or as JSON.
"""

import json
from typing import Dict, List, Optional

from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from pathfinding import NoPathError, PathfindingConfig, ShortestPath
from subway_network import SubwayNetwork


class QueryError(Exception):
    """Raised when path or fare calculation fails unexpectedly."""


def format_distance(distance_m: int) -> str:
    """Format a distance using meters for short trips and kilometers for long ones."""
    if distance_m < 1000:
        return f"{distance_m} m ({distance_m / 1000:.2f} km)"
    return f"{distance_m / 1000:.2f} km ({distance_m} m)"


def _build_segments(names: List[str], edges: List[Edge]):
    """Group consecutive edges by line and identify transfer stations.

    Returns:
        A tuple ``(segments, transfers)``.
    """
    segments: List[dict] = []
    transfers: List[dict] = []
    for index, edge in enumerate(edges):
        from_name = names[index]
        to_name = names[index + 1]
        if not segments or segments[-1]["line"] != edge.line:
            if segments:
                transfers.append(
                    {
                        "station": from_name,
                        "from_line": segments[-1]["line"],
                        "to_line": edge.line,
                    }
                )
            segments.append({"line": edge.line, "stations": [from_name], "distance_m": 0})
        segment = segments[-1]
        segment["stations"].append(to_name)
        segment["distance_m"] += edge.distance
    return segments, transfers


def build_path_summary(
    network: SubwayNetwork,
    start_name: str,
    end_name: str,
    config: Optional[PathfindingConfig] = None,
) -> Dict:
    """Compute the route between two stations and build a summary dictionary.

    Args:
        network: The subway network model.
        start_name: Official name of the starting station.
        end_name: Official name of the ending station.
        config: Pathfinding options. Defaults to shortest-distance mode.

    Returns:
        A dictionary with query information, the station sequence, distance
        (meters and kilometers), fare, estimated time, transfer details and
        involved lines.

    Raises:
        ValueError: If a station name is unknown.
        NoPathError: If no route satisfies the constraints.
        QueryError: If path or fare calculation fails unexpectedly.
    """
    if config is None:
        config = PathfindingConfig()

    source = network.get_station_number(start_name)
    target = network.get_station_number(end_name)
    if source is None:
        raise ValueError(f"Starting station '{start_name}' does not exist, please check the station name")
    if target is None:
        raise ValueError(f"Ending station '{end_name}' does not exist, please check the station name")

    try:
        search = ShortestPath(network.graph, source, config)
        numbers, edges = search.path_with_edges(target)
        distance = search.dist_to[target]
        transfer_count = search.get_transfer_count(target)
    except NoPathError:
        raise
    except Exception as exc:  # defensive: unexpected algorithm failure
        raise QueryError(f"Path calculation failed: {exc}") from exc

    try:
        fare = Sum_money(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Fare calculation failed: {exc}") from exc

    names = [network.number_to_name[number] for number in numbers]
    segments, transfers = _build_segments(names, edges)
    lines_involved: List[str] = []
    for segment in segments:
        if segment["line"] not in lines_involved:
            lines_involved.append(segment["line"])

    return {
        "query": {
            "start": names[0],
            "end": names[-1],
            "mode": config.mode,
            "max_transfers": config.max_transfers,
            "line_preference": list(config.preferred_lines),
        },
        "path": names,
        "distance_m": distance,
        "distance_km": round(distance / 1000, 2),
        "fare": fare,
        "estimated_time_min": estimated_time,
        "transfer_count": transfer_count,
        "transfer_stations": transfers,
        "lines": lines_involved,
        "segments": segments,
    }


def format_text(summary: Dict) -> str:
    """Render a path summary as console-formatted text."""
    query = summary["query"]
    separator = "=" * 60
    lines: List[str] = [
        separator,
        "Beijing Subway Fare Query Result",
        separator,
        f"Starting station : {query['start']}",
        f"Ending station   : {query['end']}",
        f"Query mode       : {query['mode']}",
        f"Max transfers    : {'unlimited' if query['max_transfers'] is None else query['max_transfers']}",
        f"Line preference  : {', '.join(query['line_preference']) if query['line_preference'] else 'none'}",
        "-" * 60,
        "Route summary",
        f"  Total distance   : {format_distance(summary['distance_m'])}",
        f"  Transfers        : {summary['transfer_count']}",
        f"  Lines involved   : {', '.join(summary['lines']) if summary['lines'] else 'none'}",
        f"  Estimated time   : {summary['estimated_time_min']:.2f} min",
        f"Fare: {summary['fare']} yuan",
        "-" * 60,
        "Line segments",
    ]

    if not summary["segments"]:
        lines.append("  (no travel required)")
    for index, segment in enumerate(summary["segments"], start=1):
        stops = len(segment["stations"]) - 1
        lines.append(
            f"  {index}. {segment['line']}: {stops} stop(s), {format_distance(segment['distance_m'])}"
        )
        lines.append("     " + " -> ".join(segment["stations"]))

    lines.append("Transfer stations")
    if not summary["transfer_stations"]:
        lines.append("  None")
    for transfer in summary["transfer_stations"]:
        lines.append(f"  - {transfer['station']}: {transfer['from_line']} -> {transfer['to_line']}")

    lines.append("Station sequence")
    for index, name in enumerate(summary["path"], start=1):
        lines.append(f"  {index:>3}. {name}")
    lines.append(separator)
    return "\n".join(lines)


def format_json(summary: Dict) -> str:
    """Render a path summary as a pretty-printed JSON document."""
    return json.dumps(summary, ensure_ascii=False, indent=2)
