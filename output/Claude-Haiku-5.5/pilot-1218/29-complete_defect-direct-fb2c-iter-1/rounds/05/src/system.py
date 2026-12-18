"""System-level management: funds, rider recruitment, tick loop and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_value, set_value
from order import OrderManager
from order_model import (
    ORDER_ASSIGNED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
)
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 120,
    "rider_speed": 10,
    "max_queue_per_rider": 3,
    "max_ticks_per_order": 1000,
    "state_file": "dispatch_state.json",
}


class SystemManager:
    """Manages funds, riders and the simulated clock.

    Attributes:
        order_manager: Handles order assignment and the pending queue.
    """

    def __init__(self) -> None:
        """Create the manager using the global store."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def config(self) -> Dict[str, Any]:
        """The active system parameters."""
        return get_value("config", {})

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulated tick."""
        return int(get_value("tick", 0))

    # ------------------------------------------------------------------
    # Funds and riders
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> int:
        """Change the fund balance by ``amount`` and return the new balance."""
        new_value = self.funds + int(amount)
        set_value("funds", new_value)
        return new_value

    def create_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID.

        The ``Rider`` constructor registers itself in the global rider list.

        Returns:
            The newly created rider.
        """
        counter = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config.get("rider_speed", 10)))
        if rider not in self.riders:
            self.riders.append(rider)
        logger.info("recruited rider %s", counter)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove a rider that has no assigned orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("removed rider %s", rider_id)
        return True

    def check_recruitment(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            List of riders created by this call.
        """
        threshold = int(self.config.get("recruit_threshold", 300))
        cost = int(self.config.get("recruit_cost", 300))
        created: List[Rider] = []
        while self.funds >= threshold and cost >= 0:
            self.add_funds(-cost)
            created.append(self.create_rider())
            if cost == 0:
                break
        return created

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> int:
        """Advance the simulation by one tick.

        Order of operations: consistency check, automatic recruitment, rider
        movement, then assignment of pending orders.

        Returns:
            The new tick value.
        """
        new_tick = self.tick_count + 1
        set_value("tick", new_tick)
        for fix in self.check_consistency():
            logger.warning("consistency fix: %s", fix)
        self.check_recruitment()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation running on rider faults
                logger.exception("rider %s failed to move; resetting", rider.rider_id)
                rider.reset_to_idle()
        self.order_manager.process_pending()
        return new_tick

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider/order state.

        Returns:
            Human-readable descriptions of the repairs performed.
        """
        fixes: List[str] = []
        for rider in self.riders:
            if not rider.orders and rider.state != STATE_IDLE:
                rider.reset_to_idle()
                fixes.append(f"rider {rider.rider_id} had no orders; set to idle")

        pending = get_value("pending_orders", [])
        in_flight = (ORDER_ASSIGNED, ORDER_PICKING_UP, ORDER_DELIVERING)
        for order in get_value("orders", []):
            if order.status not in in_flight:
                continue
            rider = self.get_rider(order.rider_id) if order.rider_id is not None else None
            if rider is None or order not in rider.orders:
                order.status = ORDER_PENDING
                order.rider_id = None
                if order not in pending:
                    pending.append(order)
                fixes.append(f"order {order.id} lost its rider; returned to pending")
        return fixes

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def load_config(self, path: str) -> Dict[str, Any]:
        """Load system parameters from a JSON object file.

        Unknown keys are ignored with a warning. Values must match the type of
        the default parameter.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            A copy of the resulting configuration.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the JSON is invalid or a value has the wrong type.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")

        config = self.config
        for key, value in data.items():
            if key not in DEFAULT_CONFIG:
                logger.warning("ignoring unknown config key '%s'", key)
                continue
            expected = type(DEFAULT_CONFIG[key])
            if expected is int:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError(f"config '{key}' must be an integer")
                if key in ("rider_speed", "max_queue_per_rider") and value <= 0:
                    raise ValueError(f"config '{key}' must be positive")
            elif expected is str and not isinstance(value, str):
                raise ValueError(f"config '{key}' must be a string")
            config[key] = value

        for rider in self.riders:
            rider.speed = int(config["rider_speed"])
        logger.info("configuration loaded from %s", path)
        return dict(config)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "tick": self.tick_count,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in get_value("orders", [])],
            "pending_order_ids": [
                order.id for order in get_value("pending_orders", [])
            ],
        }

    def save_state(self, path: str) -> None:
        """Write the configuration, rider information and order history to JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)


def init_system() -> SystemManager:
    """Initialise global state and the system manager.

    Sets the default parameters, the starting fund balance, and recruits the
    first rider if the funds meet the recruitment threshold.

    Returns:
        The active ``SystemManager``.
    """
    globalvar._init()
    set_value("config", dict(DEFAULT_CONFIG))
    manager = SystemManager()
    set_value("funds", int(manager.config["initial_funds"]))
    set_value("system", manager)
    set_value("running", True)
    manager.check_recruitment()
    logger.info("system initialised with %s riders", len(manager.riders))
    return manager
