"""System management: initialisation, funds, rider recruitment, time steps,
consistency checks and state persistence."""

import json
import logging

import globalvar
from globalvar import (
    DEFAULT_RIDER_SPEED,
    DELIVERY_FEE,
    HUB_POSITION,
    INITIAL_FUNDS,
    RECRUIT_COST,
    RECRUIT_THRESHOLD,
    get_value,
    set_value,
)
from grid import CELL_SIZE, GRID_SIZE, MAP_SIZE
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise the global state and recruit the first rider if funded.

    Sets the rider list to empty, the rider ID counter to 0, the running state
    to True and the funds to the initial balance, then runs the recruitment
    check.
    """
    globalvar._init()
    logger.info("System initialised with funds=%s", get_value("funds"))
    SystemManager.recruit_if_funded()


class SystemManager:
    """Manages funds, riders and the simulated clock."""

    @staticmethod
    def create_rider() -> Rider:
        """Create a new rider, register it and pay the recruitment cost.

        Returns:
            The newly created ``Rider``.
        """
        counter = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter)
        get_value("riders").append(rider)
        set_value("funds", get_value("funds", 0) - RECRUIT_COST)
        logger.info("Recruited rider #%d; funds now %s", counter, get_value("funds"))
        return rider

    @staticmethod
    def recruit_if_funded() -> int:
        """Create riders while system funds are at or above the threshold.

        Returns:
            The number of riders recruited.
        """
        count = 0
        while get_value("funds", 0) >= RECRUIT_THRESHOLD:
            SystemManager.create_rider()
            count += 1
        return count

    @staticmethod
    def step(order_manager=None) -> None:
        """Advance the simulation by one tick.

        Increments the tick counter, moves every rider, runs the recruitment
        check and attempts to dispatch pending orders.

        Args:
            order_manager: Optional ``OrderManager`` used for pending orders.
        """
        set_value("tick", get_value("tick", 0) + 1)
        for rider in list(get_value("riders") or []):
            rider.move()
        SystemManager.recruit_if_funded()
        if order_manager is not None:
            order_manager.process_pending()

    @staticmethod
    def fund_balance() -> int:
        """Return the current system fund balance."""
        return get_value("funds", 0)

    @staticmethod
    def is_running() -> bool:
        """Return the running flag that controls the main loop."""
        return bool(get_value("running", True))

    @staticmethod
    def stop() -> None:
        """Clear the running flag so the main loop exits."""
        set_value("running", False)

    @staticmethod
    def check_consistency() -> list:
        """Verify internal state invariants.

        Returns:
            A list of human readable problem descriptions (empty if healthy).
        """
        issues: list = []
        riders = get_value("riders") or []
        seen = set()
        for rider in riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                issues.append(f"rider #{rider.rider_id} is idle but has orders")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider #{rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} listed on rider #{rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        max_id = max(seen) if seen else 0
        if get_value("rider_id_counter", 0) < max_id:
            issues.append("rider ID counter is behind the highest rider ID")
        return issues

    @staticmethod
    def export_state() -> dict:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "parameters": {
                "map_size": MAP_SIZE,
                "cell_size": CELL_SIZE,
                "grid_size": GRID_SIZE,
                "initial_funds": INITIAL_FUNDS,
                "recruit_threshold": RECRUIT_THRESHOLD,
                "recruit_cost": RECRUIT_COST,
                "delivery_fee": DELIVERY_FEE,
                "default_rider_speed": DEFAULT_RIDER_SPEED,
                "hub_position": list(HUB_POSITION),
            },
            "funds": get_value("funds", 0),
            "tick": get_value("tick", 0),
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in get_value("riders") or []],
            "orders": [o.to_dict() for o in get_value("orders") or []],
            "pending_order_ids": [o.id for o in get_value("pending_orders") or []],
        }

    @staticmethod
    def save_state(path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = SystemManager.export_state()
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
