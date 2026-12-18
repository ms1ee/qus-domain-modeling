"""System management: funds, rider recruitment, persistence and ticking."""

from __future__ import annotations

import copy
import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from rider import (STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP, Rider)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 25,
}


def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to a JSON configuration file, or None.

    Returns:
        Configuration dictionary containing every default key.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("config %s is not a JSON object; using defaults", path)
        return config
    for key in DEFAULT_CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
    if config["rider_speed"] <= 0:
        config["rider_speed"] = DEFAULT_CONFIG["rider_speed"]
    return config


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock."""

    def __init__(self, config: Dict[str, Any]) -> None:
        """Create the manager.

        Args:
            config: System parameters, as returned by ``load_config``.
        """
        self.config = config
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self) -> List[Rider]:
        """List of all registered riders."""
        return globalvar.get_value("riders", [])

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @property
    def sim_time(self) -> int:
        """Current simulated time in ticks."""
        return globalvar.get_value("sim_time", 0)

    def stop(self) -> None:
        """Clear the running flag so that the main loop exits."""
        globalvar.set_value("running", False)

    def _set_funds(self, value: int) -> None:
        """Store a new fund balance."""
        globalvar.set_value("funds", value)

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Increment and return the global rider ID counter."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def add_rider(self) -> Rider:
        """Create a new idle rider at the depot and register it.

        Returns:
            The newly created Rider.
        """
        rider = Rider(self.next_rider_id(), speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("rider %s recruited", rider.rider_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("rider %s removed", rider_id)
        return True

    def check_recruitment(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruited rider costs ``recruit_cost`` from the fund balance.

        Returns:
            List of riders recruited during this call.
        """
        recruited: List[Rider] = []
        threshold = self.config["recruit_threshold"]
        cost = self.config["recruit_cost"]
        while self.funds >= threshold:
            self._set_funds(self.funds - cost)
            recruited.append(self.add_rider())
        return recruited

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> List[str]:
        """Advance the whole system by one unit of simulated time.

        Returns:
            Human-readable descriptions of the events that happened.
        """
        before = {rider.rider_id: len(rider.log) for rider in self.riders}
        globalvar.set_value("sim_time", self.sim_time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the others running
                logger.exception("rider %s failed during tick", rider.rider_id)
                rider.reset()
        recruited = self.check_recruitment()
        try:
            self.orders.assign_pending()
        except Exception:
            logger.exception("pending order assignment failed")
        events: List[str] = []
        for rider in self.riders:
            start = before.get(rider.rider_id, 0)
            for entry in rider.log[start:]:
                events.append(format_event(rider.rider_id, entry))
        for rider in recruited:
            events.append(f"[t={self.sim_time}] new rider R{rider.rider_id} "
                          f"recruited (funds {self.funds})")
        self.repair()
        return events

    def check_consistency(self) -> List[str]:
        """Return descriptions of any state inconsistencies found.

        Returns:
            List of issue strings; empty when the system is consistent.
        """
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"R{rider.rider_id} is idle but has orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"R{rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order #{order.id} rider mismatch")
        return issues

    def repair(self) -> None:
        """Fix simple inconsistencies so that the simulation can continue."""
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                rider.reset()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write the riders, orders, funds and config to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "sim_time": self.sim_time,
            "funds": self.funds,
            "config": self.config,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders", []) or []],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("state saved to %s", path)


def format_event(rider_id: int, entry: Dict[str, Any]) -> str:
    """Format a rider log entry as a single display line."""
    order = f" order=#{entry['order_id']}" if entry.get("order_id") else ""
    return (f"[t={entry['time']}] R{rider_id} {entry['event']}{order} "
            f"at ({entry['x']},{entry['y']})")


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and the system manager.

    Resets the global store, loads configuration, sets the initial funds,
    and recruits the first rider when the funds reach the threshold.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", config["initial_funds"])
    manager = SystemManager(config)
    manager.check_recruitment()
    return manager
