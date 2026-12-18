"""System orchestration: funds, rider recruitment, ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import DEFAULT_CONFIG, config_value
from order import OrderManager
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for funds, riders, simulated time and orders.

    Shared state (funds, riders, tick, running flag) is kept in the global
    variable store so every module sees the same values.
    """

    def __init__(self) -> None:
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ state
    @property
    def funds(self) -> int:
        """System fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("funds must be an integer")
        globalvar.set_value("funds", value)

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_tick", 0))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    def shutdown(self) -> None:
        """Stop the main loop."""
        globalvar.set_value("is_running", False)
        logger.info("system shut down at tick %s", self.current_tick)

    # ----------------------------------------------------------------- riders
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def add_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID."""
        rider_id = globalvar.next_counter("rider_id_counter")
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("recruited rider %s", rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> Rider:
        """Remove an idle rider.

        Raises:
            RuntimeError: If the rider does not exist or still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise RuntimeError(f"rider {rider_id} does not exist")
        if rider.orders or rider.state != IDLE:
            raise RuntimeError(f"rider {rider_id} is busy and cannot be removed")
        self.riders.remove(rider)
        logger.info("removed rider %s", rider_id)
        return rider

    def check_recruitment(self) -> bool:
        """Recruit riders while funds meet the recruitment threshold.

        Each recruit costs ``rider_hire_cost`` from the funds.

        Returns:
            True if at least one rider was added.
        """
        added = False
        threshold = config_value("recruit_threshold")
        cost = config_value("rider_hire_cost")
        while self.funds >= threshold and cost > 0:
            self.funds = self.funds - cost
            self.add_rider()
            added = True
        return added

    def check_consistency(self) -> List[str]:
        """Verify rider state against assigned orders and repair mismatches.

        Returns:
            Human-readable descriptions of repaired problems.
        """
        repairs: List[str] = []
        riders = list(self.riders)
        occupied_all = {r.position for r in riders}
        for rider in riders:
            occupied = {p for p in occupied_all if p != rider.position}
            if rider.resync(occupied):
                message = f"rider {rider.rider_id} state repaired"
                logger.warning(message)
                repairs.append(message)
        return repairs

    # ------------------------------------------------------------- simulation
    def tick(self) -> None:
        """Advance the simulation by one tick.

        Every rider moves once; per-rider exceptions are logged and the
        consistency check recovers the affected rider.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        riders = list(self.riders)
        for rider in riders:
            occupied = {r.position for r in riders if r is not rider}
            try:
                rider.move(occupied)
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("error moving rider %s; recovering",
                                 rider.rider_id)
                rider.resync(occupied)
        self.check_recruitment()

    def submit_order(self, restaurant, customer) -> Dict[str, Any]:
        """Create an order, assign it and simulate it to completion.

        The first step recruits a rider if funds allow. The order is then
        assigned and the simulation advances until the order is delivered,
        during which other riders also move.

        Args:
            restaurant: Raw restaurant coordinates (x, y).
            customer: Raw customer coordinates (x, y).

        Returns:
            Dictionary describing the outcome and the assigned rider's trail.

        Raises:
            RuntimeError: If no rider is available or the order cannot be
                completed within the configured tick limit.
            ValueError / TypeError: On invalid coordinates.
        """
        if not self.is_running:
            raise RuntimeError("system is not running")
        new_rider = self.check_recruitment()
        order = self.order_manager.create_order(restaurant, customer)
        try:
            rider = self.order_manager.assign_order(order)
        except RuntimeError as exc:
            self.order_manager.discard(order)
            raise RuntimeError(
                f"{exc} (funds={self.funds}, threshold="
                f"{config_value('recruit_threshold')})") from None

        trail = [rider.position]
        ticks = 0
        limit = config_value("max_ticks_per_order")
        while order.status != "completed" and ticks < limit:
            self.tick()
            ticks += 1
            trail.append(rider.position)
        if order.status != "completed":
            raise RuntimeError(
                f"order {order.id} was not completed within {limit} ticks")

        return {
            "order": order,
            "restaurant": (order.restaurant_x, order.restaurant_y),
            "customer": (order.customer_x, order.customer_y),
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "ticks": ticks,
            "trail": trail,
            "distance": order.distance,
            "time_taken": order.time_taken,
        }

    # ------------------------------------------------------- snapshot / save
    def status_snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of the current system state."""
        riders = []
        for rider in self.riders:
            riders.append({
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "speed": rider.speed,
                "state": rider.state,
                "state_name": rider.state_name(),
                "orders": [o.id for o in rider.orders],
                "special_case": rider.special_case,
            })
        return {
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_count": len(riders),
            "active_orders": len(self.order_manager.active_orders()),
            "riders": riders,
        }

    def to_dict(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "config": dict(globalvar.get_value("config", DEFAULT_CONFIG)),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "orders": [o.id for o in r.orders],
                    "special_case": r.special_case,
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file atomically.

        Raises:
            OSError: If the file cannot be written.
        """
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(temp_path, path)
        logger.info("state saved to %s", path)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Unknown keys are ignored with a warning. Every known value must be a
    positive integer.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The updated configuration dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not a valid configuration.
    """
    with open(path, encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    config = globalvar.get_value("config")
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("ignoring unknown configuration key %r", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"configuration '{key}' must be a positive integer")
        config[key] = value
    return config


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Resets the global variable store, optionally applies a configuration
    file, sets the initial funds and creates the :class:`SystemManager`. The
    rider list starts empty; riders are recruited automatically.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    if config_path and os.path.isfile(config_path):
        try:
            load_config(config_path)
            logger.info("configuration loaded from %s", config_path)
        except (OSError, ValueError) as exc:
            logger.error("could not load configuration %s: %s; using defaults",
                         config_path, exc)
            globalvar._init()
    globalvar.set_value("funds", config_value("initial_funds"))
    system = SystemManager()
    globalvar.set_value("system", system)
    logger.info("system initialised")
    return system
