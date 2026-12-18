"""System-level state: funds, rider management and simulation stepping."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from config import Config
from globalvar import _init, get_value, set_value
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

_EVENTS_REPORTED = ("arrived_at_merchant", "delivered_to_customer")


class SystemManager:
    """Owns the system funds, the rider list and the simulation clock.

    Attributes:
        config: Active configuration.
        funds: Current system funds (may become negative).
        rider_id_counter: Last issued rider identifier.
        is_running: Whether the main loop should keep running.
        current_tick: Number of ticks simulated so far.
    """

    def __init__(self, config: Config) -> None:
        """Create the manager with the initial funds from ``config``.

        Args:
            config: Configuration to use.
        """
        self.config = config
        self.funds = int(config.initial_funds)
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0

    def riders(self) -> List[Rider]:
        """Return the live rider list stored in the global variables."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def idle_rider_count(self) -> int:
        """Return the number of riders in the idle state."""
        return sum(1 for rider in self.riders() if rider.state == STATE_IDLE)

    def create_rider(self) -> Rider:
        """Create a new rider at the spawn point and register it.

        Returns:
            The newly created rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders().append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no active orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True when the rider was removed, False otherwise.
        """
        riders = self.riders()
        for rider in riders:
            if rider.rider_id == rider_id:
                if rider.active_orders():
                    logger.warning("Rider %d still has active orders", rider_id)
                    return False
                riders.remove(rider)
                return True
        return False

    def maybe_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new rider, or None when no recruitment happened.
        """
        if self.funds < self.config.recruitment_threshold:
            return None
        if pending_count <= self.idle_rider_count():
            return None
        self.funds -= self.config.recruitment_cost
        return self.create_rider()

    def advance_tick(self) -> None:
        """Advance the simulation clock by one tick."""
        self.current_tick += 1
        set_value("current_tick", self.current_tick)

    def step(self) -> List[str]:
        """Simulate one tick: advance the clock and move every rider.

        Exceptions raised by a single rider are logged and that rider's
        state is resynchronised so the rest of the system keeps running.

        Returns:
            Human readable descriptions of arrival and delivery events.
        """
        self.advance_tick()
        events: List[str] = []
        for rider in list(self.riders()):
            before = len(rider.log)
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Rider %d failed to move; recovering",
                                 rider.rider_id)
                rider._clear_path()  # pylint: disable=protected-access
            for entry in rider.log[before:]:
                if entry["event"] in _EVENTS_REPORTED:
                    events.append(
                        f"tick {self.current_tick}: rider #{rider.rider_id} "
                        f"{entry['event'].replace('_', ' ')} "
                        f"(order #{entry['order_id']})")
            rider.sync_state()
        return events

    def stop(self) -> None:
        """Request the main loop to end."""
        self.is_running = False
        set_value("is_running", False)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": asdict(self.config),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders()
            ],
            "orders": [o.to_dict() for o in get_value("orders", [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)


def init_system(config: Optional[Config] = None) -> SystemManager:
    """Initialise global variables and the system manager.

    Args:
        config: Optional configuration; defaults are used when omitted.

    Returns:
        The initialised ``SystemManager``.
    """
    _init()
    cfg = config if config is not None else Config()
    set_value("config", cfg)
    manager = SystemManager(cfg)
    set_value("system", manager)
    set_value("riders", manager.riders())
    set_value("orders", [])
    set_value("order_id_counter", 0)
    set_value("current_tick", 0)
    set_value("is_running", True)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
