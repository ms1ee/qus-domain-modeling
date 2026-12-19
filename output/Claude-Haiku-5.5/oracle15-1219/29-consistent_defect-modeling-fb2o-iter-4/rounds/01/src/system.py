"""System state management: funds, rider roster, time ticks and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from grid_map import GridMap
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_funds_threshold": 300,
    "recruit_cost": 500,
}
CONFIG_KEYS = tuple(DEFAULT_CONFIG)


def init_system() -> "SystemManager":
    """Initialise global state and return the system manager.

    Resets the global variables (funds 1000, empty rider list, rider ID
    counter 0, running state True) and applies the default configuration.

    Returns:
        A SystemManager bound to the initialised global state.
    """
    globalvar._init()
    globalvar.set_value("config", dict(DEFAULT_CONFIG))
    globalvar.set_value("funds", DEFAULT_CONFIG["initial_funds"])
    logger.info("System initialised")
    return SystemManager()


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Known keys are ``initial_funds``, ``recruit_funds_threshold`` and
    ``recruit_cost``.  Setting ``initial_funds`` also sets current funds, so
    the file should be loaded right after ``init_system``.

    Args:
        path: Path to the JSON file.

    Returns:
        A copy of the effective configuration.

    Raises:
        ValueError: If the file content is invalid.
        OSError: If the file cannot be read.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration must be a JSON object")
    config = dict(globalvar.get_value("config") or DEFAULT_CONFIG)
    for key in CONFIG_KEYS:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"invalid value for '{key}': {value!r}")
        config[key] = value
    globalvar.set_value("config", config)
    if "initial_funds" in data:
        globalvar.set_value("funds", config["initial_funds"])
    logger.info("Configuration loaded from %s", path)
    return dict(config)


class SystemManager:
    """Manages funds, riders, the simulation clock and persistence."""

    def __init__(self) -> None:
        """Create a manager bound to the global variable store."""
        self._grid = GridMap()

    # ----------------------------------------------------------- properties
    @property
    def grid_map(self) -> GridMap:
        """The map description used by the system."""
        return self._grid

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should continue."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulation time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    def config_value(self, key: str) -> int:
        """Return a configuration parameter.

        Args:
            key: Configuration key.
        """
        config = globalvar.get_value("config") or DEFAULT_CONFIG
        return int(config[key])

    # ------------------------------------------------------------ operations
    def idle_rider_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for rider in self.riders if rider.state == STATE_IDLE)

    def can_recruit(self) -> bool:
        """Return True when funds meet the recruitment threshold."""
        return self.funds >= self.config_value("recruit_funds_threshold")

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider and charge the recruitment cost.

        Returns:
            The new Rider, or None when funds are below the threshold.
        """
        if not self.can_recruit():
            return None
        self.funds = self.funds - self.config_value("recruit_cost")
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no active orders from the roster.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if a rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != STATE_IDLE or rider.active_orders():
                    return False
                self.riders.remove(rider)
                logger.info("Removed rider %d", rider_id)
                return True
        return False

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            rider.move()

    def stop(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    def check_consistency(self) -> List[str]:
        """Check system state invariants.

        Returns:
            A list of problem descriptions; empty when the state is consistent.
        """
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state == STATE_IDLE and rider.active_orders():
                issues.append(f"rider {rider.rider_id} is idle but has active orders")
            if rider.state != STATE_IDLE and not rider.active_orders():
                issues.append(f"rider {rider.rider_id} is busy but has no active orders")
            if not self._grid.is_valid_point(rider.x, rider.y):
                issues.append(f"rider {rider.rider_id} is outside the map")
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dict."""
        orders = globalvar.get_value("orders") or []
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "config": dict(globalvar.get_value("config") or DEFAULT_CONFIG),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
