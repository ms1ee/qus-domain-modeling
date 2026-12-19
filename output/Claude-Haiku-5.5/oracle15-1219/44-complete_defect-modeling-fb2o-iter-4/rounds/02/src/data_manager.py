"""Data update helpers for the subway network.

These functions modify the loaded subway data dictionary in place and can
persist it back to ``subway_data.json``. Supported operations:
  * adding a new line with its stations and distances
  * modifying station information (rename or replace line membership)
  * updating the distance between two adjacent stations
"""

from __future__ import annotations

import json
from typing import List, Optional, Sequence

from data_loader import DATA_FILE_PATH
from models import clean_name, normalize_line


def _find_station(data: dict, name: str) -> Optional[dict]:
    target = clean_name(name)
    for station in data.get("stations", []):
        if clean_name(station.get("name")) == target:
            return station
    return None


def _validate_distance(distance) -> int:
    if isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    try:
        value = int(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number of meters") from exc
    if value <= 0:
        raise ValueError("distance must be positive")
    return value


def add_line(
    data: dict,
    line_name: str,
    station_names: Sequence[str],
    distances: Sequence[int],
) -> None:
    """Add a new line served by ``station_names`` with consecutive ``distances``.

    Unknown stations are created. Raises ValueError for invalid input or when
    the line already exists.
    """
    line = clean_name(line_name)
    if not line:
        raise ValueError("line name must not be empty")
    names = [clean_name(name) for name in station_names]
    if len(names) < 2:
        raise ValueError("a line needs at least two stations")
    if any(not name for name in names):
        raise ValueError("station names must not be empty")
    if len(distances) != len(names) - 1:
        raise ValueError("number of distances must be one less than the number of stations")
    for conn in data.get("connections", []):
        if normalize_line(conn.get("line")) == normalize_line(line):
            raise ValueError(f"line '{line}' already exists")
    checked = [_validate_distance(d) for d in distances]

    for name in names:
        station = _find_station(data, name)
        if station is None:
            data.setdefault("stations", []).append({"name": name, "lines": [line]})
        elif line not in station.setdefault("lines", []):
            station["lines"].append(line)

    for index, distance in enumerate(checked):
        data.setdefault("connections", []).append(
            {
                "source": names[index],
                "dest": names[index + 1],
                "distance": distance,
                "line": line,
            }
        )


def modify_station(
    data: dict,
    station_name: str,
    new_name: Optional[str] = None,
    lines: Optional[List[str]] = None,
) -> None:
    """Rename a station and/or replace its list of lines.

    Renaming also updates every connection that references the station.
    Raises KeyError if the station does not exist and ValueError on conflicts.
    """
    station = _find_station(data, station_name)
    if station is None:
        raise KeyError(f"unknown station '{clean_name(station_name)}'")

    if lines is not None:
        unique: List[str] = []
        for line in lines:
            cleaned = clean_name(line)
            if cleaned and cleaned not in unique:
                unique.append(cleaned)
        station["lines"] = unique

    target = clean_name(new_name) if new_name is not None else ""
    if target and target != clean_name(station_name):
        if _find_station(data, target) is not None:
            raise ValueError(f"station '{target}' already exists")
        old = clean_name(station_name)
        station["name"] = target
        for conn in data.get("connections", []):
            if clean_name(conn.get("source")) == old:
                conn["source"] = target
            if clean_name(conn.get("dest")) == old:
                conn["dest"] = target


def update_distance(
    data: dict,
    source: str,
    dest: str,
    distance: int,
    line: Optional[str] = None,
) -> int:
    """Set the distance between two adjacent stations.

    Connections are matched in either direction; ``line`` narrows the match.
    Returns the number of connections updated. Raises KeyError if no
    connection matches.
    """
    value = _validate_distance(distance)
    a = clean_name(source)
    b = clean_name(dest)
    wanted_line = normalize_line(line) if line else None
    updated = 0
    for conn in data.get("connections", []):
        pair = {clean_name(conn.get("source")), clean_name(conn.get("dest"))}
        if pair != {a, b}:
            continue
        if wanted_line and normalize_line(conn.get("line")) != wanted_line:
            continue
        conn["distance"] = value
        updated += 1
    if updated == 0:
        raise KeyError(f"no connection between '{a}' and '{b}'")
    return updated


def save_subway_data(data: dict, path: str = DATA_FILE_PATH) -> None:
    """Write the subway data dictionary to a JSON file (UTF-8)."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
