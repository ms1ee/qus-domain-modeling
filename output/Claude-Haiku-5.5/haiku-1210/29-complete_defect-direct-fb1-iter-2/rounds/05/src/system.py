"""System initialization and the SystemManager core class.

SystemManager owns the system funds, the rider pool, the order manager and
the simulated clock. Funds are used to hire riders: whenever the balance is
at least ``recruit_threshold``, a rider is hired and ``recruit_cost`` is
deducted from the balance. Completed deliveries credit their fee to funds.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence

try:
    from . import globalvar
    from .order import OrderManager
    from .order_model import COMPLETED, Order
    from .path_planner import PathPlanner, Point
    from .rider import DEFAULT_SPEED, IDLE, Rider
except ImportError:  # loaded as a top-level module
    import globalvar  # type: ignore
    from order import OrderManager  # type: ignore
    from order_model import COMPLETED, Order  # type: ignore
    from path_planner import PathPlanner, Point  # type: ignore
    from rider import DEFAULT_SPEED, IDLE, Rider  # type: ignore

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "rider_speed": DEFAULT_SPEED,
}


def init_system() -> None:
    """Initialize the global variables with the default system parameters.

    Sets the rider list to empty, the rider ID counter to 0, the running
    state to True, the simulated time to 0 and the funds to the configured
    initial balance.
    """
    globalvar._init()  # noqa: SLF001 - module-level reset is intentional
    globalvar.set_value("config", dict(DEFAULT_CONFIG))
    globalvar.set_value("funds", DEFAULT_CONFIG["initial_funds"])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    logger.info("System initialized with default parameters")


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    Args:
        config_path: Optional path to a JSON configuration file. A missing
            file is ignored; an invalid file is logged and defaults are kept.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        init_system()
        self._planner = PathPlanner()
        self.order_manager = OrderManager()
        if config_path and os.path.exists(config_path):
            try:
                self.load_config(config_path)
            except (OSError, ValueError) as exc:
                logger.warning("Ignoring config %s: %s", config_path, exc)
        globalvar.set_value("funds", self.config["initial_funds"])
        self.recruit_if_funded()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def config(self) -> Dict[str, int]:
        """Return the active system parameters."""
        return globalvar.get_value("config") or dict(DEFAULT_CONFIG)

    @property
    def riders(self) -> List[Rider]:
        """Return the list of active riders."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> List[Order]:
        """Return the full order history."""
        return globalvar.get_value("orders")

    @property
    def funds(self) -> int:
        """Return the current fund balance."""
        return globalvar.get_value("funds") or 0

    @property
    def tick_count(self) -> int:
        """Return the current simulated time."""
        return globalvar.get_value("tick") or 0

    @property
    def running(self) -> bool:
        """Return the main-loop running flag."""
        return bool(globalvar.get_value("running"))

    def shutdown(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)
        logger.info("System shutdown requested")

    # ------------------------------------------------------------------
    # Funds and recruitment
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> None:
        """Adjust the fund balance by ``amount`` (may be negative).

        Args:
            amount: Integer amount to add.
        """
        globalvar.set_value("funds", self.funds + int(amount))

    def hire_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID.

        Returns:
            The newly created Rider.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self.config["rider_speed"])
        self.riders.append(rider)
        self.add_funds(-self.config["recruit_cost"])
        logger.info("Hired rider #%d", counter)
        return rider

    def recruit_if_funded(self) -> int:
        """Hire riders while the fund balance meets the threshold.

        Returns:
            Number of riders hired by this call.
        """
        hired = 0
        while self.funds >= self.config["recruit_threshold"]:
            self.hire_rider()
            hired += 1
        return hired

    # ------------------------------------------------------------------
    # Orders and time
    # ------------------------------------------------------------------
    def start_order(self, restaurant: Sequence[int],
                    customer: Sequence[int]) -> Dict[str, Any]:
        """Create an order, recruit if funded and assign it.

        Args:
            restaurant: ``[x, y]`` restaurant coordinates (0-800).
            customer: ``[x, y]`` customer coordinates (0-800).

        Returns:
            Dictionary with keys ``order``, ``new_riders``, ``rider``
            (Rider or None), ``queued``, ``route``, ``route_length`` and
            ``eta_ticks``.
        """
        order = self.order_manager.create_order(
            [restaurant[0], restaurant[1], customer[0], customer[1]])
        new_riders = self.recruit_if_funded()
        rider = self.order_manager.assign(order)
        route: List[Point] = []
        route_length = 0
        eta_ticks: Optional[int] = None
        queued = False
        if rider is not None:
            queued = len(rider.orders) > 1
            origin = rider.position
            route = (self._planner.plan(origin, order.res_pos)
                     + self._planner.plan(order.res_pos, order.cus_pos))
            route_length = self._planner.path_length(origin, route)
            eta_ticks = -(-route_length // rider.speed)
        logger.info("Order #%d created (new riders: %d, rider: %s)",
                    order.id, new_riders,
                    rider.rider_id if rider else None)
        return {
            "order": order,
            "new_riders": new_riders,
            "rider": rider,
            "queued": queued,
            "route": route,
            "route_length": route_length,
            "eta_ticks": eta_ticks,
        }

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Order of operations: advance the clock, recruit riders if funded,
        assign pending orders, then move every rider. An exception raised
        by one rider is logged and the rider is reset so the rest of the
        system keeps running.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        self.recruit_if_funded()
        self.order_manager.assign_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover per rider
                logger.exception("Rider #%s failed; resetting its route",
                                 rider.rider_id)
                rider.path = []
                rider.stall_ticks = 0
                rider.special_case = False
                rider.state = IDLE

    def advance(self, count: int) -> None:
        """Run ``count`` ticks.

        Args:
            count: Number of ticks to simulate.
        """
        for _ in range(count):
            self.tick()

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Check cross-object invariants.

        Returns:
            A list of human-readable issue descriptions (empty when OK).
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id #{rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider #{rider.rider_id} is busy without "
                              "orders")
            for order in rider.orders:
                if order.status == COMPLETED:
                    issues.append(f"completed order #{order.id} still "
                                  f"queued on rider #{rider.rider_id}")
                if order.rider_id != rider.rider_id:
                    issues.append(f"order #{order.id} is queued on rider "
                                  f"#{rider.rider_id} but assigned to "
                                  f"#{order.rider_id}")
        return issues

    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON file.

        Args:
            path: Path to the JSON configuration file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the content is malformed or out of range.
        """
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        config = dict(self.config)
        for key in DEFAULT_CONFIG:
            if key not in data:
                continue
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"config '{key}' must be an integer")
            config[key] = value
        if config["recruit_cost"] <= 0 or config["rider_speed"] <= 0:
            raise ValueError("recruit_cost and rider_speed must be positive")
        if config["recruit_threshold"] < 0:
            raise ValueError("recruit_threshold must not be negative")
        globalvar.set_value("config", config)
        logger.info("Configuration loaded from %s", path)

    def save_state(self, path: str) -> None:
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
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
            "orders": [order.to_dict() for order in self.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
