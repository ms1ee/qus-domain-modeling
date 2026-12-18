"""Rider model: state machine, movement along streets and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Rider objects move at a fixed 20 units/tick (PRD 2.2). Recruited riders get
# their speed from the system configuration (10 units/tick, PRD 2.1).
DEFAULT_SPEED = 20
SPAWN_POSITION = (400, 400)
MAX_WAIT_TICKS = 3

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the simulated clock value."""
    return int(globalvar.get_value("current_tick", 0))


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned, including completed history.
        special_case: True while following a straight-line special route.
        path: Remaining waypoints toward the current destination.
        current_order: Order currently being executed, or None.
        wait_ticks: Consecutive ticks spent waiting for a blocked cell.
        log: Chronological list of status-change entries.
    """

    def __init__(self, rider_id: int, x: int = SPAWN_POSITION[0],
                 y: int = SPAWN_POSITION[1], speed: int = DEFAULT_SPEED) -> None:
        """Create a rider, register it in the global rider list and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed in units per tick.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.current_order: Optional[Any] = None
        self.wait_ticks: int = 0
        self.log: List[Dict[str, Any]] = []
        self._register()
        self._record("spawn", None)
        logger.debug("Rider %s spawned at (%s, %s)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------ registry
    def _register(self) -> None:
        """Insert this rider into the global ``"riders"`` list.

        Any existing entry with the same id is replaced so that lookups by id
        always return the most recently created rider.
        """
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        for index, existing in enumerate(riders):
            if existing is self or existing.rider_id == self.rider_id:
                riders[index] = self
                return
        riders.append(self)

    # ------------------------------------------------------------------ queries
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self) -> Point:
        """Current ``(x, y)`` location (alias of ``position``)."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def assigned_orders(self) -> List[Any]:
        """Return orders assigned to this rider that have not started yet."""
        return [o for o in self.orders if o.status in ("created", "assigned")]

    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": list(self.log),
        }

    # ------------------------------------------------------------- simulation
    def move(self) -> None:
        """Advance this rider by one tick.

        Handles the state transitions:
          * Idle -> Picking Up when an assigned order is accepted.
          * Picking Up -> Delivering on arrival at the restaurant.
          * Delivering -> Picking Up (next order) or Idle on delivery.
        """
        tick = _current_tick()
        if self.state == IDLE and not self._start_next_order(tick):
            return

        budget = self.speed
        while True:
            if self.path:
                budget = self._walk(budget)
                if self.path:
                    return
            if self.state == PICKING_UP:
                self._arrive_at_merchant(tick)
            elif self.state == DELIVERING:
                self._deliver_to_customer(tick)
                if self.state == IDLE:
                    return
            else:
                return
            if budget <= 0:
                return

    def reset_after_error(self) -> None:
        """Recover a rider whose tick raised an unexpected exception.

        The current order is returned to the ``assigned`` state so that it can
        be picked up again, and the rider becomes idle.
        """
        if self.current_order is not None and self.current_order.status != "completed":
            self.current_order.status = "assigned"
        self.current_order = None
        self.path = []
        self.state = IDLE
        self.special_case = False
        self.wait_ticks = 0
        self._record("recovered", None)
        logger.error("Rider %s recovered to idle after an error", self.rider_id)

    # ------------------------------------------------------------- internals
    def _record(self, event: str, order_id: Optional[int], tick: Optional[int] = None) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick() if tick is None else tick,
            "x": self.x,
            "y": self.y,
            "state": self.state_name(),
        })

    def _next_assigned_order(self) -> Optional[Any]:
        """Return the first order appended to this rider that has not started.

        Orders appended directly to ``rider.orders`` may still carry the
        ``created`` status; they are promoted to ``assigned`` here.
        """
        for order in self.orders:
            if order.status == "created":
                order.rider_id = self.rider_id
                order.status = "assigned"
                return order
            if order.status == "assigned":
                return order
        return None

    def _start_next_order(self, tick: int) -> bool:
        """Accept the next assigned order if one exists.

        Args:
            tick: Current simulated time.

        Returns:
            True if an order was accepted.
        """
        order = self._next_assigned_order()
        if order is None:
            return False
        self._begin_order(order, tick)
        return True

    def _begin_order(self, order: Any, tick: int) -> None:
        """Switch to the picking-up state toward the restaurant."""
        self.current_order = order
        self.state = PICKING_UP
        order.status = "picking_up"
        self.special_case = False
        self._record("accepted_order", order.id, tick)
        self._set_path(order.res_pos)

    def _set_path(self, target: Point) -> None:
        """Plan a path from the current position to ``target``."""
        self.path = PathPlanner.plan(self.position, target)
        self.special_case = len(self.path) == 1 and (
            self.x == target[0] or self.y == target[1]
        )

    def _is_occupied(self, pos: Point) -> bool:
        """Return True if another rider in motion currently stands on ``pos``.

        Idle riders do not block traffic.
        """
        riders = globalvar.get_value("riders") or []
        return any(
            r is not self and r.state != IDLE and (r.x, r.y) == pos
            for r in riders
        )

    def _walk(self, budget: int) -> int:
        """Move along the planned path using up to ``budget`` units.

        A blocked step makes the rider wait for up to ``MAX_WAIT_TICKS``
        ticks; afterwards it proceeds anyway to avoid deadlock.

        Args:
            budget: Remaining movement units for this tick.

        Returns:
            Unused movement budget.
        """
        while self.path and budget > 0:
            target = self.path[0]
            remaining = abs(target[0] - self.x) + abs(target[1] - self.y)
            if remaining == 0:
                self.path.pop(0)
                continue
            step = min(budget, remaining)
            nxt = PathPlanner.step_towards(self.position, target, step)
            if self._is_occupied(nxt) and self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                return 0
            self.wait_ticks = 0
            moved = abs(nxt[0] - self.x) + abs(nxt[1] - self.y)
            self.x, self.y = nxt
            budget -= moved
            if (self.x, self.y) == target:
                self.path.pop(0)
        return budget

    def _arrive_at_merchant(self, tick: int) -> None:
        """Handle arrival at the restaurant: Picking Up -> Delivering."""
        order = self.current_order
        if order is None:
            self.state = IDLE
            self.path = []
            return
        order.mark_picked_up(tick)
        self.state = DELIVERING
        self._record("arrived_at_merchant", order.id, tick)
        self._set_path(order.cus_pos)

    def _deliver_to_customer(self, tick: int) -> None:
        """Handle delivery completion: Delivering -> Picking Up or Idle."""
        order = self.current_order
        if order is None:
            self.state = IDLE
            self.path = []
            return
        order.complete(tick)
        self._record("delivered_to_customer", order.id, tick)
        self.current_order = None
        self.path = []
        self.special_case = False
        nxt = self._next_assigned_order()
        if nxt is not None:
            self._begin_order(nxt, tick)
        else:
            self.state = IDLE
            logger.debug("Rider %s is idle again", self.rider_id)
