"""System initialisation, fund management, rider recruitment and state checks."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import MAP_SIZE, PathPlanner
from rider import (
    STATE_IDLE,
    STATE_PICKING_UP,
    STATE_NAMES,
    Rider,
)
from order_model import STATUS_COMPLETED

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "rider_speed": 10,
    "rider_start_x": 435,
    "rider_start_y": 385,
    "max_orders_per_rider": 3,
}


def load_config_file(path: str) -> Dict[str, int]:
    """Load system parameters from a JSON configuration file.

    The file may either be a flat object of parameters or contain them under
    a "config" key. Unknown keys and non-integer values are ignored with a
    warning.

    Args:
        path: Path to the JSON file.

    Returns:
        Dictionary of valid configuration overrides (may be empty).
    """
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return {}
    section = data.get("config", data) if isinstance(data.get("config", data), dict) else {}
    overrides: Dict[str, int] = {}
    for key, value in section.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown config key %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("Ignoring invalid value for %s: %r", key, value)
            continue
        overrides[key] = value
    return overrides


class SystemManager:
    """Core manager for funds, riders and the running state.

    Responsibilities:
        * Track system funds (integer, may go negative through operations).
        * Create, list and remove riders (CRUD on the rider list).
        * Automatic recruitment when funds >= threshold and pending orders
          exceed idle riders.
        * Advance simulated time, consistency checks and state persistence.
    """

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Set up configuration and initial global state.

        Args:
            config: Optional overrides for DEFAULT_CONFIG.
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        globalvar.set_value("running", True)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def is_running(self) -> bool:
        """Return True while the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Request the main loop to stop."""
        globalvar.set_value("running", False)
        logger.info("System shutdown requested")

    # ------------------------------------------------------------------
    # Funds
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> None:
        """Add ``amount`` to the fund balance."""
        globalvar.set_value("funds", self.funds + int(amount))

    def deduct_funds(self, amount: int) -> bool:
        """Deduct ``amount`` from funds if the balance covers it.

        Returns:
            True if the deduction succeeded, False otherwise.
        """
        amount = int(amount)
        if amount > self.funds:
            return False
        globalvar.set_value("funds", self.funds - amount)
        return True

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Issue the next unique rider ID."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and hold no orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Recruit a new rider, charging the recruitment cost.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If funds are insufficient.
        """
        cost = int(self.config["recruit_cost"])
        if not self.deduct_funds(cost):
            raise RuntimeError("Insufficient funds to recruit a rider")
        rider = Rider(
            self.next_rider_id(),
            x=int(self.config["rider_start_x"]),
            y=int(self.config["rider_start_y"]),
            speed=int(self.config["rider_speed"]),
        )
        self.riders.append(rider)
        logger.info("Recruited rider %s (funds now %s)", rider.rider_id, self.funds)
        return rider

    def recruit_if_needed(self, pending_count: int) -> List[Rider]:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            List of riders created during this call.
        """
        created: List[Rider] = []
        threshold = int(self.config["recruit_threshold"])
        while self.funds >= threshold and pending_count > len(self.idle_riders()):
            try:
                created.append(self.create_rider())
            except RuntimeError:
                break
        return created

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the list.

        Returns:
            True if removed; False if the rider is missing or busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    # ------------------------------------------------------------------
    # Time
    # ------------------------------------------------------------------
    def tick(self, steps: int = 1) -> int:
        """Advance simulated time, moving every rider each tick.

        A failure inside one rider is logged and does not stop the others.

        Args:
            steps: Number of ticks to run.

        Returns:
            The simulated time after the steps.
        """
        for _ in range(max(0, int(steps))):
            globalvar.set_value("tick", self.current_tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # error recovery: keep simulation alive
                    logger.exception("Rider %s failed to move; resetting route", rider.rider_id)
                    rider.route = []
        return self.current_tick

    # ------------------------------------------------------------------
    # Consistency and recovery
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Inspect global state and return a list of detected problems."""
        issues: List[str] = []
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("Funds is not an integer")
        seen_ids = set()
        order_owner: Dict[int, int] = {}
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"Rider {rider.rider_id} out of map bounds")
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"Rider {rider.rider_id} is idle but holds orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.status == STATUS_COMPLETED:
                    issues.append(f"Completed order {order.id} still on rider {rider.rider_id}")
                if order.id in order_owner:
                    issues.append(f"Order {order.id} assigned to multiple riders")
                order_owner[order.id] = rider.rider_id
        return issues

    def repair_state(self) -> List[str]:
        """Repair inconsistent rider state and return descriptions of fixes."""
        fixes: List[str] = []
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders[:] = [o for o in rider.orders if o.status != STATUS_COMPLETED]
            if len(rider.orders) != before:
                fixes.append(f"Removed completed orders from rider {rider.rider_id}")
            if not rider.orders and rider.state != STATE_IDLE:
                rider.state = STATE_IDLE
                rider.route = []
                fixes.append(f"Reset rider {rider.rider_id} to idle")
            elif rider.orders and rider.state == STATE_IDLE:
                rider.state = STATE_PICKING_UP
                others = [r.position for r in self.riders if r is not rider]
                rider.route = PathPlanner.plan(rider.position, rider.orders[0].res_pos, others)
                fixes.append(f"Restarted pickup for rider {rider.rider_id}")
        return fixes

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> bool:
        """Write configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        data: Dict[str, Any] = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "pending_orders": [order.id for order in globalvar.get_value("pending_orders", [])],
            "order_history": globalvar.get_value("order_history", []),
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True

    @staticmethod
    def state_name(state: int) -> str:
        """Return the readable name for a rider state value."""
        return STATE_NAMES.get(state, "unknown")


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and create the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter 0,
    running state True, and tick 0. Optionally applies configuration
    overrides from a JSON file.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    overrides = load_config_file(config_path) if config_path else {}
    return SystemManager(overrides)
