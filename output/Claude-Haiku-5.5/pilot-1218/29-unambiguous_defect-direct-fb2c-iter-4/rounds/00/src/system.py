"""System initialisation, rider recruitment, simulation clock and persistence."""

import json
import logging
from typing import List, Optional

import config
from globalvar import _init, get_value, set_value
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise all core parameters for a fresh simulation.

    Sets system funds, an empty rider list, the rider ID counter to 0, the
    running flag to True, the simulated clock to 0 and an empty order list.
    """
    _init()
    set_value("funds", config.INITIAL_FUNDS)
    set_value("riders", [])
    set_value("rider_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    set_value("orders", [])
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders and the simulation clock via global state."""

    # ------------------------------------------------------------------ #
    # Funds
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_funds() -> int:
        """Return the current system fund balance."""
        return int(get_value("funds") or 0)

    @staticmethod
    def add_funds(amount: int) -> None:
        """Add ``amount`` (may be negative) to system funds."""
        set_value("funds", SystemManager.get_funds() + int(amount))

    @staticmethod
    def spend_funds(amount: int) -> bool:
        """Deduct ``amount`` from funds if affordable.

        Returns:
            True if the funds were deducted, False otherwise.
        """
        if SystemManager.get_funds() < amount:
            return False
        SystemManager.add_funds(-amount)
        return True

    # ------------------------------------------------------------------ #
    # Riders
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_riders() -> List[Rider]:
        """Return the live rider list, creating it if missing."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    @staticmethod
    def has_idle_rider() -> bool:
        """Return True if at least one rider is idle."""
        return any(r.state == IDLE for r in SystemManager.get_riders())

    @staticmethod
    def can_recruit() -> bool:
        """Return True if a new rider can be recruited (capacity and funds)."""
        return (len(SystemManager.get_riders()) < config.MAX_RIDERS
                and SystemManager.get_funds() >= config.RIDER_RECRUIT_COST)

    @staticmethod
    def recruit_rider() -> Optional[Rider]:
        """Create a new rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if recruitment is not currently possible.
        """
        if not SystemManager.can_recruit():
            return None
        if not SystemManager.spend_funds(config.RIDER_RECRUIT_COST):
            return None
        rider_id = int(get_value("rider_counter") or 0) + 1
        set_value("rider_counter", rider_id)
        rider = Rider(rider_id)
        SystemManager.get_riders().append(rider)
        logger.info("Recruited rider %s at (%s, %s)", rider.rider_id, rider.x, rider.y)
        return rider

    # ------------------------------------------------------------------ #
    # Simulation clock and loop state
    # ------------------------------------------------------------------ #
    @staticmethod
    def current_tick() -> int:
        """Return the simulated time."""
        return int(get_value("tick") or 0)

    @staticmethod
    def tick() -> int:
        """Advance the simulation by one unit of time.

        Every rider is moved once. Exceptions raised by a single rider are
        logged and the rider's route is reset so the rest of the system keeps
        running (error recovery).

        Returns:
            The new tick value.
        """
        new_tick = SystemManager.current_tick() + 1
        set_value("tick", new_tick)
        for rider in list(SystemManager.get_riders()):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery path
                logger.exception("Rider %s failed during tick %s; resetting route",
                                 rider.rider_id, new_tick)
                rider.route = []
                rider.special_case = True
        return new_tick

    @staticmethod
    def is_running() -> bool:
        """Return the running flag."""
        return bool(get_value("running", False))

    @staticmethod
    def stop() -> None:
        """Clear the running flag so the main loop exits."""
        set_value("running", False)

    # ------------------------------------------------------------------ #
    # Consistency and recovery
    # ------------------------------------------------------------------ #
    @staticmethod
    def check_consistency() -> List[str]:
        """Check the system state and return a list of problems found."""
        issues: List[str] = []
        if not isinstance(get_value("funds"), int):
            issues.append("system funds is not an integer")
        seen = set()
        for rider in SystemManager.get_riders():
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.orders and rider.state == IDLE:
                issues.append(f"rider {rider.rider_id} has orders but is idle")
            if not rider.orders and rider.state != IDLE:
                issues.append(f"rider {rider.rider_id} has no orders but is not idle")
            if not (0 <= rider.x <= config.MAP_SIZE and 0 <= rider.y <= config.MAP_SIZE):
                issues.append(f"rider {rider.rider_id} is outside the map")
        return issues

    @staticmethod
    def repair_state() -> int:
        """Fix rider states that contradict their order lists.

        Returns:
            The number of riders whose state was repaired.
        """
        repaired = 0
        for rider in SystemManager.get_riders():
            if rider.orders and rider.state == IDLE:
                rider.state = PICKING_UP
                rider.orders[0].status = "picking_up"
                repaired += 1
            elif not rider.orders and rider.state != IDLE:
                rider.state = IDLE
                rider.route = []
                rider.special_case = False
                repaired += 1
        return repaired

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    @staticmethod
    def save_state(path: Optional[str] = None) -> str:
        """Write system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file; defaults to ``config.STATE_FILE``.

        Returns:
            The path that was written.
        """
        path = path or config.STATE_FILE
        data = {
            "parameters": {
                "map_size": config.MAP_SIZE,
                "grid_cell": config.GRID_CELL,
                "grid_dim": config.GRID_DIM,
                "recruit_cost": config.RIDER_RECRUIT_COST,
                "delivery_fee": config.DELIVERY_FEE,
                "max_riders": config.MAX_RIDERS,
            },
            "funds": SystemManager.get_funds(),
            "tick": SystemManager.current_tick(),
            "rider_counter": int(get_value("rider_counter") or 0),
            "riders": [r.to_dict() for r in SystemManager.get_riders()],
            "orders": [o.to_dict() for o in (get_value("orders") or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("System state saved to %s", path)
        return path
