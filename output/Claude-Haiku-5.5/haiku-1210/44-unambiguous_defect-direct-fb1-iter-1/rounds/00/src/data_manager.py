"""
Data integrity checks for the subway network.

Checks performed:
- Station coverage: representative stations of the main lines are present.
- Connection integrity: endpoints exist, lines are registered at both ends,
  no duplicate connections, and every line forms a connected chain.
- Distance accuracy: distances are positive and within plausible bounds.
"""

from collections import defaultdict, deque
from dataclasses import dataclass, field

# Representative stations for the main lines used by the coverage check.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "天安门西", "国贸"],
    "Line 2": ["西直门", "前门", "建国门"],
    "Line 4": ["北京南站"],
    "Line 5": ["天通苑北"],
    "Line 6": ["车公庄"],
    "Line 8": ["奥林匹克公园"],
    "Line 10": ["芍药居"],
    "Line 13": ["西直门"],
    "Line 15": ["望京西"],
    "Changping Line": ["西二旗"],
    "Yizhuang Line": ["亦庄桥"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["T3航站楼"],
}

MIN_PLAUSIBLE_DISTANCE_M = 100
MAX_PLAUSIBLE_DISTANCE_M = 5000


@dataclass
class IntegrityReport:
    """Collected results of an integrity check."""
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors


def check_station_coverage(network, report):
    """Verify that the network covers the representative stations of main lines."""
    if not network.station_to_number:
        report.errors.append("network contains no stations")
        return
    known_lines = set(network.all_lines())
    for line, representatives in REPRESENTATIVE_STATIONS.items():
        if line not in known_lines:
            report.warnings.append(f"main line '{line}' is not present in the network")
            continue
        for station in representatives:
            if not network.has_station(station):
                report.warnings.append(
                    f"representative station '{station}' of {line} is missing")
            elif line not in network.lines_of(station):
                report.warnings.append(
                    f"station '{station}' is not registered on {line}")
            else:
                report.notes.append(f"representative station '{station}' on {line} present")
    for name in network.station_names():
        if not network.graph.adj(network.get_number(name)):
            report.warnings.append(f"station '{name}' has no connections")


def check_connection_integrity(network, report):
    """Verify the structure of the connections between stations."""
    graph = network.graph
    seen = set()
    for edge in graph.edges():
        if not graph.has_vertex(edge.source) or not graph.has_vertex(edge.dest):
            report.errors.append(f"connection on line '{edge.line}' references unknown station")
            continue
        src_name = network.get_name(edge.source)
        dst_name = network.get_name(edge.dest)
        key = (min(edge.source, edge.dest), max(edge.source, edge.dest), edge.line)
        if key in seen:
            report.warnings.append(
                f"duplicate connection {src_name} - {dst_name} on line '{edge.line}'")
        seen.add(key)
        for name in (src_name, dst_name):
            if edge.line not in graph.get_station_lines(name):
                report.errors.append(
                    f"station '{name}' is not registered on line '{edge.line}'")

    # Each line must form a single connected chain of stations.
    adjacency = defaultdict(lambda: defaultdict(set))
    for edge in graph.edges():
        a = network.get_name(edge.source)
        b = network.get_name(edge.dest)
        adjacency[edge.line][a].add(b)
        adjacency[edge.line][b].add(a)
    for line, graph_adj in adjacency.items():
        nodes = list(graph_adj.keys())
        if not nodes:
            continue
        visited = {nodes[0]}
        queue = deque([nodes[0]])
        while queue:
            current = queue.popleft()
            for nxt in graph_adj[current]:
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        if len(visited) != len(nodes):
            report.warnings.append(f"line '{line}' is not a single connected chain")


def check_distance_accuracy(network, report):
    """Verify that connection distances are positive and plausible."""
    for edge in network.graph.edges():
        src_name = network.get_name(edge.source)
        dst_name = network.get_name(edge.dest)
        label = f"{src_name} - {dst_name} on line '{edge.line}'"
        if edge.distance <= 0:
            report.errors.append(f"non-positive distance {edge.distance} m for {label}")
        elif edge.distance < MIN_PLAUSIBLE_DISTANCE_M or edge.distance > MAX_PLAUSIBLE_DISTANCE_M:
            report.warnings.append(f"unusual distance {edge.distance} m for {label}")


def run_integrity_check(network):
    """Run all integrity checks and return an IntegrityReport."""
    report = IntegrityReport()
    check_station_coverage(network, report)
    check_connection_integrity(network, report)
    check_distance_accuracy(network, report)
    return report


def format_integrity_report(report):
    """Render an IntegrityReport as console text."""
    lines = ["Data integrity check", "=" * 40]
    lines.append(f"Errors: {len(report.errors)}")
    for item in report.errors:
        lines.append(f"  [ERROR] {item}")
    lines.append(f"Warnings: {len(report.warnings)}")
    for item in report.warnings:
        lines.append(f"  [WARN] {item}")
    lines.append(f"Notes: {len(report.notes)}")
    for item in report.notes:
        lines.append(f"  [OK] {item}")
    lines.append("=" * 40)
    lines.append("Result: PASSED" if report.ok else "Result: FAILED")
    return "\n".join(lines)
