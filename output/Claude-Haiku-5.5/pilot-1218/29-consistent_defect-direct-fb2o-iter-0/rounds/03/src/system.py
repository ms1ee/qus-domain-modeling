"""System state, funds, rider recruitment, tick loop and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from constants import (
    DEFAULT_CONFIG_PATH,
    INITIAL_FUNDS,
    RECRUIT_COST,
    RECRUIT_THRESHOLD,
)
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": INITIAL_FUNDS,
    "recruit_threshold": RECRUIT_THRESHOLD,
    "recruit_cost": RECRUIT_COST,
}


class SystemManager:
    """Core coordinator managing funds, riders, orders and the tick loop.

    Attributes:
        funds: System funds (integer, may become negative).
        riders: Rider list (shared with the global variable "riders").
        rider_counter: Last issued rider id.
        running: Main loop control flag.
        tick_count: Number of ticks simulated so far.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise the system.

        Args:
            config: Optional overrides for keys in ``DEFAULT_CONFIG``.
        """
        cfg = dict(DEFAULT_CONFIG)
        for key, value in (config or {}).items():
            if key in DEFAULT_CONFIG:
                cfg[key] = int(value)
        self.funds = cfg["initial_funds"]
        self.recruit_threshold = cfg["recruit_threshold"]
        self.recruit_cost = cfg["recruit_cost"]
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])
        self.riders: List[Rider] = globalvar.get_value("riders")
        self.rider_counter = 0
        self.running = True
        self.tick_count = 0
        self.order_manager = OrderManager()
        globalvar.set_value("tick", 0)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def idle_rider_count(self) -> int:
        """Return the number of riders with no active orders."""
        return sum(1 for r in self.riders if r.is_idle())

    def pending_order_count(self) -> int:
        """Return the number of unassigned orders."""
        return len(self.order_manager.pending_orders())

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def check_consistency(self) -> List[str]:
        """Return system-wide consistency problems (empty list if healthy)."""
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider ids detected")
        for rider in self.riders:
            issues.extend(f"rider #{rider.rider_id}: {msg}" for msg in rider.check_consistency())
        return issues

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def should_recruit(self) -> bool:
        """Return True if funds allow recruitment and orders exceed idle riders."""
        return self.funds >= self.recruit_threshold and (
            self.pending_order_count() > self.idle_rider_count()
        )

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it."""
        self.rider_counter += 1
        rider = Rider(self.rider_counter)
        self.riders.append(rider)
        self.funds -= self.recruit_cost
        logger.info("Recruited rider #%s, funds now %s", rider.rider_id, self.funds)
        return rider

    # ------------------------------------------------------------------
    # Orders and dispatch
    # ------------------------------------------------------------------
    def _dispatch_pending(self) -> List[Rider]:
        """Recruit riders if needed and assign all pending orders.

        Returns:
            The list of riders recruited during this dispatch round.
        """
        new_riders: List[Rider] = []
        while self.should_recruit():
            new_riders.append(self.recruit_rider())
        for order in self.order_manager.pending_orders():
            self.order_manager.assign(order)
        return new_riders

    def submit_order(self, coords: List[int]) -> Dict[str, Any]:
        """Create an order from coordinates and dispatch it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A dict with keys ``order``, ``rider`` (assigned Rider or None),
            ``new_rider_added`` (bool) and ``new_riders`` (list of Rider).
        """
        order = self.order_manager.create_order(coords)
        new_riders = self._dispatch_pending()
        rider = self.get_rider(order.rider_id) if order.rider_id is not None else None
        return {
            "order": order,
            "rider": rider,
            "new_rider_added": bool(new_riders),
            "new_riders": new_riders,
        }

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one tick."""
        self.tick_count += 1
        globalvar.set_value("tick", self.tick_count)
        self._dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the rest of the fleet running
                logger.exception("Rider #%s failed during tick %s", rider.rider_id, self.tick_count)
                rider.recover()

    def recover(self) -> None:
        """Repair every rider after an unexpected error."""
        for rider in self.riders:
            rider.recover()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system."""
        return {
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_counter": self.rider_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str) -> str:
        """Write the system snapshot to a JSON file and return the path."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to the JSON file.

    Returns:
        Parsed configuration dict, or an empty dict if the file is missing or
        invalid.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def init_system() -> SystemManager:
    """Initialise global variables and create the system manager.

    Sets funds to 1000, an empty rider list, rider id counter to 0 and the
    running flag to True. Parameters are overridden by ``config.json`` when
    present.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(DEFAULT_CONFIG_PATH)
    system = SystemManager(config)
    logger.info("System initialised with funds %s", system.funds)
    return system
