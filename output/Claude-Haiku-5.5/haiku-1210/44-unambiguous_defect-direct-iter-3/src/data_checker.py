"""Data integrity checks for the subway network (triggered by --check_data)."""

from network import LINE_ALIASES, normalize_station_key

# Representative stations for the main lines. Missing entries are reported as
# warnings, while a missing main line is reported as an error.
REPRESENTATIVE_STATIONS = {
    "Line 1": ["苹果园", "西单", "天安门东", "国贸", "四惠"],
    "Line 2": ["西直门", "建国门", "前门"],
    "Line 4": ["北京南站", "北京动物园"],
    "Line 5": ["宋家庄", "东单", "北新桥"],
    "Line 6": ["海淀五路居", "车公庄"],
    "Line 8": ["鼓楼大街"],
    "Line 10": ["国贸", "西土城"],
    "Line 13": ["西直门", "大钟寺"],
    "Line 14": ["张郭庄"],
    "Line 15": ["望京西"],
    "Changping Line": ["西二旗"],
    "Yizhuang Line": ["亦庄火车站"],
    "Fangshan Line": ["郭公庄"],
    "Airport Line": ["东直门"],
}

MIN_SEGMENT_DISTANCE_METERS = 100
MAX_SEGMENT_DISTANCE_METERS = 10000


class DataCheckReport:
    """Collects errors, warnings and informational notes from the checks."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.notes = []

    def add_error(self, message):
        self.errors.append(message)

    def add_warning(self, message):
        self.warnings.append(message)

    def add_note(self, message):
        self.notes.append(message)

    def is_ok(self):
        """Return True if no errors were recorded."""
        return not self.errors

    def to_text(self):
        """Render the report as plain text."""
        lines = ["Data integrity check report", "=" * 40]
        lines.extend(f"[INFO] {note}" for note in self.notes)
        lines.extend(f"[WARNING] {msg}" for msg in self.warnings)
        lines.extend(f"[ERROR] {msg}" for msg in self.errors)
        lines.append("-" * 40)
        lines.append(f"Errors: {len(self.errors)}, Warnings: {len(self.warnings)}")
        lines.append("Result: PASSED" if self.is_ok() else "Result: FAILED")
        return "\n".join(lines)


def check_station_coverage(network, report):
    """Verify that main lines and representative stations are present."""
    report.add_note(f"Total stations: {len(network.station_to_number)}")
    report.add_note(f"Total connections: {len(network.connections)}")
    all_lines = set(network.line_names())
    for line, representatives in REPRESENTATIVE_STATIONS.items():
        if line not in all_lines:
            report.add_error(f"Main line '{line}' is not present in the network")
            continue
        for station in representatives:
            canonical = network.standardize_station_name(station)
            if canonical is None:
                report.add_warning(f"Representative station '{station}' of {line} is missing")
            elif line not in network.station_lines.get(canonical, []):
                report.add_warning(f"Station '{station}' is not recorded on {line}")
    for name, lines in network.station_lines.items():
        if not lines:
            report.add_warning(f"Station '{name}' is not served by any line")


def _connected_components(network):
    """Return the connected components of the graph as lists of station numbers."""
    graph = network.graph
    seen = set()
    components = []
    for node in graph.nodes():
        if node in seen:
            continue
        seen.add(node)
        stack = [node]
        component = []
        while stack:
            current = stack.pop()
            component.append(current)
            for edge in graph.adj(current):
                nxt = edge.other_end(current)
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        components.append(component)
    return components


def check_connection_integrity(network, report):
    """Verify connection references, duplicates, line consistency and connectivity."""
    declared = network.declared_station_names
    seen_pairs = set()
    for conn in network.connections:
        src, dst, line = conn["source"], conn["dest"], conn["line"]
        if src not in declared:
            report.add_error(f"Connection references undeclared station '{src}'")
        if dst not in declared:
            report.add_error(f"Connection references undeclared station '{dst}'")
        if src == dst:
            report.add_error(f"Self-loop connection at '{src}' on {line}")
            continue
        key = (frozenset((src, dst)), line)
        if key in seen_pairs:
            report.add_warning(f"Duplicate connection {src} - {dst} on {line}")
        seen_pairs.add(key)
        for name in (src, dst):
            if line not in network.station_lines.get(name, []):
                report.add_warning(f"'{name}' is not listed on line '{line}' in station data")

    graph = network.graph
    if graph.num_nodes() > 1:
        for name, number in network.station_to_number.items():
            if not graph.adj(number):
                report.add_warning(f"Station '{name}' has no connections")
            for line in network.station_lines.get(name, []):
                if not any(edge.line == line for edge in graph.adj(number)):
                    report.add_warning(f"Station '{name}' lists {line} but has no {line} connection")

    components = _connected_components(network)
    if len(components) > 1:
        sizes = sorted((len(c) for c in components), reverse=True)
        report.add_warning(
            f"Network is split into {len(components)} disconnected components (sizes: {sizes})"
        )


def check_distance_accuracy(network, report):
    """Verify distance values are positive integers within plausible ranges."""
    pair_distances = {}
    for conn in network.connections:
        distance = conn["distance"]
        label = f"{conn['source']} - {conn['dest']} on {conn['line']}"
        if isinstance(distance, bool) or not isinstance(distance, int):
            report.add_error(f"Distance of {label} is not an integer: {distance!r}")
            continue
        if distance <= 0:
            report.add_error(f"Distance of {label} must be positive, got {distance}")
            continue
        if distance < MIN_SEGMENT_DISTANCE_METERS:
            report.add_warning(f"Distance of {label} is suspiciously short ({distance} m)")
        if distance > MAX_SEGMENT_DISTANCE_METERS:
            report.add_warning(f"Distance of {label} is suspiciously long ({distance} m)")
        if conn["source"] != conn["dest"]:
            key = frozenset((conn["source"], conn["dest"]))
            pair_distances.setdefault(key, set()).add(distance)
    for key, values in pair_distances.items():
        if len(values) > 1:
            names = " - ".join(sorted(key))
            report.add_warning(f"Inconsistent distances between {names}: {sorted(values)}")


def run_data_check(network) -> DataCheckReport:
    """Run all integrity checks and return the combined report."""
    report = DataCheckReport()
    check_station_coverage(network, report)
    check_connection_integrity(network, report)
    check_distance_accuracy(network, report)
    return report
