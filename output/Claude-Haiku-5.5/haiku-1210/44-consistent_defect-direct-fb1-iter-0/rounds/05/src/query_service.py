"""Query orchestration: input parsing, station resolution, path and fare computation."""

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

try:
    from .fare_calculator import Sum_money, calculate_estimated_time
    from .network import StationNotFoundError, SubwayNetwork
    from .pathfinding import PathfindingConfig, PathNotFoundError, find_path
except ImportError:
    from fare_calculator import Sum_money, calculate_estimated_time
    from network import StationNotFoundError, SubwayNetwork
    from pathfinding import PathfindingConfig, PathNotFoundError, find_path

INPUT_FORMAT_MESSAGE = "Input format incorrect, please use 'Starting Station; Ending Station' format"


class QueryError(Exception):
    """User-facing error for a failed query."""


@dataclass
class QueryResult:
    """Complete result of a fare query, ready for rendering."""

    start_input: str
    end_input: str
    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    station_names: List[str]
    segments: List[Tuple[str, List[str]]]
    transfer_details: List[Tuple[str, str, str]]
    lines_involved: List[str]
    distance: int
    transfer_count: int
    fare: int
    estimated_time: float
    notes: List[str] = field(default_factory=list)

    def station_names_end_to_start(self) -> List[str]:
        """Return the station sequence from the end station back to the start station."""
        return list(reversed(self.station_names))


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' input (a comma is also accepted).

    Raises:
        QueryError: If the input does not contain exactly two non-empty names.
    """
    parts = [p.strip() for p in re.split(r"[;,]", text)]
    if len(parts) != 2 or not all(parts):
        raise QueryError(INPUT_FORMAT_MESSAGE)
    return parts[0], parts[1]


class FareQueryService:
    """Runs fare queries against a ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def resolve_station(self, name: str, role: str) -> Tuple[str, Optional[str]]:
        """Resolve a station name, returning ``(official_name, note)``.

        ``note`` is set when the name was matched to the nearest station.
        """
        try:
            official, exact = self.network.resolve(name)
        except StationNotFoundError as exc:
            raise QueryError(
                f"{role} station '{name}' does not exist, please check the station name"
            ) from exc
        note = None
        if not exact:
            note = f"{role} station '{name}' was matched to the nearest station '{official}'"
        return official, note

    def query_text(self, text: str, config: Optional[PathfindingConfig] = None) -> QueryResult:
        """Parse a raw 'Start; End' line and run the query."""
        start, end = parse_query_input(text)
        return self.query(start, end, config)

    def query(self, start_input: str, end_input: str, config: Optional[PathfindingConfig] = None) -> QueryResult:
        """Run a full query: resolve stations, compute route, fare and summary.

        Raises:
            QueryError: On any user-facing problem or calculation failure.
        """
        config = config if config is not None else PathfindingConfig()
        start_station, note1 = self.resolve_station(start_input, "Starting")
        end_station, note2 = self.resolve_station(end_input, "Ending")
        notes = [n for n in (note1, note2) if n]

        if start_station == end_station:
            raise QueryError("Starting station cannot be the same as the ending station")

        known_lines = set(self.network.all_lines())
        for line in config.preferred_lines:
            if line not in known_lines:
                notes.append(f"line preference '{line}' is not a known line and has no effect")

        try:
            path = find_path(
                self.network.graph,
                self.network.station_number(start_station),
                self.network.station_number(end_station),
                config,
            )
        except PathNotFoundError as exc:
            raise QueryError(str(exc)) from exc
        except (ValueError, KeyError, IndexError) as exc:
            raise QueryError(f"path calculation error: {exc}") from exc

        names = [self.network.station_name(n) for n in path.stations]
        segments = [
            (line, [self.network.station_name(n) for n in stations])
            for line, stations in path.segments()
        ]
        transfers = [
            (self.network.station_name(n), from_line, to_line)
            for n, from_line, to_line in path.transfer_stations()
        ]

        try:
            fare = Sum_money(path.distance)
            estimated = calculate_estimated_time(path.distance, path.transfers)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"fare calculation error: {exc}") from exc

        return QueryResult(
            start_input=start_input,
            end_input=end_input,
            start_station=start_station,
            end_station=end_station,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=config.preferred_lines[0] if config.preferred_lines else None,
            station_names=names,
            segments=segments,
            transfer_details=transfers,
            lines_involved=path.lines_used(),
            distance=path.distance,
            transfer_count=path.transfers,
            fare=fare,
            estimated_time=estimated,
            notes=notes,
        )
