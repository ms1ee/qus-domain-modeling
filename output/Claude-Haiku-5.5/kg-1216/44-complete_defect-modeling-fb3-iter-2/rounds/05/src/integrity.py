"""Data integrity checks for the subway network (used by --check_data)."""
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Tuple

# Representative main lines: (key, chinese aliases). Digit keys match "Line N" / "N号线" style names.
REQUIRED_MAIN_LINES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("1", ()), ("2", ()), ("4", ()), ("5", ()), ("6", ()), ("8", ()),
    ("10", ()), ("13", ()), ("14", ()), ("15", ()),
    ("changping", ("昌平",)), ("yizhuang", ("亦庄",)),
    ("fangshan", ("房山",)), ("airport", ("机场",)),
)

# Plausible inter-station distance bounds in meters (outside: warning).
MIN_PLAUSIBLE_DISTANCE_M = 50
MAX_PLAUSIBLE_DISTANCE_M = 10000


def line_matches(key: str, aliases: Tuple[str, ...], line_name: str) -> bool:
    """Return True if a line name corresponds to a required main line key."""
    text = str(line_name)
    if key.isdigit():
        if re.search(rf"(?<!\d){key}(?!\d)", text):
            return True
    elif key.casefold() in text.casefold():
        return True
    return any(alias in text for alias in aliases)


@dataclass
class IntegrityResult:
    """Outcome of a data integrity check."""

    passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked_at: datetime = field(default_factory=datetime.now)

    def format(self) -> str:
        """Human-readable multi-line summary."""
        lines = [
            f"Data integrity check at {self.checked_at:%Y-%m-%d %H:%M:%S}",
            f"Result: {'PASSED' if self.passed else 'FAILED'}",
        ]
        for err in self.errors:
            lines.append(f"  ERROR: {err}")
        for warn in self.warnings:
            lines.append(f"  WARNING: {warn}")
        if not self.errors and not self.warnings:
            lines.append("  No issues found.")
        return "\n".join(lines)


class DataIntegrityChecker:
    """Validates station coverage, connection integrity and distance accuracy."""

    def __init__(self):
        self.last_check_time = None
        self.passed = None

    def check(self, network) -> IntegrityResult:
        """Run all checks against a ``SubwayNetwork`` and return the result."""
        errors: List[str] = []
        warnings: List[str] = []
        raw = network.raw_data()
        stations = raw["stations"]
        connections = raw["connections"]

        self._check_stations(stations, errors, warnings)
        self._check_coverage(network, errors)
        self._check_connections(network, connections, errors)
        self._check_distances(connections, errors, warnings)
        self._check_connectivity(network, errors, warnings)
        warnings.extend(network.build_warnings)

        self.last_check_time = datetime.now()
        self.passed = not errors
        return IntegrityResult(passed=self.passed, errors=errors, warnings=warnings,
                               checked_at=self.last_check_time)

    @staticmethod
    def _check_stations(stations, errors, warnings) -> None:
        """Station names must be unique and each station should serve at least one line."""
        seen = set()
        for st in stations:
            name = st.get("name")
            if not name:
                errors.append("a station entry has no name")
                continue
            if name in seen:
                errors.append(f"duplicate station name '{name}'")
            seen.add(name)
            if not st.get("lines"):
                warnings.append(f"station '{name}' is not assigned to any line")

    @staticmethod
    def _check_coverage(network, errors) -> None:
        """Each representative main line must be present in the network."""
        all_lines = network.line_names()
        for key, aliases in REQUIRED_MAIN_LINES:
            if not any(line_matches(key, aliases, ln) for ln in all_lines):
                errors.append(f"main line '{key}' is not covered by the network data")

    @staticmethod
    def _check_connections(network, connections, errors) -> None:
        """Connection endpoints must exist and the line must serve both endpoints."""
        names = set(network.station_names())
        for conn in connections:
            src, dst, line = conn.get("source"), conn.get("dest"), conn.get("line")
            if src not in names or dst not in names:
                errors.append(f"connection {src} - {dst} references an unknown station")
                continue
            for end in (src, dst):
                if line not in network.lines_of_station(end):
                    errors.append(f"connection {src} - {dst} on '{line}' but '{end}' is not served by it")

    @staticmethod
    def _check_distances(connections, errors, warnings) -> None:
        """Distances must be positive integers within plausible bounds."""
        for conn in connections:
            dist = conn.get("distance")
            label = f"{conn.get('source')} - {conn.get('dest')}"
            if not isinstance(dist, (int, float)) or isinstance(dist, bool):
                errors.append(f"connection {label} has a non-numeric distance")
                continue
            if dist <= 0:
                errors.append(f"connection {label} has a non-positive distance {dist}")
            elif not MIN_PLAUSIBLE_DISTANCE_M <= dist <= MAX_PLAUSIBLE_DISTANCE_M:
                warnings.append(f"connection {label} distance {dist} m is outside the plausible range")

    @staticmethod
    def _check_connectivity(network, errors, warnings) -> None:
        """The network must be a single connected component; isolated stations are flagged."""
        graph = network.graph
        vertices = graph.vertices()
        if not vertices:
            errors.append("the network contains no stations")
            return
        for v in vertices:
            if not graph.neighbors(v):
                warnings.append(f"station '{network.get_name(v)}' has no connections")
        seen = {vertices[0]}
        queue = deque([vertices[0]])
        while queue:
            current = queue.popleft()
            for edge in graph.neighbors(current):
                if edge.dest not in seen:
                    seen.add(edge.dest)
                    queue.append(edge.dest)
        unreachable = [network.get_name(v) for v in vertices if v not in seen]
        if unreachable:
            sample = ", ".join(unreachable[:5])
            errors.append(f"{len(unreachable)} station(s) are not connected to the network (e.g. {sample})")
