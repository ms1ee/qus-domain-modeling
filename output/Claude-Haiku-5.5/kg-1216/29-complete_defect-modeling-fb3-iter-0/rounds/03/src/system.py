"""System-level orchestration: funds, rider recruitment, ticks and orders."""

import logging
from typing import Any, Dict, List, Optional

from config import get_config, load_config
from globalvar import _init, get_list, get_value, set_value
from order import OrderManager
from order_model import validate_coordinate
from rider import IDLE, Rider

LOGGER = logging.getLogger(__name__)


def init_system(config_path: Optional[str] = None) -> None:
    """Initialise all global state for a fresh simulation.

    Sets funds to 0, rider list empty, rider id counter 0, running state
    True, and the simulated tick to 0.

    Args:
        config_path: Optional JSON configuration file.
    """
    _init()
    load_config(config_path)
    set_value("funds", 0)
    set_value("rider_id_counter", 0)
    set_value("is_running", True)
    set_value("current_tick", 0)
    set_value("riders", [])
    set_value("orders", [])
    set_value("pending_orders", [])
    LOGGER.info("System initialised")


class SystemManager:
    """Facade over global system state used by the CLI and tests."""

    @staticmethod
    def funds() -> int:
        """Return the current system funds."""
        return int(get_value("funds") or 0)

    @staticmethod
    def add_funds(amount: int) -> int:
        """Add ``amount`` (may be negative) to system funds.

        Returns:
            The new fund balance.
        """
        new_value = SystemManager.funds() + int(amount)
        set_value("funds", new_value)
        return new_value

    @staticmethod
    def riders() -> List[Rider]:
        """Return the live rider list."""
        return get_list("riders")

    @staticmethod
    def current_tick() -> int:
        """Return the current simulated tick."""
        return int(get_value("current_tick") or 0)

    @staticmethod
    def is_running() -> bool:
        """Return the system running flag."""
        return bool(get_value("is_running"))

    @staticmethod
    def stop() -> None:
        """Clear the running flag so the main loop exits."""
        set_value("is_running", False)

    @staticmethod
    def recruit_riders() -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruitment spends ``recruit_cost`` from the funds.

        Returns:
            Riders created by this call (possibly empty).
        """
        threshold = int(get_config("recruit_threshold"))
        cost = max(1, int(get_config("recruit_cost")))
        created: List[Rider] = []
        while SystemManager.funds() >= threshold:
            counter = int(get_value("rider_id_counter") or 0) + 1
            set_value("rider_id_counter", counter)
            rider = Rider(counter)
            SystemManager.riders().append(rider)
            SystemManager.add_funds(-cost)
            created.append(rider)
            LOGGER.info("Recruited rider %s", counter)
        return created

    @staticmethod
    def submit_order(restaurant_x: Any, restaurant_y: Any,
                     customer_x: Any, customer_y: Any) -> Dict[str, Any]:
        """Validate and process a new order.

        Steps: validate coordinates, create the order, credit the order fee,
        recruit riders if funds allow, and assign the order.

        Returns:
            Dictionary with keys ``order``, ``restaurant``, ``customer``,
            ``new_rider`` (bool), ``new_rider_ids`` and ``rider`` (or None).

        Raises:
            TypeError, ValueError: For invalid coordinates.
        """
        res = (validate_coordinate(restaurant_x), validate_coordinate(restaurant_y))
        cus = (validate_coordinate(customer_x), validate_coordinate(customer_y))
        manager = OrderManager()
        order = manager.create_order(res, cus)
        SystemManager.add_funds(int(get_config("order_fee")))
        new_riders = SystemManager.recruit_riders()
        rider = manager.assign_order(order)
        return {
            "order": order,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": bool(new_riders),
            "new_rider_ids": [r.rider_id for r in new_riders],
            "rider": rider,
        }

    @staticmethod
    def tick() -> int:
        """Advance the simulation by one tick.

        Pending orders are assigned first, then every rider moves.

        Returns:
            The new current tick value.
        """
        new_tick = SystemManager.current_tick() + 1
        set_value("current_tick", new_tick)
        OrderManager().assign_pending()
        for rider in list(SystemManager.riders()):
            rider.move()
        return new_tick

    @staticmethod
    def check_consistency() -> List[str]:
        """Detect and repair inconsistent rider states.

        Returns:
            Human-readable descriptions of every issue that was repaired.
        """
        issues: List[str] = []
        for rider in SystemManager.riders():
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} was {rider.state_name} "
                              "without orders; reset to idle")
                rider.state = IDLE
                rider.path = []
                rider.special_case = False
        return issues
