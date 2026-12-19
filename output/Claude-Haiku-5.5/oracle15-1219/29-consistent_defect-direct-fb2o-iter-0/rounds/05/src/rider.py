"""Rider model: state machine, movement along streets and event logging.

Rider states:
    0 = idle            (available)
    1 = picking up      (en route to the restaurant)
    2 = delivering      (en route to the customer)

Transitions (performed inside :meth:`Rider.move`):
    idle -> picking up        when an order is assigned (appended to ``orders``)
    picking up -> delivering  on arrival at the restaurant
    delivering -> picking up  on delivery completion if more orders are queued
    delivering -> idle        on delivery completion when no orders remain

A completed order is removed from the rider's working ``orders`` list; the
complete delivery history remains in the global order history and in the
rider's ``log``.

Each call to :meth:`Rider.move` advances the simulation clock by one tick,
unless the clock is being advanced by ``SystemManager.tick`` (which then moves
all riders in a single shared tick).
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_START = (400, 400)
DEFAULT_SPEED = 10

Point = Tuple[int, int]


def _config() -> Dict[str, Any]:
    """Return the system configuration dictionary (empty if unset)."""
    return globalvar.get_value("config") or {}


def _current_tick() -> int:
    """Return the current simulation tick."""
    return globalvar.get_value("tick") or 0


class Rider:
    """A delivery rider that moves along roads and serves queued orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates on the 800x800 map.
        speed: Distance units travelled per tick.
        state: One of IDLE, PICKING_UP, DELIVERING.
        orders: Orders currently assigned to the rider and not yet completed.
        special_case: True while travelling in a straight line to the target.
        log: Chronological list of event dictionaries with keys
            ``event``, ``order_id``, ``time``, ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = DEFAULT_START[0],
        y: int = DEFAULT_START[1],
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider and register it in the global rider list.

        Args:
            rider_id: Unique positive integer identifier.
            x: Starting x coordinate.
            y: Starting y coordinate.
            speed: Units per tick; defaults to the configured ``rider_speed``.

        Raises:
            ValueError: If the id or speed is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer")
        cfg = _config()
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed if speed is not None else cfg.get("rider_speed", DEFAULT_SPEED))
        if self.speed <= 0:
            raise ValueError("speed must be positive")
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: Set[int] = set()

        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        riders[:] = [r for r in riders if r.rider_id != rider_id]
        riders.append(self)

        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Basic queries
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self) -> Point:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def status(self) -> int:
        """Alias of :attr:`state`."""
        return self.state

    def current_order(self) -> Optional[Any]:
        """Return the oldest open order, or ``None`` if there is none."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of open (not completed) assigned orders."""
        return sum(1 for order in self.orders if order.status != "completed")

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def accept_order(self, order: Any) -> None:
        """Accept an order that is present in ``orders``.

        Logs an ``accepted_order`` event once per order. An idle rider
        transitions to PICKING_UP; a busy rider keeps its state and queues it.

        Args:
            order: The Order object that was assigned.
        """
        if order.id in self._accepted_ids:
            return
        self._accepted_ids.add(order.id)
        if order.status == "pending":
            order.status = "assigned"
            order.rider_id = self.rider_id
            order.assigned_tick = _current_tick()
        if self.state == IDLE:
            self.state = PICKING_UP
        self._record("accepted_order", order.id)

    def _sync_orders(self) -> None:
        """Detect orders appended directly to ``orders`` and accept them."""
        for order in list(self.orders):
            if order.status != "completed" and order.id not in self._accepted_ids:
                self.accept_order(order)

    # ------------------------------------------------------------------
    # Movement and state transitions
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Order of operations within one tick:
          1. Advance the clock (unless the system tick loop owns it).
          2. Accept any orders appended to ``orders`` since the last tick.
          3. If there is no open order, become idle.
          4. If already at the target, perform the arrival transition.
          5. Otherwise move up to ``speed`` units along the street route, and
             if the target is reached by this movement, perform the arrival
             transition in the same tick.
        """
        self._advance_clock()
        self._sync_orders()

        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                self.state = IDLE
                self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos

        if self.position == target:
            self._arrive(order)
            return

        self.special_case = self._is_straight_line(target)
        self._advance_towards(target)

        if self.position == target:
            self._arrive(order)

    def _arrive(self, order: Any) -> None:
        """Perform the state transition for arriving at the current target."""
        if self.state == PICKING_UP:
            order.mark_picked_up(_current_tick())
            self.state = DELIVERING
            self.special_case = False
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(_current_tick())
            self._record("delivered_to_customer", order.id)
            if order in self.orders:
                self.orders.remove(order)
            next_order = self.current_order()
            self.state = PICKING_UP if next_order is not None else IDLE
            self.special_case = False

    @staticmethod
    def _advance_clock() -> None:
        """Advance the global tick unless a system tick loop owns the clock."""
        if globalvar.get_value("tick_lock"):
            return
        globalvar.set_value("tick", _current_tick() + 1)

    def _is_straight_line(self, target: Point) -> bool:
        """Return True when the rider is directly above or below ``target``."""
        return self.position != target and (self.x == target[0] or self.y == target[1])

    def _advance_towards(self, target: Point) -> None:
        """Consume this tick's movement budget along the planned path."""
        budget = self.speed
        path = PathPlanner.plan(self.position, target)
        for waypoint in path[1:]:
            while budget > 0 and self.position != waypoint:
                if self.x != waypoint[0]:
                    delta = waypoint[0] - self.x
                    step = min(budget, abs(delta))
                    self.x += step if delta > 0 else -step
                else:
                    delta = waypoint[1] - self.y
                    step = min(budget, abs(delta))
                    self.y += step if delta > 0 else -step
                budget -= step
            if budget == 0:
                break

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log."""
        tick = _current_tick()
        entry = {
            "event": event,
            "order_id": order_id,
            "time": tick,
            "tick": tick,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "active_orders": self.active_order_count(),
            "log": list(self.log),
        }
