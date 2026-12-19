"""System initialisation and resource management.

Manages system funds, the rider list (CRUD), the rider ID counter, the
running flag, the simulation clock and JSON state persistence.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "rider_start_x": 400,
    "rider_start_y": 400,
}


def init_system(config: Optional[Dict[str, Any]] = None) -> None:
    """Initialise all global system parameters.

    Sets funds, the empty rider list, the rider id counter (0), the running
    flag (True), the tick counter (0), the order list and configuration.

    Args:
        config: Optional overrides for ``DEFAULT_CONFIG`` keys.
    """
    globalvar._init()
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", int(cfg["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("tick_lock", False)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    logger.info("System initialised with funds=%s", cfg["initial_funds"])


def find_rider(rider_id: int) -> Optional[Rider]:
    """Return the rider with ``rider_id`` or ``None`` if not found."""
    for rider in globalvar.get_value("riders") or []:
        if rider.rider_id == rider_id:
            return rider
    return None


def idle_rider_count() -> int:
    """Return how many riders are currently idle."""
    return sum(1 for rider in globalvar.get_value("riders") or [] if rider.state == IDLE)


class SystemManager:
    """Facade over the global system state (funds, riders, clock, persistence)."""

    # ------------------------------------------------------------------
    # Configuration and funds
    # ------------------------------------------------------------------
    @staticmethod
    def config(key: str) -> Any:
        """Return a configuration value by key."""
        return (globalvar.get_value("config") or DEFAULT_CONFIG)[key]

    @staticmethod
    def funds() -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds") or 0)

    @staticmethod
    def add_funds(amount: int) -> int:
        """Add ``amount`` (may be negative) to the fund balance and return it."""
        new_value = SystemManager.funds() + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    @staticmethod
    def tick_count() -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("tick") or 0)

    @staticmethod
    def is_running() -> bool:
        """Return the main loop running flag."""
        return bool(globalvar.get_value("running"))

    @staticmethod
    def stop() -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    @staticmethod
    def riders() -> List[Rider]:
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @staticmethod
    def create_rider() -> Rider:
        """Create a new rider using the auto-incrementing id counter."""
        counter = int(globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return Rider(
            counter,
            x=int(SystemManager.config("rider_start_x")),
            y=int(SystemManager.config("rider_start_y")),
            speed=int(SystemManager.config("rider_speed")),
        )

    @staticmethod
    def remove_rider(rider_id: int) -> bool:
        """Remove an idle rider with no open orders.

        Returns:
            True if removed, False if the rider is missing or busy.
        """
        rider = find_rider(rider_id)
        if rider is None or rider.active_order_count() > 0:
            return False
        SystemManager.riders().remove(rider)
        return True

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    @staticmethod
    def pending_order_count() -> int:
        """Return the number of orders not yet assigned to a rider."""
        return sum(1 for o in globalvar.get_value("orders") or [] if o.status == "pending")

    @staticmethod
    def maybe_recruit() -> Optional[Rider]:
        """Recruit a new rider if funds allow and demand exceeds idle capacity.

        Trigger: funds >= recruit_threshold and pending orders > idle riders.
        Cost: recruit_cost is deducted from funds.

        Returns:
            The new Rider, or ``None`` if no recruitment happened.
        """
        pending = SystemManager.pending_order_count()
        idle = idle_rider_count()
        if SystemManager.funds() >= int(SystemManager.config("recruit_threshold")) and pending > idle:
            SystemManager.add_funds(-int(SystemManager.config("recruit_cost")))
            rider = SystemManager.create_rider()
            logger.info("Recruited rider %d (funds now %d)", rider.rider_id, SystemManager.funds())
            return rider
        return None

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    @staticmethod
    def tick() -> int:
        """Advance the simulation by one tick and move every rider.

        The clock is advanced once here; riders do not advance it again while
        this loop runs. An exception raised by one rider is logged and does
        not stop the others.

        Returns:
            The new tick number.
        """
        new_tick = SystemManager.tick_count() + 1
        globalvar.set_value("tick", new_tick)
        globalvar.set_value("tick_lock", True)
        try:
            for rider in list(SystemManager.riders()):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - defensive recovery
                    logger.exception("Rider %s failed during tick %d", rider.rider_id, new_tick)
        finally:
            globalvar.set_value("tick_lock", False)
        return new_tick

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    @staticmethod
    def snapshot() -> Dict[str, Any]:
        """Return the complete system state as a JSON-serialisable dict."""
        return {
            "funds": SystemManager.funds(),
            "tick": SystemManager.tick_count(),
            "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
            "config": globalvar.get_value("config") or dict(DEFAULT_CONFIG),
            "riders": [r.to_dict() for r in SystemManager.riders()],
            "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
        }

    @staticmethod
    def save_state(path: str) -> str:
        """Write the system snapshot to ``path`` as JSON.

        The file is written to a temporary name and then atomically replaced.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(SystemManager.snapshot(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)
        return path
