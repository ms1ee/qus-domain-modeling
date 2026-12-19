"""Data management: integrity checks and in-memory update operations.

All update operations work on the raw dataset dict (the content of
subway_data.json). Call ``save`` to persist the changes.
"""

from collections import deque

from data_loader import DATA_FILE_PATH, save_subway_data

REQUIRED_MAIN_LINES = [
    "Line 1", "Line 2", "Line 4", "Line 5", "Line 6", "Line 8", "Line 10",
    "Line 13", "Line 14", "Line 15", "Changping Line", "Yizhuang Line",
    "Fangshan Line", "Airport Line",
]

# Plausible distance range (metres) between adjacent stations.
MIN_PLAUSIBLE_DISTANCE = 100
MAX_PLAUSIBLE_DISTANCE = 5000


class IntegrityReport:
    """Collected results of a data integrity check."""

    def __init__(self):
        self.errors = []
        self.warnings = []
        self.info_messages = []

    @property
    def ok(self):
        """True when no errors were found (warnings are allowed)."""
        return not self.errors

    def error(self, message):
        self.errors.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def info(self, message):
        self.info_messages.append(message)

    def format(self):
        status = "PASSED" if self.ok else "FAILED"
        lines = [f"Data integrity check: {status}"]
        for message in self.info_messages:
            lines.append(f"  [info] {message}")
        for message in self.warnings:
            lines.append(f"  [warning] {message}")
        for message in self.errors:
            lines.append(f"  [error] {message}")
        if not self.warnings and not self.errors:
            lines.append("  No problems found.")
        return "\n".join(lines)


class DataManager:
    """Integrity checking and update operations on the subway dataset."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise TypeError("data must be a dict")
        self.data = data

    # ------------------------------------------------------------------
    # Integrity checks
    # ------------------------------------------------------------------
    def check_integrity(self):
        """Run coverage, connection and distance checks and return an IntegrityReport."""
        report = IntegrityReport()
        stations = self.data.get("stations", [])
        connections = self.data.get("connections", [])
        if not isinstance(stations, list) or not isinstance(connections, list):
            report.error("'stations' and 'connections' must be lists")
            return report

        # --- Station data ---------------------------------------------
        station_lines = {}
        for idx, st in enumerate(stations):
            name = st.get("name") if isinstance(st, dict) else None
            if not isinstance(name, str) or not name.strip():
                report.error(f"station entry #{idx} has no valid name")
                continue
            if name in station_lines:
                report.error(f"duplicate station name '{name}'")
                continue
            lines = st.get("lines", [])
            if not isinstance(lines, list) or not lines:
                report.warning(f"station '{name}' has no lines")
                station_lines[name] = set()
            else:
                station_lines[name] = set(lines)

        all_lines = set()
        for ls in station_lines.values():
            all_lines |= ls
        for conn in connections:
            if isinstance(conn, dict) and isinstance(conn.get("line"), str):
                all_lines.add(conn["line"])

        # --- Coverage of main lines -----------------------------------
        for line in REQUIRED_MAIN_LINES:
            served = [n for n, ls in station_lines.items() if line in ls]
            if not served:
                report.warning(f"main line '{line}' has no stations in the dataset")
            elif len(served) < 2:
                report.warning(f"main line '{line}' has only {len(served)} station(s)")

        report.info(
            f"{len(station_lines)} stations, {len(connections)} connections, "
            f"{len(all_lines)} lines"
        )

        # --- Connections and distances --------------------------------
        adjacency = {}
        pair_distance = {}
        for idx, conn in enumerate(connections):
            label = f"connection #{idx}"
            if not isinstance(conn, dict):
                report.error(f"{label} is not an object")
                continue
            missing = [k for k in ("source", "dest", "distance", "line") if k not in conn]
            if missing:
                report.error(f"{label} missing fields: {', '.join(missing)}")
                continue

            src, dst = conn["source"], conn["dest"]
            line, dist = conn["line"], conn["distance"]
            label = f"{label} ({src} - {dst}, {line})"

            valid = True
            for endpoint in (src, dst):
                if endpoint not in station_lines:
                    report.error(f"{label}: station '{endpoint}' is not in the station list")
                    valid = False
                elif line not in station_lines[endpoint]:
                    report.error(f"{label}: station '{endpoint}' is not listed on line '{line}'")
                    valid = False

            if isinstance(dist, bool) or not isinstance(dist, int) or dist <= 0:
                report.error(f"{label}: distance must be a positive integer (metres)")
                valid = False
            elif not (MIN_PLAUSIBLE_DISTANCE <= dist <= MAX_PLAUSIBLE_DISTANCE):
                report.warning(
                    f"{label}: distance {dist} m is outside the plausible range "
                    f"{MIN_PLAUSIBLE_DISTANCE}-{MAX_PLAUSIBLE_DISTANCE} m"
                )

            if not valid:
                continue

            key = (min(src, dst), max(src, dst), line)
            if key in pair_distance:
                if pair_distance[key] != dist:
                    report.warning(
                        f"{label}: inconsistent distances for the same segment "
                        f"({pair_distance[key]} m vs {dist} m)"
                    )
                else:
                    report.warning(f"{label}: duplicate connection")
            else:
                pair_distance[key] = dist

            adjacency.setdefault(src, set()).add(dst)
            adjacency.setdefault(dst, set()).add(src)

        # --- Connectivity ---------------------------------------------
        if station_lines:
            start = next(iter(station_lines))
            visited = {start}
            queue = deque([start])
            while queue:
                node = queue.popleft()
                for nxt in adjacency.get(node, ()):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)
            unreached = [n for n in station_lines if n not in visited]
            if unreached:
                sample = ", ".join(unreached[:5])
                report.warning(
                    f"{len(unreached)} station(s) are not connected to the network "
                    f"(e.g. {sample})"
                )
        return report

    # ------------------------------------------------------------------
    # Update operations
    # ------------------------------------------------------------------
    def _find_station(self, name):
        for st in self.data.get("stations", []):
            if st.get("name") == name:
                return st
        return None

    def add_line(self, line_name, station_names, distances):
        """Add a new line.

        Args:
            line_name: name of the new line (must not exist yet).
            station_names: ordered list of station names on the line.
            distances: list of distances (metres) between consecutive stations.
        Stations not yet in the dataset are created; existing ones gain the line.
        """
        line_name = str(line_name).strip()
        if not line_name:
            raise ValueError("line name must not be empty")
        for conn in self.data.get("connections", []):
            if conn.get("line") == line_name:
                raise ValueError(f"line '{line_name}' already exists")
        for st in self.data.get("stations", []):
            if line_name in st.get("lines", []):
                raise ValueError(f"line '{line_name}' already exists")
        if len(station_names) < 2:
            raise ValueError("a line needs at least two stations")
        if len(set(station_names)) != len(station_names):
            raise ValueError("station sequence contains duplicates")
        if len(distances) != len(station_names) - 1:
            raise ValueError("distances must have one entry per consecutive station pair")
        for d in distances:
            if isinstance(d, bool) or not isinstance(d, int) or d <= 0:
                raise ValueError("distances must be positive integers (metres)")

        for name in station_names:
            st = self._find_station(name)
            if st is None:
                self.data.setdefault("stations", []).append({"name": name, "lines": [line_name]})
            elif line_name not in st.setdefault("lines", []):
                st["lines"].append(line_name)

        connections = self.data.setdefault("connections", [])
        for i, d in enumerate(distances):
            connections.append({
                "source": station_names[i],
                "dest": station_names[i + 1],
                "distance": int(d),
                "line": line_name,
            })

    def modify_station(self, old_name, new_name=None, add_lines=(), remove_lines=()):
        """Rename a station and/or change its lines. Returns the resulting name."""
        st = self._find_station(old_name)
        if st is None:
            raise ValueError(f"station '{old_name}' does not exist")

        result_name = old_name
        if new_name and new_name != old_name:
            if self._find_station(new_name) is not None:
                raise ValueError(f"station '{new_name}' already exists")
            st["name"] = new_name
            for conn in self.data.get("connections", []):
                if conn.get("source") == old_name:
                    conn["source"] = new_name
                if conn.get("dest") == old_name:
                    conn["dest"] = new_name
            result_name = new_name

        lines = st.setdefault("lines", [])
        for line in add_lines:
            if line not in lines:
                lines.append(line)
        for line in remove_lines:
            if line in lines:
                lines.remove(line)
        return result_name

    def update_distance(self, source, dest, distance, line=None):
        """Update the distance of the connection(s) between two stations.

        Returns the number of connections updated. Raises ValueError if none match.
        """
        if isinstance(distance, bool) or not isinstance(distance, int) or distance <= 0:
            raise ValueError("distance must be a positive integer (metres)")
        count = 0
        for conn in self.data.get("connections", []):
            pair = {conn.get("source"), conn.get("dest")}
            if pair == {source, dest} and (line is None or conn.get("line") == line):
                conn["distance"] = distance
                count += 1
        if count == 0:
            raise ValueError(f"no connection found between '{source}' and '{dest}'")
        return count

    def save(self, path=DATA_FILE_PATH):
        """Persist the dataset to ``path``."""
        save_subway_data(self.data, path)
