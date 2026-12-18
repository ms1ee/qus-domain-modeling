"""System initialization, rider recruitment, consistency checks and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_start_x": 400,
    "rider_start_y": 400,
    "max_wait_ticks": 3,
    "max_ticks_per_order": 1000,
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored; invalid or missing files are logged and the
    defaults are used.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A complete configuration dictionary.
    """
    config: Dict[str, int] = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("config file %s not found; using defaults", path)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read config %s: %s", path, exc)
    else:
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                value = data.get(key)
                if type(value) is int:
                    config[key] = value
    return config


def build_grid() -> Dict[str, Any]:
    """Describe the map: 8x8 cells of 100 units; nodes at multiples of 100.

    Returns:
        Dictionary with map size, cell size, cell count and node list.
    """
    nodes = [(x, y)
             for x in range(0, MAP_SIZE + 1, CELL_SIZE)
             for y in range(0, MAP_SIZE + 1, CELL_SIZE)]
    return {"map_size": MAP_SIZE, "cell_size": CELL_SIZE,
            "cells": GRID_CELLS, "nodes": nodes}


def init_system(config: Optional[Dict[str, int]] = None) -> None:
    """Initialise global state: funds, riders, counters, running flag, grid.

    Args:
        config: Optional parameter overrides (see DEFAULT_CONFIG).
    """
    globalvar._init()
    cfg: Dict[str, int] = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", cfg["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("grid", build_grid())
    logger.info("system initialised with funds=%s", cfg["initial_funds"])


class SystemManager:
    """Manages funds, riders and simulated time for the whole system."""

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Initialise the system with optional configuration overrides.

        Args:
            config: Optional parameter overrides.
        """
        init_system(config)

    # Accessors ---------------------------------------------------------
    @property
    def config(self) -> Dict[str, int]:
        """Return the active configuration."""
        return globalvar.get_value("config")

    @property
    def funds(self) -> int:
        """Return the current system fund balance."""
        return globalvar.get_value("funds")

    @property
    def riders(self) -> List[Rider]:
        """Return the live rider list."""
        return globalvar.get_value("riders")

    @property
    def time(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_tick()

    def add_funds(self, amount: int) -> None:
        """Add (or subtract, if negative) an amount from system funds."""
        globalvar.set_value("funds", self.funds + amount)

    def idle_riders(self) -> List[Rider]:
        """Return all riders in the idle state."""
        return [r for r in self.riders if r.state == IDLE]

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # CRUD on riders ---------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a rider at the configured start point and register it.

        Riders register themselves in the global list on creation, so the
        list is only appended here if the rider is somehow missing.

        Returns:
            The newly created Rider.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, x=self.config["rider_start_x"],
                      y=self.config["rider_start_y"])
        if not any(r is rider for r in self.riders):
            self.riders.append(rider)
        logger.info("recruited rider %s", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no active orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.active_orders:
            return False
        self.riders.remove(rider)
        logger.info("removed rider %s", rider_id)
        return True

    def try_recruit(self, pending_count: int) -> Optional[Rider]:
        """Recruit a new rider if funds allow and demand exceeds idle riders.

        Trigger: funds >= recruit_threshold and pending orders > idle riders.
        Cost: recruit_cost is deducted from funds.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < self.config["recruit_threshold"]:
            return None
        if pending_count <= len(self.idle_riders()):
            return None
        self.add_funds(-self.config["recruit_cost"])
        return self.create_rider()

    # Simulation -------------------------------------------------------
    def tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        Errors raised by a single rider are logged and that rider's state is
        repaired so the rest of the system keeps running.

        Returns:
            The new simulated tick.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("error moving rider %s; repairing", rider.rider_id)
                rider.repair_state()
        return self.time

    def repair_all(self) -> None:
        """Repair the state of every rider (error recovery)."""
        for rider in self.riders:
            rider.repair_state()

    def check_consistency(self) -> List[str]:
        """Check system state and return a list of problems (empty if OK)."""
        issues: List[str] = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        seen = set()
        max_id = 0
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            max_id = max(max_id, rider.rider_id)
            if rider.state not in (IDLE, PICKING_UP, DELIVERING):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            active = rider.active_orders
            if rider.state == IDLE and active:
                issues.append(f"rider {rider.rider_id} is idle but has active orders")
            if rider.state != IDLE and not active:
                issues.append(f"rider {rider.rider_id} is busy without active orders")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} is outside the map")
        counter = globalvar.get_value("rider_id_counter") or 0
        if counter < max_id:
            issues.append("rider id counter is behind existing riders")
        return issues

    # Persistence ------------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of config, riders and orders."""
        return {
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "config": self.config,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path: str) -> bool:
        """Save the snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("could not save state to %s: %s", path, exc)
            return False
        logger.info("state saved to %s", path)
        return True
