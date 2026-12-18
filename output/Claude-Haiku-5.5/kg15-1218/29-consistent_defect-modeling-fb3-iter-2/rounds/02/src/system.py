"""System manager: funds, rider pool, order flow, tick loop and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP, Rider

LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")
STATE_PATH = os.path.join(PROJECT_ROOT, "dispatch_state.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "map_size": 800,
    "grid_size": 8,
    "cell_size": 100,
}


def load_config(path: str = CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters, falling back to defaults.

    Args:
        path: JSON configuration file. Missing or invalid files are ignored.

    Returns:
        The merged configuration dictionary.
    """
    config = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                config.update(data)
        except (OSError, ValueError) as exc:
            LOGGER.warning("Could not read config %s: %s", path, exc)
    return config


def get_config(key: str) -> Any:
    """Return a configuration value from the global configuration."""
    config = globalvar.get_value("config") or DEFAULT_CONFIG
    return config.get(key, DEFAULT_CONFIG.get(key))


def init_system() -> "SystemManager":
    """Initialize global state, load configuration and build the manager.

    Returns:
        A ready-to-use SystemManager with funds 1000 (unless configured),
        an empty rider list, rider counter 0 and the running flag True.
    """
    globalvar._init()
    globalvar.set_value("config", load_config())
    LOGGER.info("System initialized")
    return SystemManager()


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self) -> None:
        """Set the initial system state."""
        self.order_manager = OrderManager()
        self.riders: List[Rider] = []
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("funds", int(get_config("initial_funds")))
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("is_running", True)
        globalvar.set_value("current_time", 0)

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def current_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_time") or 0)

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider id."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def idle_riders(self) -> List[Rider]:
        """Return riders that are free to take new orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    def should_recruit(self) -> bool:
        """Return True when funds allow and pending orders exceed idle riders."""
        pending = len(self.order_manager.awaiting_pickup())
        idle = len(self.idle_riders())
        return self.funds >= int(get_config("recruit_min_funds")) and pending > idle

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if the recruitment rule is satisfied.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if not self.should_recruit():
            return None
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self.funds = self.funds - int(get_config("recruit_cost"))
        LOGGER.info("Recruited rider %s; funds now %s", new_id, self.funds)
        return rider

    def _recover_rider(self, rider: Rider) -> None:
        """Bring a rider back to a consistent state after an error."""
        rider.special_case = False
        order = rider.current_order()
        if order is None:
            rider.state = STATE_IDLE
        elif order.picked_up:
            rider.state = STATE_DELIVERING
        elif rider.state not in (STATE_PICKING_UP, STATE_DELIVERING):
            rider.state = STATE_PICKING_UP

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def submit_order(self, restaurant: Tuple[int, int],
                     customer: Tuple[int, int]
                     ) -> Tuple[Order, Optional[Rider], Optional[Rider]]:
        """Create an order, possibly recruit a rider, and assign the order.

        Args:
            restaurant: Restaurant coordinates ``(x, y)``.
            customer: Customer coordinates ``(x, y)``.

        Returns:
            Tuple ``(order, new_rider_or_None, assigned_rider_or_None)``.
        """
        order = self.order_manager.create_order(restaurant, customer)
        new_rider = self.recruit_rider()
        rider = self.order_manager.assign(order)
        if rider is None:
            LOGGER.warning("Order %s left pending: no rider available", order.id)
        return order, new_rider, rider

    def dispatch_pending(self) -> None:
        """Try to assign every unassigned order, recruiting if allowed."""
        for order in self.order_manager.unassigned_orders():
            rider = self.order_manager.assign(order)
            if rider is None:
                if self.recruit_rider() is None:
                    break
                rider = self.order_manager.assign(order)
            if rider is None:
                break

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        globalvar.set_value("current_time", self.current_time + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation alive on rider errors
                LOGGER.exception("Rider %s failed during tick", rider.rider_id)
                self._recover_rider(rider)

    def run_ticks(self, count: int) -> None:
        """Advance the simulation by ``count`` ticks."""
        for _ in range(int(count)):
            self.tick()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-compatible dictionary."""
        return {
            "config": dict(globalvar.get_value("config") or {}),
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str = STATE_PATH) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        LOGGER.info("State saved to %s", path)
        return path
