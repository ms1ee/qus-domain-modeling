"""System initialization, resource management and simulation clock.

``SystemManager`` owns the fund balance, the rider list, the rider id
counter and the simulation tick. ``init_system`` prepares the global store
and returns a manager instance.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import config as config_module
import globalvar
from path_planner import CELL_HALF, CELL_SIZE, GRID_SIZE, MAP_MAX
from rider import IDLE, Rider

LOGGER = logging.getLogger(__name__)

# Riders are spawned on road points: midpoints of the vertical streets
# (x at an integer hundred, y at a cell center). Such points are not
# restaurant/customer locations, which sit at integer hundreds.
SPAWN_POINTS: List[Tuple[int, int]] = [
    (x, y)
    for x in range(0, MAP_MAX + 1, CELL_SIZE)
    for y in range(CELL_HALF, MAP_MAX, CELL_SIZE)
]

_manager: Optional["SystemManager"] = None


class SystemManager:
    """Core manager for funds, riders and the simulation clock."""

    def __init__(self, cfg: Dict[str, Any]) -> None:
        """Create the manager.

        Args:
            cfg: Configuration dictionary (see config.py).
        """
        self.config = cfg

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0) or 0)

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (may be negative) to the fund balance.

        Args:
            amount: Signed amount to add.
        """
        globalvar.set_value("funds", self.funds + int(amount))

    def can_recruit(self) -> bool:
        """Return True if a new rider may be recruited now.

        Returns:
            True when the rider cap is not reached and funds cover the cost.
        """
        return (len(self.riders) < int(self.config["max_riders"])
                and self.funds >= int(self.config["recruit_cost"]))

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        new_id = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        speeds = self.config["speed_choices"]
        speed = int(speeds[(new_id - 1) % len(speeds)])
        position = self._choose_spawn_point()
        rider = Rider(new_id, position=position, speed=speed)
        globalvar.set_value("rider_id_counter", new_id)
        self.add_funds(-int(self.config["recruit_cost"]))
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s at %s", new_id, position)
        return rider

    def ensure_min_riders(self) -> None:
        """Recruit riders until the configured minimum is reached if funds allow."""
        while len(self.riders) < int(self.config["min_riders"]):
            if self.recruit_rider() is None:
                break

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Returns:
            The new tick value.
        """
        now = self.tick_count + 1
        globalvar.set_value("tick", now)
        for rider in list(self.riders):
            rider.move()
        return now

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def is_running(self) -> bool:
        """Return the running flag."""
        return bool(globalvar.get_value("running", False))

    def check_consistency(self, repair: bool = True) -> List[str]:
        """Check system state invariants and optionally repair them.

        Args:
            repair: When True, riders with inconsistent state are reset to idle.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues: List[str] = []
        riders = self.riders
        ids = [r.rider_id for r in riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider ids detected")
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0)
        if ids and max(ids) > counter:
            issues.append("rider id counter is behind issued ids")
        if len(riders) > int(self.config["max_riders"]):
            issues.append("rider count exceeds configured maximum")
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("system funds are not an integer")
        for rider in riders:
            if not (0 <= rider.x <= MAP_MAX and 0 <= rider.y <= MAP_MAX):
                issues.append(f"rider {rider.rider_id} is outside the map")
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state")
                if repair:
                    rider.become_idle()
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} active without orders")
                if repair:
                    rider.become_idle()
        return issues

    def save_state(self, path: Optional[str] = None) -> str:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            Absolute path of the written file.
        """
        target = path or self.config["state_file"]
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }
        temp_path = target + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, target)
        LOGGER.info("State saved to %s", target)
        return os.path.abspath(target)

    def _choose_spawn_point(self) -> Tuple[int, int]:
        """Pick a road point for a new rider, preferring unoccupied ones.

        Returns:
            ``(x, y)`` road point.
        """
        occupied = {(r.x, r.y) for r in self.riders}
        for point in SPAWN_POINTS:
            if point not in occupied:
                return point
        return SPAWN_POINTS[len(self.riders) % len(SPAWN_POINTS)]


def init_system(cfg: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialize global state and create the system manager.

    Args:
        cfg: Optional configuration; loaded from config.json when omitted.

    Returns:
        The initialized SystemManager.
    """
    global _manager
    globalvar._init()
    if cfg is None:
        cfg = config_module.load_config()
    globalvar.set_value("funds", int(cfg["initial_funds"]))
    for key in ("delivery_reward", "load_penalty", "overload_threshold",
                "max_wait_ticks"):
        globalvar.set_value(key, int(cfg[key]))
    _manager = SystemManager(cfg)
    _manager.ensure_min_riders()
    LOGGER.info("System initialized with funds %s", _manager.funds)
    return _manager


def get_manager() -> Optional[SystemManager]:
    """Return the active SystemManager, or None if not initialized."""
    return _manager


def try_recruit_rider() -> Optional[Rider]:
    """Attempt to recruit a rider through the active manager.

    Returns:
        New Rider or None when recruitment is not possible.
    """
    if _manager is None:
        return None
    return _manager.recruit_rider()
