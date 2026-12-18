"""System manager: funds, rider pool, recruitment, ticks and persistence."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import STATUS_COMPLETED
from rider import DEFAULT_SPEED, SPAWN_X, SPAWN_Y, Rider

logger = logging.getLogger(__name__)

CONFIG_KEYS = ("recruit_threshold", "recruit_cost", "rider_speed")


def init_system() -> "SystemManager":
    """Initialise global variables and create the system manager.

    Returns:
        The newly created SystemManager instance. It is also stored in the
        global variable store under the key ``"system"``.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    return manager


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self) -> None:
        """Create the manager using the values held in the global store."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global-backed properties
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def idle_riders(self) -> List[Rider]:
        """Return riders that currently have no active order."""
        return [rider for rider in self.riders if rider.is_idle()]

    def find_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def add_rider(self) -> Rider:
        """Create a new rider at the spawn point and register it.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        speed = int(globalvar.get_value("rider_speed", DEFAULT_SPEED))
        rider = Rider(self.rider_id_counter, SPAWN_X, SPAWN_Y, speed)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def maybe_recruit(self) -> int:
        """Recruit riders while funds allow and demand exceeds idle riders.

        Trigger: funds >= threshold and pending orders > idle riders.
        Each recruit costs ``recruit_cost`` from the funds.

        Returns:
            Number of riders recruited.
        """
        threshold = int(globalvar.get_value("recruit_threshold", 300))
        cost = int(globalvar.get_value("recruit_cost", 500))
        added = 0
        while (
            self.funds >= threshold
            and len(self.order_manager.pending) > len(self.idle_riders())
        ):
            self.funds = self.funds - cost
            self.add_rider()
            added += 1
        return added

    # ------------------------------------------------------------------
    # Orders and simulation
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order, recruit if needed and assign it.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).

        Returns:
            Dictionary with keys ``order`` (Order), ``new_rider`` (bool) and
            ``rider`` (Rider or None if the order is still pending).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self.maybe_recruit()
        self.order_manager.assign_pending()
        rider = self.find_rider(order.rider_id)
        return {"order": order, "new_rider": recruited > 0, "rider": rider}

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves, pending orders are re-evaluated and recruitment is
        checked.

        Returns:
            The new current tick value.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            rider.move()
        self.maybe_recruit()
        self.order_manager.assign_pending()
        return self.current_tick

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON configuration file.

        Recognised keys: ``initial_funds``, ``recruit_threshold``,
        ``recruit_cost`` and ``rider_speed``.

        Args:
            path: Path of the JSON file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file is not valid JSON.
        """
        with open(path, "r", encoding="utf-8") as handle:
            config = json.load(handle)
        if "initial_funds" in config:
            self.funds = int(config["initial_funds"])
        for key in CONFIG_KEYS:
            if key in config:
                globalvar.set_value(key, int(config[key]))
        logger.info("Loaded configuration from %s", path)

    def save_state(self, path: str) -> None:
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        state = {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
            "pending_order_ids": [o.id for o in self.order_manager.pending],
            "completed_order_count": len(self.order_manager.completed_orders()),
            "status_completed": STATUS_COMPLETED,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        logger.info("State saved to %s", path)
