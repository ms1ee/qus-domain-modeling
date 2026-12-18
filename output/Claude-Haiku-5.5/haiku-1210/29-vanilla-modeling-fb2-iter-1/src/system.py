"""System manager: funds, rider pool, recruitment, ticks and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import DEFAULT_CONFIG, STATE_FILE, load_config
from grid_map import MAP_SIZE
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core class managing funds, riders and the simulation clock.

    Attributes:
        config: Active system parameters.
        funds: Current system funds (may be negative).
        riders: List of Rider objects.
        rider_id_counter: Last issued rider ID.
        running: Whether the main loop should keep running.
        current_tick: Number of ticks simulated so far.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the system with the given (or default) parameters."""
        self.config: Dict[str, Any] = dict(config or DEFAULT_CONFIG)
        self.funds: int = int(self.config["initial_funds"])
        self.riders: List[Rider] = []
        self.rider_id_counter: int = 0
        self.running: bool = True
        self.current_tick: int = 0
        self._sync_globals()

    def _sync_globals(self) -> None:
        """Mirror the system state into the global variable store."""
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", self.funds)
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("rider_id_counter", self.rider_id_counter)
        globalvar.set_value("running", self.running)
        globalvar.set_value("current_tick", self.current_tick)

    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and hold no orders."""
        return [r for r in self.riders if r.state == 0 and not r.orders]

    def add_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds allow.

        Returns:
            The new Rider, or None if funds are below the recruitment minimum.
        """
        min_funds = int(self.config["recruit_min_funds"])
        cost = int(self.config["recruit_cost"])
        if self.funds < min_funds:
            logger.warning("Recruitment refused: funds %d below %d",
                           self.funds, min_funds)
            return None
        self.funds -= cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self._sync_globals()
        logger.info("Recruited rider %d (cost %d, funds now %d)",
                    rider.rider_id, cost, self.funds)
        return rider

    def try_recruit(self, pending_count: int) -> int:
        """Recruit riders while pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            Number of riders recruited.
        """
        added = 0
        while pending_count > len(self.idle_riders()):
            if self.add_rider() is None:
                break
            added += 1
        return added

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the pool.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != 0 or rider.orders:
                    return False
                self.riders.remove(rider)
                self._sync_globals()
                return True
        return False

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            rider.move()

    def check_consistency(self) -> List[str]:
        """Check internal invariants and return a list of problems found."""
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        if ids and self.rider_id_counter < max(ids):
            issues.append("rider ID counter behind existing riders")
        for rider in self.riders:
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} outside map")
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state")
            if rider.state != 0 and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.order_id} not linked to rider {rider.rider_id}")
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of config, riders and orders."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.order_id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", []) or []],
        }

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the snapshot to a JSON file.

        Args:
            path: Destination path; defaults to the configured state file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or self.config.get("state_file", STATE_FILE)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return a ready SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    system = SystemManager(config)
    globalvar.set_value("riders", system.riders)
    logger.info("System initialised with funds %d", system.funds)
    return system
