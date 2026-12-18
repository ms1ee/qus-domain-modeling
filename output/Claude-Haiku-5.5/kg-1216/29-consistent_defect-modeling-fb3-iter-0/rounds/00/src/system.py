"""System initialisation, configuration, recruitment and simulation ticks."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import STATUS_COMPLETED, Order
from rider import DEFAULT_SPEED, IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)

CONFIG_PATH = "config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": DEFAULT_SPEED,
}


def load_config(path: str = CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary containing every key in ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in DEFAULT_CONFIG:
                    if key in data:
                        config[key] = data[key]
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read config %s: %s", path, exc)
    return config


def init_system(config_path: str = CONFIG_PATH) -> None:
    """Initialise all global system state with default values.

    Sets funds to 1000 (or the configured value), an empty rider list, rider
    id counter 0, running state True, tick 0 and an empty order history.

    Args:
        config_path: Optional path to a JSON configuration file.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("riderIdCounter", 0)
    globalvar.set_value("isRunning", True)
    globalvar.set_value("currentTick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with config %s", config)


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock.

    All state lives in the global store so that other modules can access it
    consistently.
    """

    def __init__(self) -> None:
        """Create a manager bound to the global system state."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------
    @property
    def config(self) -> Dict[str, Any]:
        """Configuration dictionary in use."""
        config = globalvar.get_value("config")
        return config if config is not None else dict(DEFAULT_CONFIG)

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("isRunning"))

    def stop(self) -> None:
        """Request the main loop to exit."""
        globalvar.set_value("isRunning", False)

    @property
    def current_tick(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("currentTick") or 0)

    # ------------------------------------------------------------------
    # Riders and recruitment
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Increment the rider id counter and return the new unique id."""
        counter = int(globalvar.get_value("riderIdCounter") or 0) + 1
        globalvar.set_value("riderIdCounter", counter)
        return counter

    def create_rider(self) -> Rider:
        """Create a rider at the spawn point and register it.

        Returns:
            The newly created ``Rider``.
        """
        rider = Rider(
            self.next_rider_id(),
            speed=int(self.config.get("rider_speed", DEFAULT_SPEED)),
        )
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def idle_rider_count(self) -> int:
        """Number of riders that are idle and have no active orders."""
        return sum(1 for rider in self.riders if rider.is_available())

    def try_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new ``Rider`` if one was recruited, otherwise ``None``.
        """
        threshold = int(self.config["recruit_threshold"])
        cost = int(self.config["recruit_cost"])
        if self.funds >= threshold and pending_count > self.idle_rider_count():
            self.funds = self.funds - cost
            return self.create_rider()
        return None

    def dispatch_order(self, order: Order) -> Tuple[Optional[Rider], Optional[Rider]]:
        """Recruit if needed, then assign ``order`` to the best rider.

        Args:
            order: A pending order.

        Returns:
            Tuple ``(assigned_rider, new_rider)``. Either may be ``None``.
        """
        pending = len(self.orders.pending_orders())
        new_rider = self.try_recruit(pending)
        assigned = self.orders.assign_order(order, self.current_tick)
        return assigned, new_rider

    def dispatch_pending(self) -> int:
        """Try to assign every pending order.

        Returns:
            Number of orders assigned during this call.
        """
        assigned_count = 0
        for order in list(self.orders.pending_orders()):
            rider, _ = self.dispatch_order(order)
            if rider is not None:
                assigned_count += 1
        return assigned_count

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Increments the clock, dispatches pending orders, moves every rider,
        and runs a consistency check. Exceptions raised while moving one rider
        are logged and the rider is reset to idle so the rest of the system
        keeps running.
        """
        globalvar.set_value("currentTick", self.current_tick + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move(self.current_tick)
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Rider %d failed to move; resetting", rider.rider_id)
                rider.state = IDLE
        self.check_consistency()

    def check_consistency(self) -> List[str]:
        """Repair common state inconsistencies and report them.

        Returns:
            Human-readable descriptions of the repairs performed.
        """
        problems: List[str] = []
        for rider in self.riders:
            if not rider.active_orders() and rider.state != IDLE:
                problems.append(
                    f"Rider {rider.rider_id} had state {rider.state} without orders; reset to idle"
                )
                rider.state = IDLE
            if rider.active_orders() and rider.state == IDLE:
                problems.append(
                    f"Rider {rider.rider_id} had active orders while idle; set to picking up"
                )
                rider.state = PICKING_UP
        for message in problems:
            logger.warning(message)
        return problems

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of system state."""
        return {
            "funds": self.funds,
            "riderIdCounter": int(globalvar.get_value("riderIdCounter") or 0),
            "currentTick": self.current_tick,
            "config": self.config,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders.all_orders],
        }

    def save_state(self, path: str) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path
