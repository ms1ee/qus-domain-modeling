"""System-level state management: configuration, funds, riders and ticks."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import PathPlanner
from rider import STATE_IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
ACTIVE_ORDER_STATUSES = ("assigned", "picking_up", "delivering")
VALID_ORDER_STATUSES = ("created", "rejected", "completed") + ACTIVE_ORDER_STATUSES

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 100,
    "max_riders": 15,
    "rider_speed": 50,
    "max_orders_per_rider": 3,
    "load_penalty": 200,
    "depot": [400, 400],
}


def load_config_file(path: str) -> Dict[str, Any]:
    """Load system parameter overrides from a JSON file.

    Unknown keys and invalid values are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of valid overrides (possibly empty).
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return {}
    overrides: Dict[str, Any] = {}
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key %s", key)
            continue
        if key == "depot":
            valid = (
                isinstance(value, list)
                and len(value) == 2
                and all(isinstance(v, int) for v in value)
            )
        else:
            valid = isinstance(value, int) and not isinstance(value, bool) and value >= 0
        if valid:
            overrides[key] = value
        else:
            logger.warning("Ignoring invalid value for config key %s", key)
    return overrides


def init_system(config_path: Optional[str] = None) -> None:
    """Initialise all global variables for a fresh simulation.

    Args:
        config_path: Optional path to a JSON configuration file. Defaults
            to ``dispatch_config.json`` in the working directory.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    config.update(load_config_file(config_path or CONFIG_FILE))
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", config["initial_funds"])


class SystemManager:
    """Facade over the global system state.

    Manages system funds, the rider list, the rider ID counter, the
    running flag and the simulated clock.
    """

    @property
    def config(self) -> Dict[str, Any]:
        """Return the active configuration dictionary."""
        return globalvar.get_value("config", DEFAULT_CONFIG)

    @property
    def funds(self) -> int:
        """Return the current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Return the live list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def tick(self) -> int:
        """Return the current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running", False)

    def next_rider_id(self) -> int:
        """Return a fresh, unique rider identifier."""
        counter = int(globalvar.get_value("rider_counter", 0)) + 1
        globalvar.set_value("rider_counter", counter)
        return counter

    def can_recruit(self) -> bool:
        """Return True if funds allow and the rider cap is not reached."""
        cost = int(self.config["recruit_cost"])
        return (
            self.running
            and self.funds >= cost
            and len(self.riders) < int(self.config["max_riders"])
        )

    def recruit_rider(self, x: Optional[int] = None, y: Optional[int] = None) -> Optional[Rider]:
        """Create a new rider, deduct the recruitment cost and register it.

        Args:
            x: Optional spawn x coordinate (defaults to the depot).
            y: Optional spawn y coordinate (defaults to the depot).

        Returns:
            The new rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        depot = self.config["depot"]
        if x is None or y is None:
            x, y = int(depot[0]), int(depot[1])
        rider_id = self.next_rider_id()
        self.funds = self.funds - int(self.config["recruit_cost"])
        rider = Rider(rider_id, x, y, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Recruited rider %s at (%s,%s); funds=%s", rider_id, rider.x, rider.y, self.funds)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no pending orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.active_order_count() > 0 or rider.state != STATE_IDLE:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    def advance_tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        Exceptions raised by a single rider are logged and the rider is
        recovered, so the rest of the system keeps running.

        Returns:
            The new tick value.
        """
        new_tick = self.tick + 1
        globalvar.set_value("tick", new_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path by design
                logger.exception("Rider %s failed at tick %s; recovering", rider.rider_id, new_tick)
                rider.recover()
        return new_tick

    def check_consistency(self) -> List[str]:
        """Verify internal invariants and return a list of problems.

        Returns:
            Human-readable problem descriptions (empty if consistent).
        """
        problems: List[str] = []
        riders = self.riders
        max_riders = int(self.config["max_riders"])
        if len(riders) > max_riders:
            problems.append(f"Rider count {len(riders)} exceeds limit {max_riders}")
        ids = [rider.rider_id for rider in riders]
        if len(ids) != len(set(ids)):
            problems.append("Duplicate rider IDs detected")
        rider_ids = set(ids)
        for rider in riders:
            if rider.state not in STATE_NAMES:
                problems.append(f"Rider #{rider.rider_id} has invalid state {rider.state}")
            if not PathPlanner.is_on_road(rider.x, rider.y):
                problems.append(f"Rider #{rider.rider_id} is off the street grid")
            if rider.state == STATE_IDLE and rider.path:
                problems.append(f"Idle rider #{rider.rider_id} still has waypoints")
            if rider.state != STATE_IDLE and rider.current_order() is None:
                problems.append(f"Busy rider #{rider.rider_id} has no active order")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"Order #{order.id} is held by rider #{rider.rider_id} "
                        f"but records rider #{order.rider_id}"
                    )
        for order in globalvar.get_value("orders", []) or []:
            if order.status not in VALID_ORDER_STATUSES:
                problems.append(f"Order #{order.id} has invalid status {order.status}")
            if order.status in ACTIVE_ORDER_STATUSES and order.rider_id not in rider_ids:
                problems.append(f"Active order #{order.id} references a missing rider")
        return problems

    def save_state(self, path: str = STATE_FILE) -> str:
        """Persist configuration, funds, riders and orders as JSON.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_counter": globalvar.get_value("rider_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", []) or []],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path
