"""Data integrity checks for the raw subway dataset."""

from collections import deque

# Main lines that must be represented in the dataset.
MAIN_LINES = (
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
)

# Representative stations that should be present in the network.
REPRESENTATIVE_STATIONS = ("Pingguoyuan", "Xizhimen", "Dongzhimen", "Sihui")

# Plausible range for distances between adjacent stations (meters).
DISTANCE_MIN_M = 50
DISTANCE_MAX_M = 10000


class IntegrityReport:
    """Collects errors (must be fixed) and warnings (should be reviewed)."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    @property
    def is_ok(self) -> bool:
        return not self.errors

    def format(self) -> str:
        lines = ["Data integrity check"]
        lines.append(f"  Errors:   {len(self.errors)}")
        for item in self.errors:
            lines.append(f"    [ERROR] {item}")
        lines.append(f"  Warnings: {len(self.warnings)}")
        for item in self.warnings:
            lines.append(f"    [WARN]  {item}")
        lines.append("  Result: " + ("PASSED" if self.is_ok else "FAILED"))
        return "\n".join(lines)


def check_integrity(data: dict) -> IntegrityReport:
    """Run coverage, connection and distance checks on the raw dataset."""
    report = IntegrityReport()
    stations = data.get("stations", [])
    connections = data.get("connections", [])

    # ---- station data
    station_lines = {}
    for st in stations:
        name = st.get("name")
        if not name:
            report.errors.append("station entry without a name")
            continue
        if name in station_lines:
            report.errors.append(f"duplicate station name '{name}'")
            continue
        station_lines[name] = list(st.get("lines", []))

    all_lines = set()
    for lines in station_lines.values():
        all_lines.update(lines)

    for line in MAIN_LINES:
        if line not in all_lines:
            report.warnings.append(f"main line '{line}' has no stations in the dataset")
    for rep in REPRESENTATIVE_STATIONS:
        if rep not in station_lines:
            report.warnings.append(f"representative station '{rep}' is missing")

    # ---- connection data
    directed = set()
    lines_with_connections = set()
    for idx, conn in enumerate(connections):
        label = f"connection #{idx}"
        try:
            src = conn["source"]
            dst = conn["dest"]
            line = conn["line"]
            dist = conn["distance"]
        except (KeyError, TypeError):
            report.errors.append(f"{label} is missing required fields")
            continue

        lines_with_connections.add(line)
        if src not in station_lines:
            report.errors.append(f"{label}: source station '{src}' is not defined")
        if dst not in station_lines:
            report.errors.append(f"{label}: destination station '{dst}' is not defined")
        if src == dst:
            report.errors.append(f"{label}: source and destination are the same ('{src}')")

        if not isinstance(dist, int) or isinstance(dist, bool) or dist <= 0:
            report.errors.append(f"{label}: distance must be a positive integer, got {dist!r}")
        elif dist < DISTANCE_MIN_M or dist > DISTANCE_MAX_M:
            report.warnings.append(
                f"{label}: distance {dist} m between '{src}' and '{dst}' is outside "
                f"the plausible range {DISTANCE_MIN_M}-{DISTANCE_MAX_M} m"
            )

        if src in station_lines and line not in station_lines[src]:
            report.warnings.append(f"{label}: '{src}' is not listed on line '{line}'")
        if dst in station_lines and line not in station_lines[dst]:
            report.warnings.append(f"{label}: '{dst}' is not listed on line '{line}'")

        if (src, dst) in directed:
            report.errors.append(f"duplicate connection '{src}' -> '{dst}'")
        directed.add((src, dst))

    # Bidirectional relationship check.
    for src, dst in sorted(directed):
        if (dst, src) not in directed:
            report.warnings.append(f"one-way connection '{src}' -> '{dst}' (no reverse link)")

    for line in sorted(all_lines):
        if line not in lines_with_connections:
            report.warnings.append(f"line '{line}' has no connections")

    # ---- connectivity (undirected view)
    if station_lines:
        adjacency = {name: set() for name in station_lines}
        for src, dst in directed:
            if src in adjacency and dst in adjacency:
                adjacency[src].add(dst)
                adjacency[dst].add(src)
        seen = set()
        components = 0
        for start in adjacency:
            if start in seen:
                continue
            components += 1
            queue = deque([start])
            seen.add(start)
            while queue:
                node = queue.popleft()
                for nxt in adjacency[node]:
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
        if components > 1:
            report.errors.append(f"network is disconnected: {components} components found")

    return report
