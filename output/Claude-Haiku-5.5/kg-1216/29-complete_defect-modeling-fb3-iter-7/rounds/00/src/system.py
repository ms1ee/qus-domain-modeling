"""System initialisation, funds management, riders and simulation clock."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG_PATH = "dispatch_config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"


class Configuration:
    """System parameters, optionally loaded from a JSON file.

    Attributes:
        recruit_threshold: Funds needed to recruit a new rider.
        initial_funds: Funds at startup.
        default_rider_speed: Units per tick for new riders.
        delivery_fee: Funds earned per completed delivery.
        hiring_cost: Funds deducted when a rider is recruited.
        config_file_path: Path of the configuration file.
    """

    _KEYS = (
        "recruit_threshold",
        "initial_funds",
        "default_rider_speed",
        "delivery_fee",
        "hiring_cost",
    )

    def __init__(
        self,
        recruit_threshold: int = 300,
        initial_funds: int = 300,
        default_rider_speed: int = 100,
        delivery_fee: int = 100,
        hiring_cost: int = 300,
        config_file_path: str = DEFAULT_CONFIG_PATH,
    ) -> None:
        """Create a configuration.

        Raises:
            ValueError: If the rider speed or hiring cost is invalid.
        """
        self.recruit_threshold = int(recruit_threshold)
        self.initial_funds = int(initial_funds)
        self.default_rider_speed = int(default_rider_speed)
        self.delivery_fee = int(delivery_fee)
        self.hiring_cost = int(hiring_cost)
        self.config_file_path = str(config_file_path)
        if self.default_rider_speed <= 0:
            raise ValueError("default_rider_speed must be positive")
        if self.hiring_cost < 0 or self.delivery_fee < 0:
            raise ValueError("hiring_cost and delivery_fee must not be negative")

    @classmethod
    def load(cls, path: str = DEFAULT_CONFIG_PATH) -> "Configuration":
        """Load parameters from a JSON file, falling back to defaults.

        The file may either be a flat object or contain a
        ``"system_parameters"`` object.

        Args:
            path: Configuration file path.

        Returns:
            A Configuration instance.
        """
        if not os.path.exists(path):
            return cls(config_file_path=path)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read config %s: %s; using defaults", path, exc)
            return cls(config_file_path=path)
        params = data.get("system_parameters", data) if isinstance(data, dict) else {}
        kwargs = {key: params[key] for key in cls._KEYS if key in params}
        try:
            return cls(config_file_path=path, **kwargs)
        except (TypeError, ValueError) as exc:
            logger.warning("Invalid config %s: %s; using defaults", path, exc)
            return cls(config_file_path=path)

    def to_dict(self) -> Dict[str, Any]:
        """Return the parameters as a dictionary."""
        return {
            "recruit_threshold": self.recruit_threshold,
            "initial_funds": self.initial_funds,
            "default_rider_speed": self.default_rider_speed,
            "delivery_fee": self.delivery_fee,
            "hiring_cost": self.hiring_cost,
            "config_file_path": self.config_file_path,
        }


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Attributes:
        config: Active Configuration.
        funds: Current system funds (may be negative).
        rider_id_counter: Last rider ID handed out.
        order_manager: OrderManager holding the order history.
        pending_orders: Orders waiting for a rider.
    """

    def __init__(self, config: Configuration) -> None:
        """Create the system manager.

        Args:
            config: System configuration.
        """
        self.config = config
        self.funds: int = config.initial_funds
        self.rider_id_counter: int = 0
        self.order_manager = OrderManager()
        self.pending_orders: List[Order] = []
        self._newly_completed: List[Order] = []
        globalvar.set_value("riders", [])
        globalvar.set_value("simulated_time", 0)

    # ------------------------------------------------------------------
    # Global-backed properties
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list stored in the global store."""
        return globalvar.get_value("riders") or []

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    # ------------------------------------------------------------------
    # Riders and funds
    # ------------------------------------------------------------------
    def add_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("recruited rider %s", rider.rider_id)
        return rider

    def recruit_if_needed(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the recruit threshold.

        The hiring cost is deducted from funds, so recruitment does not
        repeat every tick.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < self.config.recruit_threshold:
            return None
        self.funds -= self.config.hiring_cost
        return self.add_rider()

    def on_order_completed(self, order: Order) -> None:
        """Record income and bookkeeping for a delivered order.

        Args:
            order: The completed order.
        """
        self.funds += self.config.delivery_fee
        self._newly_completed.append(order)

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Register and dispatch a new order.

        Recruitment is checked first, so a newly recruited rider can take the
        order. If no rider can take it, the order is queued as pending.

        Args:
            order: The new order.

        Returns:
            Tuple of (assigned rider or None, whether a rider was recruited).
        """
        new_rider = self.recruit_if_needed()
        self.order_manager.register(order)
        rider = self.order_manager.dispatch(order)
        if rider is None:
            self.pending_orders.append(order)
        return rider, new_rider is not None

    def _dispatch_pending(self) -> None:
        """Try to assign every pending order."""
        remaining: List[Order] = []
        for order in self.pending_orders:
            if self.order_manager.dispatch(order) is None:
                remaining.append(order)
        self.pending_orders = remaining

    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Returns:
            Orders completed during this tick.
        """
        self.simulated_time = self.simulated_time + 1
        self._newly_completed = []
        self.recruit_if_needed()
        self._dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the rest of the system running
                logger.exception("rider %s failed during tick; recovering", rider.rider_id)
                self._recover_rider(rider)
        return list(self._newly_completed)

    @staticmethod
    def _recover_rider(rider: Rider) -> None:
        """Reset a rider's movement state to a consistent value."""
        rider.route = []
        if not rider.orders:
            rider.state = IDLE
            rider.special_case = False
        elif rider.state == IDLE:
            rider.state = PICKING_UP

    def check_consistency(self) -> List[str]:
        """Check and repair state consistency across riders and orders.

        Returns:
            Human readable descriptions of the issues found and fixed.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state == IDLE and rider.orders:
                issues.append(f"rider #{rider.rider_id} idle with orders; fixed to picking up")
                rider.state = PICKING_UP
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider #{rider.rider_id} busy without orders; reset to idle")
                rider.state = IDLE
                rider.route = []
            if rider.state == DELIVERING and not rider.orders:
                issues.append(f"rider #{rider.rider_id} delivering without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} listed on rider #{rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str = DEFAULT_STATE_PATH) -> str:
        """Write configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config.to_dict(),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
            "pending_order_ids": [order.id for order in self.pending_orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)
        return path


def init_system(config_path: str = DEFAULT_CONFIG_PATH) -> SystemManager:
    """Initialise global state and create the SystemManager.

    Sets the rider list to empty, the rider counter to 0, the running state to
    True and the simulated time to 0, then recruits the first rider if the
    initial funds reach the threshold.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = Configuration.load(config_path)
    globalvar.set_value("config", config.to_dict())
    globalvar.set_value("running", True)
    globalvar.set_value("riders", [])
    globalvar.set_value("simulated_time", 0)
    system = SystemManager(config)
    globalvar.set_value("system", system)
    system.recruit_if_needed()
    return system
