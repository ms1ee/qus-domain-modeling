"""System-level state management: funds, riders and the main tick loop."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import DEFAULT_CONFIG, load_config
from rider import Rider, STATE_NAMES

logger = logging.getLogger(__name__)


class SystemManager:
    """Manage system funds, the rider list and simulated time."""

    def __init__(self) -> None:
        """Create a manager bound to the global store (see :func:`init_system`)."""
        pass

    # ----- parameters and state accessors -------------------------------
    def get_param(self, key: str) -> Any:
        """Return a configuration parameter, falling back to defaults."""
        cfg = globalvar.get_value("config") or {}
        return cfg.get(key, DEFAULT_CONFIG[key])

    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def tick_count(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0) or 0)

    # ----- rider CRUD and recruitment -----------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def idle_riders(self) -> List[Rider]:
        """Return riders in state idle with no assigned orders."""
        return [r for r in self.riders if r.state == 0 and not r.orders]

    def create_rider(self) -> Rider:
        """Recruit a new rider, deducting the recruitment cost.

        The rider registers itself in the global rider list on creation.

        Returns:
            The newly created rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        if not any(r is rider for r in self.riders):
            self.riders.append(rider)
        self.funds = self.funds - int(self.get_param("recruit_cost"))
        logger.info("Recruited rider %s; funds now %s", counter, self.funds)
        return rider

    def recruit_if_needed(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new rider, or None if no recruitment happened.
        """
        if self.funds >= int(self.get_param("recruit_min_funds")) and \
                pending_count > len(self.idle_riders()):
            return self.create_rider()
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the list.

        Returns:
            True if the rider was removed, False if not found.

        Raises:
            RuntimeError: If the rider still has assigned orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        if rider.orders:
            raise RuntimeError(f"Rider {rider_id} still has active orders")
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    # ----- time -----------------------------------------------------------
    def tick(self, count: int = 1) -> None:
        """Advance the simulation by ``count`` ticks.

        Each tick increments the clock and moves every rider once.
        """
        for _ in range(count):
            globalvar.set_value("tick", self.tick_count + 1)
            for rider in list(self.riders):
                rider.move()

    # ----- reporting and persistence -------------------------------------
    def status_snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of funds, time and every rider's state."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_count": len(self.riders),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "state": r.state,
                    "state_name": STATE_NAMES.get(r.state, "unknown"),
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
        }

    def check_consistency(self) -> List[str]:
        """Check internal invariants and return a list of problem descriptions."""
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"Rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == 0 and rider.orders:
                issues.append(f"Rider {rider.rider_id} is idle but has orders")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"Rider {rider.rider_id} is out of map bounds")
        for order in globalvar.get_value("orders") or []:
            if order.status == "completed":
                continue
            if order.rider_id is not None and order.rider_id not in ids:
                issues.append(f"Order {order.id} refers to missing rider {order.rider_id}")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "config": globalvar.get_value("config") or {},
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Raises:
            OSError: If the file cannot be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            raise
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and return the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter 0, running
    state True, an empty order list and tick 0.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A ready-to-use :class:`SystemManager`.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("orders", [])
    globalvar.set_value("tick", 0)
    logger.info("System initialised with funds=%s", config["initial_funds"])
    return SystemManager()
