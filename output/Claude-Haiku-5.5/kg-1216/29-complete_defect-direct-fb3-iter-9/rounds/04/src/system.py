"""System-level state management: funds, rider lifecycle, ticks, persistence."""

import json
import logging
import os
import tempfile
from typing import List, Optional

import globalvar
from config import (
    INITIAL_FUNDS,
    RECRUIT_COST,
    RECRUIT_THRESHOLD,
    STATE_FILE_VERSION,
)
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from rider import STATE_IDLE, STATE_PICKING_UP, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, the rider list, the simulated clock, and persistence.

    All state lives in :mod:`globalvar` so every module sees the same values.
    """

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The live rider list (dynamic array)."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Funds and recruitment
    # ------------------------------------------------------------------
    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the system funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.

        Raises:
            TypeError: If ``amount`` is not an integer.
        """
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError("amount must be an integer")
        globalvar.set_value("funds", self.funds + amount)
        return self.funds

    def can_recruit(self) -> bool:
        """Return True when funds meet the recruitment threshold."""
        return self.funds >= RECRUIT_THRESHOLD

    def recruit_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID.

        The recruitment cost is deducted from the funds.

        Returns:
            The newly created Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        globalvar.set_value("funds", self.funds - RECRUIT_COST)
        logger.info("Recruited rider #%s (funds now %s)", counter, self.funds)
        return rider

    def auto_recruit(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Returns:
            List of riders created by this call (possibly empty).
        """
        created: List[Rider] = []
        while self.can_recruit():
            created.append(self.recruit_rider())
        return created

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != STATE_IDLE:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider #%s", rider_id)
        return True

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def advance_tick(self) -> int:
        """Increment the simulated clock by one tick and return it."""
        tick = self.tick_count + 1
        globalvar.set_value("tick", tick)
        return tick

    def move_riders(self) -> None:
        """Move every rider by one tick with conflict avoidance.

        Riders are processed in ID order. A rider whose next cell is occupied
        by another rider waits (up to ``MAX_WAIT_TICKS`` ticks), which prevents
        collisions while the bounded wait prevents deadlock. Exceptions raised
        while moving one rider are logged and that rider's route is reset, so
        the rest of the fleet keeps running.
        """
        riders = sorted(self.riders, key=lambda r: r.rider_id)
        for rider in riders:
            others = {(o.x, o.y) for o in riders if o is not rider}
            here = (rider.x, rider.y)
            try:
                nxt = rider.peek_next_position()
                blocked = nxt != here and nxt in others
                rider.move(blocked=blocked)
            except Exception:  # noqa: BLE001 - recover per rider
                logger.exception("Movement failed for rider #%s; resetting route", rider.rider_id)
                rider.path = []

    def tick(self) -> None:
        """Advance simulated time by one tick and move all riders."""
        self.advance_tick()
        self.move_riders()

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider/order state.

        Returns:
            Human-readable descriptions of the repairs made (empty if healthy).
        """
        fixes: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                fixes.append(f"duplicate rider id {rider.rider_id} detected")
            seen_ids.add(rider.rider_id)
            if rider.orders and rider.state == STATE_IDLE:
                rider.state = STATE_PICKING_UP
                rider.path = []
                fixes.append(f"rider #{rider.rider_id} had orders while idle; set to picking up")
            if not rider.orders and rider.state != STATE_IDLE:
                rider.state = STATE_IDLE
                rider.path = []
                fixes.append(f"rider #{rider.rider_id} had no orders; reset to idle")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    order.rider_id = rider.rider_id
                    fixes.append(f"order #{order.id} linked to rider #{rider.rider_id}")
        assigned_ids = {o.id for r in self.riders for o in r.orders}
        for order in globalvar.get_value("orders", []) or []:
            if order.status not in (STATUS_PENDING, STATUS_COMPLETED) and order.id not in assigned_ids:
                order.status = STATUS_PENDING
                order.rider_id = None
                fixes.append(f"order #{order.id} was orphaned; returned to pending queue")
        for text in fixes:
            logger.warning("Consistency fix: %s", text)
        return fixes

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write system parameters, funds, riders, and orders to JSON atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        from config import (  # local import keeps module-level namespace small
            DEFAULT_SPEED, MAX_ORDERS_PER_RIDER, ORDER_FEE, RECRUIT_THRESHOLD as THRESH,
        )

        data = {
            "version": STATE_FILE_VERSION,
            "params": {
                "recruit_threshold": THRESH,
                "recruit_cost": RECRUIT_COST,
                "order_fee": ORDER_FEE,
                "default_speed": DEFAULT_SPEED,
                "max_orders_per_rider": MAX_ORDERS_PER_RIDER,
            },
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders", []) or [])],
        }
        directory = os.path.dirname(os.path.abspath(path))
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(tmp_path, path)
        except OSError:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
        logger.info("State saved to %s", path)

    def load_state(self, path: str) -> bool:
        """Restore state from a JSON file written by :meth:`save_state`.

        The file is fully parsed before any global state is replaced, so a
        corrupt file leaves the current state untouched.

        Args:
            path: Source file path.

        Returns:
            True on success, False if the file is missing or invalid.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            by_id = {o.id: o for o in orders}
            riders = [Rider.from_dict(d, by_id) for d in data.get("riders", [])]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.error("Failed to load state from %s: %s", path, exc)
            return False

        globalvar.set_value("funds", int(data.get("funds", INITIAL_FUNDS)))
        globalvar.set_value("tick", int(data.get("tick", 0)))
        globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders)
        self.check_consistency()
        logger.info("State loaded from %s", path)
        return True


def init_system() -> SystemManager:
    """Initialise global variables and return a ready SystemManager.

    Sets funds to the initial value, an empty rider list, rider ID counter 0,
    the running flag to True, and tick 0.

    Returns:
        A SystemManager bound to the freshly initialised globals.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    return SystemManager()
