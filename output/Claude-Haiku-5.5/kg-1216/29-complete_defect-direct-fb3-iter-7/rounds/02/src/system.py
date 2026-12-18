"""System initialization, fund management, rider recruitment and simulation clock."""

from __future__ import annotations

import json
import logging
from typing import Any

import globalvar
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


def _load_config_file(path: str, config: dict[str, Any]) -> None:
    """Override integer configuration values from a JSON file.

    Unknown keys and non-integer values are ignored with a warning. Read or
    parse errors are logged and the defaults are kept (error recovery).
    """
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
    except (OSError, ValueError) as exc:
        logger.error("Could not load configuration file %s: %s", path, exc)
        return
    for key, value in data.items():
        if key in config and isinstance(value, int) and not isinstance(value, bool):
            config[key] = value
        else:
            logger.warning("Ignoring configuration entry %r", key)


def init_system(config_path: str | None = None) -> None:
    """Initialise global state, load optional configuration and hire the first rider.

    Args:
        config_path: Optional path to a JSON configuration file.
    """
    globalvar._init()
    config = globalvar.get_value("config")
    if config_path:
        _load_config_file(config_path, config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    try_recruit_rider()
    logger.info("System initialised with %d rider(s)", len(globalvar.get_value("riders")))


def get_funds() -> int:
    """Return the current system fund balance."""
    return int(globalvar.get_value("funds", 0))


def add_funds(amount: int) -> int:
    """Add (or subtract, if negative) funds and return the new balance."""
    new_balance = get_funds() + int(amount)
    globalvar.set_value("funds", new_balance)
    return new_balance


def try_recruit_rider() -> Rider | None:
    """Create a new idle rider if system funds reach the hiring threshold.

    The hiring cost is deducted from the funds when a rider is created.

    Returns:
        The new Rider, or None if funds are below the threshold.
    """
    config = globalvar.get_value("config")
    if get_funds() < int(config["rider_hire_threshold"]):
        return None
    rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
    globalvar.set_value("rider_id_counter", rider_id)
    rider = Rider(rider_id)
    add_funds(-int(config["rider_hire_cost"]))
    globalvar.get_value("riders").append(rider)
    logger.info("Recruited rider %d; funds now %d", rider_id, get_funds())
    return rider


def advance_tick() -> int:
    """Advance the simulation by one tick.

    Every rider moves one step of its behaviour, then a new rider is recruited
    if funds allow.

    Returns:
        The new tick number.
    """
    tick = int(globalvar.get_value("tick", 0)) + 1
    globalvar.set_value("tick", tick)
    for rider in list(globalvar.get_value("riders", [])):
        rider.move()
    try_recruit_rider()
    return tick


def check_consistency() -> list[str]:
    """Verify internal consistency between riders and orders.

    Returns:
        A list of human-readable problem descriptions (empty when consistent).
    """
    issues: list[str] = []
    seen: set[int] = set()
    for rider in globalvar.get_value("riders", []):
        if rider.rider_id in seen:
            issues.append(f"Duplicate rider id {rider.rider_id}")
        seen.add(rider.rider_id)
        if rider.state not in (0, 1, 2):
            issues.append(f"Rider {rider.rider_id} has invalid state {rider.state}")
        if rider.state == STATE_IDLE and rider.orders:
            issues.append(f"Rider {rider.rider_id} is idle but has {len(rider.orders)} order(s)")
        if rider.state != STATE_IDLE and not rider.orders:
            issues.append(f"Rider {rider.rider_id} is busy but has no orders")
        for order in rider.orders:
            if order.rider_id != rider.rider_id:
                issues.append(f"Order {order.id} is held by rider {rider.rider_id} "
                              f"but assigned to {order.rider_id}")
            if order.status == "completed":
                issues.append(f"Completed order {order.id} still held by rider {rider.rider_id}")
    return issues


class SystemManager:
    """Facade over the system functions, with JSON state persistence."""

    def __init__(self, config_path: str | None = None) -> None:
        """Initialise the system.

        Args:
            config_path: Optional JSON configuration file path.
        """
        init_system(config_path)

    @property
    def funds(self) -> int:
        """Current fund balance."""
        return get_funds()

    @property
    def riders(self) -> list[Rider]:
        """A copy of the current rider list."""
        return list(globalvar.get_value("riders", []))

    def add_funds(self, amount: int) -> int:
        """Add funds and return the new balance."""
        return add_funds(amount)

    def tick(self) -> int:
        """Advance the simulation by one tick and return the tick number."""
        return advance_tick()

    def check_consistency(self) -> list[str]:
        """Return consistency problems, or an empty list."""
        return check_consistency()

    def save_state(self, path: str) -> bool:
        """Persist configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        state = {
            "config": globalvar.get_value("config"),
            "funds": get_funds(),
            "tick": int(globalvar.get_value("tick", 0)),
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in globalvar.get_value("riders", [])],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(state, handle, indent=2)
        except (OSError, TypeError) as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True
