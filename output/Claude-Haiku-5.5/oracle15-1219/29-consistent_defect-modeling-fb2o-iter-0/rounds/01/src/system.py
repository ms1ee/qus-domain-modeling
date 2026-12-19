"""System initialisation, rider resource management and persistence."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order_model import STATUS_PENDING
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "state_file": "dispatch_state.json",
}


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Only keys that exist in DEFAULT_CONFIG are accepted.

    Args:
        config_path: Path to the JSON configuration file. May be None or
            point to a missing file, in which case defaults are used.

    Returns:
        A dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if not config_path or not os.path.exists(config_path):
        return config
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    config[key] = data[key]
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s", config_path, exc)
    return config


class SystemManager:
    """Core manager for funds, riders and the running state.

    All mutable state lives in the globalvar module so that other modules
    can access it consistently.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create a manager using the given configuration.

        Args:
            config: Configuration dictionary (see DEFAULT_CONFIG).
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", True))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running_state", bool(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> list:
        """The complete order history."""
        return globalvar.get_value("orders")

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        self.running_state = False

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    def recruit_rider(self) -> Rider:
        """Create a new rider, charging the recruitment cost.

        Returns:
            The newly created idle Rider.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self.funds = self.funds - int(self.config["recruit_cost"])
        logger.info("recruited rider %d, funds now %d", new_id, self.funds)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the list.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE:
            return False
        self.riders.remove(rider)
        return True

    # ------------------------------------------------------------------
    # Capacity and counting
    # ------------------------------------------------------------------
    def idle_rider_count(self) -> int:
        """Number of riders in the idle state."""
        return sum(1 for rider in self.riders if rider.state == STATE_IDLE)

    def pending_order_count(self) -> int:
        """Number of orders waiting for assignment."""
        return sum(1 for order in self.orders
                   if order.status == STATUS_PENDING)

    def ensure_capacity(self) -> int:
        """Recruit riders while pending orders exceed idle riders.

        Recruitment requires funds of at least ``recruit_threshold``.

        Returns:
            The number of riders recruited.
        """
        created = 0
        pending = self.pending_order_count()
        idle = self.idle_rider_count()
        threshold = int(self.config["recruit_threshold"])
        while pending > idle and self.funds >= threshold:
            self.recruit_rider()
            idle += 1
            created += 1
        return created

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Every rider moves once. Riders do not block one another, so no
        path deadlock can occur; consistency is verified after each tick.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        for rider in list(self.riders):
            rider.move()
        for message in self.check_consistency():
            logger.warning(message)

    def check_consistency(self) -> List[str]:
        """Verify rider states against their order lists and repair them.

        Returns:
            Messages describing each repair performed.
        """
        issues: List[str] = []
        for rider in self.riders:
            message = rider.resync_state()
            if message:
                issues.append(message)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system."""
        return {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }

    def save_state(self, path: Optional[str] = None) -> bool:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file. Defaults to the configured state file.

        Returns:
            True on success, False if the file could not be written.
        """
        target = path or str(self.config["state_file"])
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
            logger.info("state saved to %s", target)
            return True
        except OSError as exc:
            logger.error("could not save state to %s: %s", target, exc)
            return False


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and return a configured SystemManager.

    Resets globals to defaults, loads the optional JSON configuration,
    and sets the starting funds accordingly.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("funds", int(config["initial_funds"]))
    manager = SystemManager(config)
    logger.info("system initialised with funds %s", manager.funds)
    return manager
