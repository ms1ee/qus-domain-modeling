"""System initialization, fund and rider resource management, and the tick loop.

``init_system`` sets up the global registry from defaults and an optional
JSON configuration file. ``SystemManager`` owns recruitment, dispatch, the
per-tick simulation step, error recovery and state persistence.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import IDLE, PICKING_UP, DELIVERING, Rider

logger = logging.getLogger("dispatch.system")

CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Unknown keys are ignored. Missing or malformed files keep the defaults.

    Args:
        path: Path to the JSON file, or None.

    Returns:
        A copy of the effective configuration.
    """
    if not path or not os.path.exists(path):
        return dict(CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s", path, exc)
        return dict(CONFIG)
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object", path)
        return dict(CONFIG)
    for key in CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            CONFIG[key] = value
    return dict(CONFIG)


def init_system(config_path: Optional[str] = None) -> None:
    """Initialize the global registry to the startup state.

    Args:
        config_path: Optional path to a JSON configuration file.
    """
    load_config(config_path)
    globalvar._init()
    globalvar.set_value("funds", CONFIG["initial_funds"])
    logger.info("System initialized with funds=%s", CONFIG["initial_funds"])


class SystemManager:
    """Manages funds, riders, dispatching and the simulation tick.

    All state lives in the global registry (see ``globalvar``), so a
    SystemManager can be created at any time after ``init_system``.
    """

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ #
    # Read-only state
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Request that the main loop exit."""
        globalvar.set_value("running", False)

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for a rider."""
        return self.order_manager.pending_orders()

    def idle_riders(self) -> List[Rider]:
        """Return riders that are free to accept orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    # ------------------------------------------------------------------ #
    # Funds and rider resources
    # ------------------------------------------------------------------ #
    def adjust_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to system funds.

        Args:
            amount: Signed amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    def create_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The created Rider, already registered in the rider list.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Created rider #%d", counter)
        return rider

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit one rider if funds allow, deducting the recruitment cost.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if self.funds < CONFIG["recruit_threshold"]:
            return None
        self.adjust_funds(-CONFIG["recruit_cost"])
        return self.create_rider()

    def try_recruit(self) -> int:
        """Recruit riders while pending orders exceed idle riders.

        Returns:
            Number of riders recruited.
        """
        recruited = 0
        while len(self.pending_orders()) > len(self.idle_riders()):
            if self.recruit_rider() is None:
                break
            recruited += 1
        if recruited:
            logger.info("Recruited %d rider(s); funds=%d", recruited, self.funds)
        return recruited

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False if missing or busy.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if not rider.is_idle():
                    return False
                self.riders.remove(rider)
                logger.info("Removed rider #%d", rider_id)
                return True
        return False

    # ------------------------------------------------------------------ #
    # Dispatch and simulation
    # ------------------------------------------------------------------ #
    def dispatch(self) -> Tuple[int, List[Tuple[Order, Rider]]]:
        """Recruit riders if needed, then assign all assignable pending orders.

        Returns:
            Tuple of (number of riders recruited, list of (order, rider) pairs).
        """
        recruited = self.try_recruit()
        assigned = self.order_manager.assign_pending()
        return recruited, assigned

    def tick(self) -> List[str]:
        """Advance the simulation by one tick.

        Increments the clock once, moves every rider without advancing the
        clock again, and dispatches pending orders. Exceptions raised by a
        single rider are contained, logged, and followed by a consistency
        repair.

        Returns:
            List of warning messages produced during the tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        errors: List[str] = []
        for rider in list(self.riders):
            try:
                rider.move(advance_clock=False)
            except Exception as exc:  # error containment per rider
                message = f"rider #{rider.rider_id} movement failed: {exc}"
                logger.exception(message)
                errors.append(message)
        errors.extend(self.recover())
        self.dispatch()
        return errors

    def recover(self) -> List[str]:
        """Check and repair system state consistency.

        Repairs:
            * Orders already assigned or completed are removed from pending.
            * Riders in a non-idle state with no active order become idle.
            * Riders with an active order but idle state resume pickup/delivery.

        Returns:
            Descriptions of the repairs made.
        """
        fixes: List[str] = []
        pending = globalvar.get_value("pending_orders", [])
        for order in list(pending):
            if order.rider_id is not None or order.is_completed:
                pending.remove(order)
                fixes.append(f"removed order #{order.id} from pending queue")
        for rider in self.riders:
            current = rider.current_order()
            if current is None and rider.state != IDLE:
                rider.state = IDLE
                rider.special_case = False
                fixes.append(f"reset rider #{rider.rider_id} to idle")
            elif current is not None and rider.state == IDLE:
                if current.status == "delivering":
                    rider.state = DELIVERING
                else:
                    rider.state = PICKING_UP
                    current.mark_picking_up()
                fixes.append(f"resumed rider #{rider.rider_id} on order #{current.id}")
        for fix in fixes:
            logger.warning("Recovery: %s", fix)
        return fixes

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serializable dict."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0) or 0),
            "config": dict(CONFIG),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.all_orders()],
            "pending_order_ids": [order.id for order in self.pending_orders()],
        }

    def save_state(self, path: str) -> bool:
        """Write a JSON snapshot of the system state to ``path``.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True
