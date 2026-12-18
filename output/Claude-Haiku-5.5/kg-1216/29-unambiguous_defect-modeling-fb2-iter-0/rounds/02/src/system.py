"""System resource management: funds, rider roster and the simulation clock.

``init_system`` resets the global store, loads settings and returns a
``SystemManager`` that owns the main simulation operations.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from path_planner import GRID_SIZE
from rider import DELIVERING, IDLE, PICKING_UP, STATE_NAMES, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns system funds, riders, the clock and the running state.

    Attributes:
        settings: Effective configuration dictionary.
    """

    def __init__(self, settings: Dict[str, Any]) -> None:
        """Create the manager.

        Args:
            settings: Effective configuration dictionary.
        """
        self.settings = settings

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Current rider list."""
        return globalvar.get_value("riders", [])

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", False))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (possibly negative) to the system funds.

        Args:
            amount: Amount to add.
        """
        self.funds = self.funds + int(amount)

    def can_recruit(self) -> bool:
        """Return True when the roster has room and funds cover the cost."""
        return (len(self.riders) < int(self.settings["max_riders"]) and
                self.funds >= int(self.settings["recruit_cost"]))

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if the limits and funds allow.

        Returns:
            The new Rider, or None when recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        rider_id = globalvar.next_counter("rider_id_counter")
        self.funds = self.funds - int(self.settings["recruit_cost"])
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %d at %s", rider_id, rider.position)
        return rider

    def tick(self) -> List[Tuple[int, Dict[str, Any]]]:
        """Advance the simulation by one tick.

        Returns:
            List of ``(rider_id, log_entry)`` tuples for events that occurred.
        """
        if not self.is_running:
            return []
        globalvar.set_value("current_tick", self.current_tick + 1)
        events: List[Tuple[int, Dict[str, Any]]] = []
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            before = len(rider.log)
            try:
                rider.move()
            except Exception:  # error recovery: keep simulation alive
                logger.exception("Rider %d failed during tick", rider.rider_id)
                continue
            events.extend((rider.rider_id, e) for e in rider.log[before:])
        for issue in self.check_consistency():
            logger.warning(issue)
        return events

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("is_running", False)

    def check_consistency(self) -> List[str]:
        """Validate and automatically repair rider and fund state.

        Returns:
            Human readable descriptions of any issues found and repaired.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                issues.append(f"Rider {rider.rider_id} had invalid state")
                rider.state = IDLE
            if rider.state == IDLE and rider.orders:
                issues.append(f"Rider {rider.rider_id} idle with orders")
                rider.state = PICKING_UP
            if rider.state in (PICKING_UP, DELIVERING) and not rider.orders:
                issues.append(f"Rider {rider.rider_id} busy without orders")
                rider.state = IDLE
            rider.x = min(max(rider.x, 0), GRID_SIZE)
            rider.y = min(max(rider.y, 0), GRID_SIZE)
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("Funds were not an integer; reset to 0")
            globalvar.set_value("funds", 0)
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "current_tick": self.current_tick,
            "funds": self.funds,
            "settings": self.settings,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)


def recruit_rider() -> Optional[Rider]:
    """Recruit a rider through the active SystemManager.

    Returns:
        The new Rider or None when recruitment is not possible.
    """
    manager = globalvar.get_value("system")
    return manager.recruit_rider() if manager is not None else None


def init_system(settings: Optional[Dict[str, Any]] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Sets the starting funds, an empty rider list, a zero rider id counter,
    the running flag to True and the simulated clock to tick 0.

    Args:
        settings: Optional configuration; loaded from ``config.json`` when
            omitted.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    if settings is None:
        settings = config.load_config()
    globalvar.set_value("settings", settings)
    manager = SystemManager(settings)
    manager.funds = int(settings["initial_funds"])
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
