"""System-level management: funds, rider recruitment, ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "state_file": "dispatch_state.json",
}


def get_config(key: str) -> Any:
    """Return a system parameter, falling back to the default value.

    Args:
        key: Configuration key.

    Returns:
        The configured value.
    """
    config = globalvar.get_value("config") or DEFAULT_CONFIG
    return config.get(key, DEFAULT_CONFIG.get(key))


def load_config_file(path: Optional[str]) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Args:
        path: Path to the JSON configuration file, or None.

    Returns:
        Dictionary of parameters; empty if the file is missing or invalid.
    """
    if not path or not os.path.exists(path):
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


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    config.update(load_config_file(config_path))
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["funds"]))
    return SystemManager()


class SystemManager:
    """Manages system funds, the rider pool and the simulation clock."""

    def __init__(self) -> None:
        """Create the system manager with a fresh order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """Return the current system funds."""
        return globalvar.get_value("funds")

    @property
    def riders(self) -> List[Rider]:
        """Return the list of riders."""
        return globalvar.get_value("riders")

    @property
    def time(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("time") or 0

    def idle_rider_count(self) -> int:
        """Return the number of riders without any active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def should_recruit(self, pending_count: int) -> bool:
        """Decide whether a new rider should be recruited.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            True if funds are sufficient and pending orders exceed idle riders.
        """
        return (self.funds >= get_config("recruit_min_funds")
                and pending_count > self.idle_rider_count())

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The new Rider, or None if funds are insufficient.
        """
        cost = get_config("recruit_cost")
        if self.funds < get_config("recruit_min_funds"):
            return None
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        globalvar.set_value("funds", self.funds - cost)
        logger.info("Recruited rider %s (funds now %s)", counter, self.funds)
        return rider

    def submit_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Dict[str, Any]:
        """Create an order, recruit riders if needed and assign it.

        Args:
            res_x: Restaurant x coordinate.
            res_y: Restaurant y coordinate.
            cus_x: Customer x coordinate.
            cus_y: Customer y coordinate.

        Returns:
            Dictionary with keys: order, rider (or None), new_rider (bool),
            new_rider_obj (Rider or None), res_pos, cus_pos.
        """
        order = self.order_manager.create_order(res_x, res_y, cus_x, cus_y)
        pending = globalvar.get_value("pending_orders")
        pending.append(order)

        new_rider: Optional[Rider] = None
        while self.should_recruit(len(pending)):
            recruited = self.recruit_rider()
            if recruited is None:
                break
            new_rider = new_rider or recruited

        assigned = self.order_manager.assign_pending()
        rider = next((r for o, r in assigned if o is order), None)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider is not None,
            "new_rider_obj": new_rider,
            "res_pos": order.res_pos,
            "cus_pos": order.cus_pos,
        }

    def has_active_orders(self) -> bool:
        """Return True if any order has not been completed or is pending."""
        return any(o.status != "completed" for o in globalvar.get_value("orders"))

    def check_consistency(self) -> List[str]:
        """Verify and repair internal state consistency.

        Returns:
            Human-readable list of issues found and repaired.
        """
        issues: List[str] = []
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.active_orders():
                rider.state = STATE_IDLE
                issues.append(f"Rider {rider.rider_id} reset to idle")
        for order in globalvar.get_value("pending_orders"):
            if order.status == "completed":
                issues.append(f"Completed order {order.id} removed from pending")
        pending = globalvar.get_value("pending_orders")
        pending[:] = [o for o in pending if o.status != "completed"]
        return issues

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Assigns pending orders, moves every rider one step, and recovers any
        rider whose update raised an exception.
        """
        globalvar.set_value("time", self.time + 1)
        try:
            self.order_manager.assign_pending()
        except Exception:  # noqa: BLE001 - keep the simulation running
            logger.exception("Assignment failed during tick")
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - error recovery
                logger.exception("Rider %s failed; resetting state", rider.rider_id)
                rider.wait_ticks = 0
                rider.special_case = False
                if not rider.active_orders():
                    rider.state = STATE_IDLE
        for issue in self.check_consistency():
            logger.warning(issue)

    def run_until_idle(self, max_ticks: int = 10000) -> int:
        """Run ticks until every order is completed or the limit is reached.

        Args:
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks executed.
        """
        executed = 0
        while self.has_active_orders() and executed < max_ticks:
            self.tick()
            executed += 1
        return executed

    def save_state(self, path: Optional[str]) -> bool:
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path; None disables saving.

        Returns:
            True if the state was written successfully.
        """
        if not path:
            return False
        data = {
            "config": globalvar.get_value("config"),
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders")],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            return True
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
