"""System resource management: funds, rider recruitment, ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
}


class SystemManager:
    """Core manager for funds, riders and the simulation clock.

    Attributes:
        config: System parameters (see DEFAULT_CONFIG).
        funds: Current system funds (may be negative).
        rider_id_counter: Last issued rider ID.
        running: Main loop control flag.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Create the manager with default or overridden parameters.

        Args:
            config: Optional overrides for DEFAULT_CONFIG keys.
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.funds: int = int(self.config["initial_funds"])
        self.rider_id_counter: int = 0
        self.running: bool = True

    @property
    def riders(self) -> List[Rider]:
        """The shared rider list stored in the global variable store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def idle_rider_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for r in self.riders if r.state == STATE_IDLE)

    def create_rider(self) -> Rider:
        """Recruit a new rider, deduct the recruitment cost and return it."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= int(self.config["recruit_cost"])
        logger.info("Recruited rider %d; funds now %d",
                    rider.rider_id, self.funds)
        return rider

    def recruit_if_needed(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Trigger: funds >= recruit_min_funds and pending_count > idle riders.

        Returns:
            The new Rider, or None when no recruitment happened.
        """
        if (self.funds >= int(self.config["recruit_min_funds"])
                and pending_count > self.idle_rider_count()):
            return self.create_rider()
        return None

    def current_tick(self) -> int:
        """Return the current simulated time."""
        return int(globalvar.get_value("tick", 0) or 0)

    def tick(self) -> int:
        """Advance the simulation by one unit of time.

        Every rider is moved once. An exception in one rider is logged and
        the rider is recovered to a consistent state instead of stopping the
        whole simulation.

        Returns:
            The new tick value.
        """
        now = self.current_tick() + 1
        globalvar.set_value("tick", now)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %s; recovering",
                                 rider.rider_id)
                if rider.current_order() is None:
                    rider.state = STATE_IDLE
        return now

    def stop(self) -> None:
        """Request the main loop to terminate."""
        self.running = False

    def check_consistency(self) -> List[str]:
        """Check the system state and return a list of problem descriptions.

        An empty list means the state is consistent.
        """
        issues: List[str] = []
        riders = self.riders
        ids = [r.rider_id for r in riders]
        if len(set(ids)) != len(ids):
            issues.append("Duplicate rider IDs detected")
        for rider in riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"Rider {rider.rider_id} has invalid state")
            if rider.state != STATE_IDLE and rider.current_order() is None:
                issues.append(
                    f"Rider {rider.rider_id} is busy without an active order"
                )
            if rider.x % 100 != 0 and rider.y % 100 != 0:
                issues.append(f"Rider {rider.rider_id} is off the street grid")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        orders = globalvar.get_value("orders") or []
        return {
            "config": self.config,
            "funds": self.funds,
            "tick": self.current_tick(),
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("System state saved to %s", path)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameter overrides from a JSON file.

    Missing or malformed files are ignored (defaults are used).

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A dictionary of overrides (possibly empty).
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        return data
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring invalid configuration %s: %s", path, exc)
        return {}


def init_system(config: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global state and create the SystemManager.

    Resets the global variable store (empty rider list, zero tick), creates
    the manager with initial funds 1000 (or overrides), and registers it
    under the "system" key.

    Args:
        config: Optional parameter overrides.

    Returns:
        The created SystemManager.
    """
    globalvar._init()
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
