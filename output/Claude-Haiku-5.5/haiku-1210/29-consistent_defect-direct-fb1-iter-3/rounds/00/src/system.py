"""System manager: funds, rider recruitment, simulation loop and persistence.

:class:`SystemManager` coordinates the simulation. It recruits riders when
funds allow and demand exceeds idle capacity, dispatches pending orders,
advances simulated time, checks consistency and saves or loads state as JSON.
"""

import json
import logging
import os

import globalvar
from order import OrderManager, find_best_rider_for_order
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_fund_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "spawn_x": 400,
    "spawn_y": 400,
}


def load_config(path=None) -> dict:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Invalid or unreadable files produce a warning
    and the defaults are used.

    Args:
        path: Path to the JSON configuration file, or None for defaults.

    Returns:
        A new dictionary containing every key from ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = int(data[key])
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        config = dict(DEFAULT_CONFIG)
    return config


def init_system(config_path=None):
    """Reset global state and create a ready-to-run system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A configured :class:`SystemManager` instance.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("funds", config["initial_funds"])
    return SystemManager(config)


class SystemManager:
    """Top-level controller for funds, riders, orders and time.

    Attributes:
        config: Active system parameters.
        orders: Order manager for creation and assignment.
    """

    def __init__(self, config=None):
        """Create the manager with optional configuration overrides.

        Args:
            config: Dictionary of parameters overriding the defaults.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.orders = OrderManager()

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds")

    @property
    def riders(self) -> list:
        """Live list of riders."""
        return globalvar.get_value("riders")

    @property
    def time(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("time")

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return globalvar.get_value("running")

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def idle_riders(self) -> list:
        """Return riders that have no active orders.

        Returns:
            List of idle riders.
        """
        return [rider for rider in self.riders if not rider.has_active_orders()]

    def recruit_rider(self):
        """Create a new rider if funds are sufficient.

        Deducts ``recruit_cost`` from funds, increments the rider id counter
        and places the rider at the configured spawn point.

        Returns:
            The new :class:`rider.Rider`, or None if funds are below the
            recruitment threshold.
        """
        if self.funds < self.config["recruit_fund_threshold"]:
            return None
        new_id = globalvar.get_value("rider_counter") + 1
        globalvar.set_value("rider_counter", new_id)
        rider = Rider(
            new_id,
            x=self.config["spawn_x"],
            y=self.config["spawn_y"],
            speed=self.config["rider_speed"],
        )
        globalvar.set_value("funds", self.funds - self.config["recruit_cost"])
        self.riders.append(rider)
        logger.info("recruited rider %s", new_id)
        return rider

    def submit_order(self, restaurant, customer) -> dict:
        """Create an order from user input and dispatch it.

        Args:
            restaurant: Restaurant input ``(x, y)``.
            customer: Customer input ``(x, y)``.

        Returns:
            Dictionary with keys ``order`` (the order), ``rider`` (the assigned
            rider or None) and ``new_rider`` (True if a rider was recruited
            for this order).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.orders.create_order(restaurant, customer)
        dispatched = self._dispatch_pending()
        for dispatched_order, rider, new_rider in dispatched:
            if dispatched_order is order:
                return {"order": order, "rider": rider, "new_rider": new_rider}
        return {"order": order, "rider": None, "new_rider": False}

    def _dispatch_pending(self) -> list:
        """Assign pending orders, recruiting riders when required.

        A rider is recruited when the number of pending orders exceeds the
        number of idle riders and funds meet the threshold.

        Returns:
            List of ``(order, rider, new_rider_flag)`` tuples for each order
            assigned during this call.
        """
        results = []
        for order in list(self.orders.pending):
            new_rider = False
            pending_count = len(self.orders.pending)
            if (
                pending_count > len(self.idle_riders())
                and self.funds >= self.config["recruit_fund_threshold"]
            ):
                if self.recruit_rider() is not None:
                    new_rider = True
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.orders.assign(order, rider)
            results.append((order, rider, new_rider))
        return results

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Every rider moves once. A rider that raises an exception is recovered
        to a consistent state and the simulation continues. Pending orders are
        then dispatched again.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery must not stop the loop
                logger.exception("rider %s failed; recovering", rider.rider_id)
                self._recover_rider(rider)
        self._dispatch_pending()

    @staticmethod
    def _recover_rider(rider) -> None:
        """Reset a rider to a consistent state after an unexpected error.

        Clears the path and target. Orders that are not completed are reset
        to ``assigned`` so the rider picks them up again.

        Args:
            rider: Rider to repair.
        """
        rider.path = []
        rider.target = None
        rider.special_case = False
        active = rider.active_orders()
        for order in active:
            order.status = "assigned"
        rider.state = IDLE

    def check_consistency(self) -> list:
        """Verify internal invariants and report any problems.

        Returns:
            List of human-readable issue descriptions. Empty if consistent.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != IDLE and not rider.has_active_orders():
                issues.append(
                    f"rider {rider.rider_id} is busy without active orders"
                )
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"rider {rider.rider_id} is off the map")
        pending_ids = {order.id for order in self.orders.pending}
        for order in self.orders.orders:
            if order.status == "pending" and order.id not in pending_ids:
                issues.append(f"order {order.id} is pending but not queued")
        return issues

    def save_state(self, path: str) -> None:
        """Write funds, parameters, riders and orders to a JSON file.

        The file is written to a temporary name first and then renamed, so
        an interrupted save does not corrupt an existing file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "time": self.time,
            "funds": self.funds,
            "rider_counter": globalvar.get_value("rider_counter"),
            "config": self.config,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in self.orders.orders],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("state saved to %s", path)
