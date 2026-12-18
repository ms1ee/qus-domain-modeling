"""System-level management: initialisation, recruitment, simulation loop."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_fund_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "spawn_x": 400,
    "spawn_y": 400,
    "max_ticks_per_order": 5000,
    "state_file": "dispatch_state.json",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in DEFAULT_CONFIG:
                    if key in data:
                        config[key] = data[key]
            else:
                logger.warning("Configuration file %s is not a JSON object", path)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read configuration %s: %s", path, exc)
    return config


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global variables and return a ready :class:`SystemManager`.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        The initialised system manager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("system_funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("system_running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("config", config)
    logger.info("System initialised with funds %s", config["initial_funds"])
    return SystemManager(config)


class SystemManager:
    """Manages funds, riders, orders and the simulation clock."""

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create the manager.

        Args:
            config: Configuration dictionary produced by :func:`load_config`.
        """
        self.config = config
        self.order_manager = OrderManager()

    # ------------------------------------------------------------ properties
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("system_funds", 0)

    @property
    def riders(self) -> List[Rider]:
        """The rider list."""
        return globalvar.get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("system_running", False))

    @property
    def now(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("time", 0)

    def shutdown(self) -> None:
        """Stop the main loop."""
        globalvar.set_value("system_running", False)

    # -------------------------------------------------------------- riders
    def idle_riders(self) -> List[Rider]:
        """Riders that are idle and have no queued orders."""
        return [r for r in self.riders if r.is_idle()]

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incrementing ID.

        Returns:
            The new rider, positioned at the configured spawn point.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(
            counter,
            x=int(self.config["spawn_x"]),
            y=int(self.config["spawn_y"]),
            speed=int(self.config["rider_speed"]),
        )
        self.riders.append(rider)
        logger.info("Recruited rider %d", counter)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while funds allow and unfinished orders exceed idle riders.

        Each recruit costs ``recruit_cost`` from system funds. Recruiting is
        allowed only while funds are at least ``recruit_fund_threshold``.

        Returns:
            List of newly recruited riders (possibly empty).
        """
        new_riders: List[Rider] = []
        threshold = int(self.config["recruit_fund_threshold"])
        cost = int(self.config["recruit_cost"])
        unfinished = len(self.order_manager.unfinished_orders())
        while self.funds >= threshold and unfinished > len(self.idle_riders()):
            new_riders.append(self.create_rider())
            globalvar.set_value("system_funds", self.funds - cost)
        return new_riders

    # ------------------------------------------------------------- orders
    def dispatch_order(self, res_pos, cus_pos) -> Tuple[Order, Optional[Rider], List[Rider]]:
        """Create an order, recruit riders if needed and assign it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Tuple of (order, assigned rider or None, newly recruited riders).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_riders = self.recruit_if_needed()
        rider = self.order_manager.assign_order(order)
        return order, rider, new_riders

    # ---------------------------------------------------------- simulation
    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        globalvar.set_value("time", self.now + 1)
        for rider in list(self.riders):
            rider.move()
        if self.order_manager.pending_orders():
            if not self.riders:
                self.recruit_if_needed()
            self.order_manager.assign_pending()

    def run_until_completed(self, order: Order, max_ticks: Optional[int] = None) -> int:
        """Run ticks until ``order`` is completed or the limit is reached.

        Args:
            order: The order to wait for.
            max_ticks: Maximum ticks to run; defaults to configuration.

        Returns:
            Number of ticks executed.
        """
        limit = int(max_ticks if max_ticks is not None else self.config["max_ticks_per_order"])
        ticks = 0
        while order.status != Order.STATUS_COMPLETED and ticks < limit and self.running:
            self.tick()
            ticks += 1
        return ticks

    # ---------------------------------------------------------- consistency
    def check_consistency(self) -> List[str]:
        """Check the system state for inconsistencies.

        Returns:
            A list of human-readable issue descriptions (empty if healthy).
        """
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        for rider in self.riders:
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"rider {rider.rider_id} is outside the map")
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == Rider.IDLE and rider.current_order is not None:
                issues.append(f"rider {rider.rider_id} is idle but serving an order")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed under rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        return issues

    # ---------------------------------------------------------- persistence
    def save_state(self, path: Optional[str] = None) -> str:
        """Write system parameters, riders and orders to a JSON file.

        Args:
            path: Destination path; defaults to the configured state file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or self.config.get("state_file", DEFAULT_CONFIG["state_file"])
        data = {
            "config": self.config,
            "system_funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "time": self.now,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", target)
        return target
