"""Data management: loading, updating and integrity checking of the subway network."""
from __future__ import annotations

import datetime
import re
from collections import deque
from typing import Dict, List, Optional, Sequence, Tuple

from data_loader import DATA_FILE_PATH, load_subway_data
from network import SubwayNetwork, normalize_text

# Representative stations for each main line, used for coverage checks.
MAIN_LINE_REPRESENTATIVES: Dict[str, Tuple[str, ...]] = {
    "Line 1": ("苹果园", "西单", "国贸", "四惠东"),
    "Line 2": ("西直门", "东直门", "建国门", "前门"),
    "Line 4": ("安河桥北", "海淀黄庄", "北京南站"),
    "Line 5": ("天通苑北", "北新桥", "宋家庄"),
    "Line 6": ("海淀五路居", "南锣鼓巷"),
    "Line 8": ("朱辛庄", "鼓楼大街"),
    "Line 10": ("国贸", "巴沟"),
    "Line 13": ("西直门", "回龙观"),
    "Line 14": ("张郭庄", "东风北桥"),
    "Line 15": ("望京西", "俸伯"),
    "Changping Line": ("南邵", "昌平西山口"),
    "Yizhuang Line": ("宋家庄", "亦庄火车站"),
    "Fangshan Line": ("郭公庄", "阎村东"),
    "Airport Line": ("T3航站楼", "东直门"),
}

MIN_REASONABLE_DISTANCE_M = 100
MAX_REASONABLE_DISTANCE_M = 10000


def line_key(name: str) -> str:
    """Map a line name variant (e.g. 'Line 1', '1号线') to a canonical key."""
    text = normalize_text(name).lower()
    match = re.search(r"(\d+)", text)
    if match and ("line" in text or "号线" in text or text.isdigit()):
        return f"line{int(match.group(1))}"
    if "changping" in text or "昌平" in text:
        return "changping"
    if "yizhuang" in text or "亦庄" in text:
        return "yizhuang"
    if "fangshan" in text or "房山" in text:
        return "fangshan"
    if "airport" in text or "机场" in text:
        return "airport"
    return text


class DataIntegrityChecker:
    """Runs coverage, connection and distance checks on a SubwayNetwork.

    Attributes:
        is_passed: True if the last check found no errors.
        errors: Error messages from the last check.
        warnings: Warning messages from the last check.
    """

    def __init__(self) -> None:
        self.is_passed = False
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def check(self, network: SubwayNetwork) -> bool:
        self.errors = []
        self.warnings = []
        self._check_coverage(network)
        self._check_connections(network)
        self._check_distances(network)
        self.is_passed = not self.errors
        return self.is_passed

    def _check_coverage(self, network: SubwayNetwork) -> None:
        present = {line_key(line) for line in network.line_names()}
        for line, stations in MAIN_LINE_REPRESENTATIVES.items():
            if line_key(line) not in present:
                self.errors.append(f"main line '{line}' is missing from the network")
                continue
            for station in stations:
                if not network.has_station(station):
                    self.warnings.append(
                        f"representative station '{station}' of '{line}' is missing")

    def _check_connections(self, network: SubwayNetwork) -> None:
        graph = network.graph
        for name in network.station_names():
            if not graph.adj(network.number_of(name)):
                self.errors.append(f"station '{name}' has no connections")

        seen_pairs = set()
        for conn in network.connections():
            src, dst, line = str(conn["source"]), str(conn["dest"]), str(conn["line"])
            if src == dst:
                self.errors.append(f"self-loop connection at station '{src}' on '{line}'")
                continue
            for station in (src, dst):
                if line not in network.station_lines(station):
                    self.errors.append(
                        f"connection on '{line}' touches '{station}', which is not served by that line")
            key = (frozenset((src, dst)), line)
            if key in seen_pairs:
                self.warnings.append(f"duplicate connection {src} - {dst} on '{line}'")
            seen_pairs.add(key)

        unreachable = self._unreachable_stations(network)
        if unreachable:
            self.errors.append(
                f"{len(unreachable)} station(s) not connected to the main network: "
                + ", ".join(unreachable[:10]))

    @staticmethod
    def _unreachable_stations(network: SubwayNetwork) -> List[str]:
        nodes = network.graph.nodes()
        if not nodes:
            return []
        seen = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            vertex = queue.popleft()
            for edge in network.graph.adj(vertex):
                other = edge.other(vertex)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        return [network.name_of(n) for n in nodes if n not in seen]

    def _check_distances(self, network: SubwayNetwork) -> None:
        for conn in network.connections():
            distance = conn["distance"]
            label = f"{conn['source']} - {conn['dest']} on '{conn['line']}'"
            if not isinstance(distance, int) or distance <= 0:
                self.errors.append(f"invalid distance {distance!r} for {label}")
            elif distance < MIN_REASONABLE_DISTANCE_M or distance > MAX_REASONABLE_DISTANCE_M:
                self.warnings.append(f"suspicious distance {distance} m for {label}")

    def report(self) -> str:
        status = "PASSED" if self.is_passed else "FAILED"
        lines = [f"Data integrity check: {status}"]
        for message in self.errors:
            lines.append(f"  [ERROR] {message}")
        for message in self.warnings:
            lines.append(f"  [WARNING] {message}")
        if not self.errors and not self.warnings:
            lines.append("  No issues found.")
        return "\n".join(lines)


class DataManager:
    """Owns the subway network and provides load and update operations.

    Attributes:
        data_source_path: Path of the dataset file.
        last_updated: ISO timestamp of the last load or modification.
        network: The loaded SubwayNetwork, or None before load() is called.
        checker: The DataIntegrityChecker used by validate().
    """

    def __init__(self, data_source_path: str = DATA_FILE_PATH) -> None:
        self.data_source_path = data_source_path
        self.last_updated = ""
        self.network: Optional[SubwayNetwork] = None
        self.checker = DataIntegrityChecker()

    @staticmethod
    def _now() -> str:
        return datetime.datetime.now().isoformat(timespec="seconds")

    def load(self) -> SubwayNetwork:
        data = load_subway_data(self.data_source_path)
        self.network = SubwayNetwork(data)
        self.last_updated = self._now()
        return self.network

    def _require_network(self) -> SubwayNetwork:
        if self.network is None:
            raise RuntimeError("data has not been loaded; call load() first")
        return self.network

    def validate(self) -> bool:
        return self.checker.check(self._require_network())

    def add_line(self, line_name: str, station_names: Sequence[str],
                 distances: Sequence[int]) -> None:
        self._require_network().add_line(line_name, station_names, distances)
        self.last_updated = self._now()

    def update_station(self, name: str, new_name: Optional[str] = None,
                       lines: Optional[Sequence[str]] = None) -> str:
        final = self._require_network().update_station(name, new_name, lines)
        self.last_updated = self._now()
        return final

    def update_distance(self, station_a: str, station_b: str, distance: int,
                        line: Optional[str] = None) -> int:
        count = self._require_network().update_distance(station_a, station_b, distance, line)
        self.last_updated = self._now()
        return count
