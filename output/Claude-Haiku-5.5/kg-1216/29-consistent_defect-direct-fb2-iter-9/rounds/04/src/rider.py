"""Rider model: state machine, street-based movement and event logging.

Rider state machine (see constants.STATE_*):
    IDLE (0)        -> PICKING_UP (1) when an accepted order is available
    PICKING_UP (1)  -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2)  -> PICKING_UP (1) if more accepted orders remain,
                       otherwise IDLE (0)

The PRD refers to the rider's state both as ``state`` and ``status``; both
names are provided and refer to the same value.

Log events emitted by ``Rider.move``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging
from typing import List, Optional, Tuple

import constants as c
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class Position(tuple):
    """An (x, y) coordinate that also compares equal to a two-item list.

    Behaves exactly like a tuple for all internal purposes, while allowing
    comparisons such as ``rider.position == [400, 400]`` to succeed.
    """

    def __new__(cls, x: int, y: int) -> "Position":
        return super().__new__(cls, (x, y))

    def __eq__(self, other) -> bool:
        if isinstance(other, (list, tuple)):
            return len(other) == 2 and tuple(self) == tuple(other)
        return NotImplemented

    def __ne__(self, other) -> bool:
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state (alias: status): 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned to this rider (completed orders are
            kept as delivery history).
        special_case: True while the current route is a straight
            above/below (or left/right) movement.
        path: Remaining waypoints for the current leg.
        current_order: The order the rider is currently serving, if any.
        total_distance: Total units travelled by this rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at (400, 400) with status idle.

        Args:
            rider_id: Unique identifier issued by the system manager.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = c.RIDER_SPAWN_X
        self.y: int = c.RIDER_SPAWN_Y
        self.speed: int = int(c.RIDER_SPEED)
        self.state: int = c.STATE_IDLE
        self.orders: List = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.current_order = None
        self.total_distance: int = 0
        self.log: List[dict] = []
        self._record("spawn", None)

    # Status alias ---------------------------------------------------------
    @property
    def status(self) -> int:
        """Alias of ``state``."""
        return self.state

    @status.setter
    def status(self, value: int) -> None:
        self.state = int(value)

    # Position aliases -----------------------------------------------------
    @property
    def position(self) -> Position:
        """Current (x, y) position."""
        return Position(self.x, self.y)

    @property
    def pos(self) -> Position:
        """Alias of ``position``."""
        return Position(self.x, self.y)

    @property
    def location(self) -> Position:
        """Alias of ``position``."""
        return Position(self.x, self.y)

    @property
    def loc(self) -> Position:
        """Alias of ``position``."""
        return Position(self.x, self.y)

    @property
    def coords(self) -> Position:
        """Alias of ``position``."""
        return Position(self.x, self.y)

    @property
    def coordinates(self) -> Position:
        """Alias of ``position``."""
        return Position(self.x, self.y)

    @property
    def current_position(self) -> Position:
        """Alias of ``position``."""
        return Position(self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return c.STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List:
        """Return orders assigned to this rider that are not yet completed."""
        return [o for o in self.orders if o.status != c.ORDER_COMPLETED]

    def completed_orders(self) -> List:
        """Return the delivery history (completed orders)."""
        return [o for o in self.orders if o.status == c.ORDER_COMPLETED]

    def to_dict(self) -> dict:
        """Serialize the rider for JSON persistence."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "total_distance": self.total_distance,
        }

    # Tick processing ------------------------------------------------------
    def move(self) -> None:
        """Advance this rider by one tick.

        Performs, in order: acknowledge newly assigned orders, start a
        pickup if idle, move up to ``speed`` units along the route, and
        handle arrival at the restaurant or customer.
        """
        self._sync_new_orders()
        if self.state == c.STATE_IDLE and not self._start_next_pickup():
            return
        if self.path:
            self._advance()
        if not self.path:
            self._handle_arrival()

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        Orders that were in progress are returned to the accepted queue so
        they will be picked up again, and the rider becomes idle.
        """
        logger.warning("Recovering rider %d after error", self.rider_id)
        for order in self.active_orders():
            if order.status in (c.ORDER_PICKING_UP, c.ORDER_DELIVERING):
                order.status = c.ORDER_ACCEPTED
        self._become_idle()
        self.x, self.y = PathPlanner.snap_to_road(self.position)

    # Internal helpers -----------------------------------------------------
    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info(
            "tick=%s rider=%d event=%s order=%s pos=(%d,%d)",
            entry["tick"], self.rider_id, event, order_id, self.x, self.y,
        )

    def _sync_new_orders(self) -> None:
        """Acknowledge orders that were just appended to this rider.

        An order is considered newly assigned when it is still ``pending``
        or ``assigned`` (the rider's orders list is the source of truth for
        assignment, so the order status may not have been updated).
        """
        for order in self.orders:
            if order.status in (c.ORDER_PENDING, c.ORDER_ASSIGNED):
                if order.rider_id is None:
                    order.rider_id = self.rider_id
                order.status = c.ORDER_ACCEPTED
                self._record("accepted_order", order.id)

    def _next_pickup_order(self):
        """Pick the accepted order with the nearest restaurant.

        This is the multi-destination optimisation: among queued orders the
        rider always heads to the closest restaurant first.
        """
        candidates = [o for o in self.orders if o.status == c.ORDER_ACCEPTED]
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda o: (PathPlanner.manhattan(self.position, o.res_pos), o.id),
        )

    def _start_next_pickup(self) -> bool:
        """Start heading to the next restaurant. Returns False if none."""
        nxt = self._next_pickup_order()
        if nxt is None:
            return False
        self._begin_pickup(nxt)
        return True

    def _begin_pickup(self, order) -> None:
        """Transition to PICKING_UP for ``order``."""
        self.state = c.STATE_PICKING_UP
        self.current_order = order
        order.status = c.ORDER_PICKING_UP
        self._set_route(order.res_pos)

    def _other_positions(self) -> List[Point]:
        """Positions of all other riders (used for conflict avoidance)."""
        riders = globalvar.get_value("riders", []) or []
        return [r.position for r in riders if r is not self]

    def _set_route(self, target: Point) -> None:
        """Compute the path from the current position to ``target``.

        The planner handles off-street starts by stepping to the nearest
        street first.
        """
        self.path = PathPlanner.plan(self.position, target, self._other_positions())
        self.special_case = PathPlanner.is_special_case(self.position, target)

    def _travel(self, distance: int) -> None:
        """Account for ``distance`` units travelled."""
        self.total_distance += distance
        if self.current_order is not None:
            self.current_order.distance += distance

    def _advance(self) -> None:
        """Move up to ``speed`` units along the current path.

        Segments are axis-aligned, so movement is always straight along a
        street; right-angle turns occur between consecutive waypoints.
        """
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.path.pop(0)
                continue
            if dist <= budget:
                self.x, self.y = tx, ty
                self.path.pop(0)
                step = dist
            else:
                step = budget
                if dx != 0:
                    self.x += step if dx > 0 else -step
                else:
                    self.y += step if dy > 0 else -step
            budget -= step
            self._travel(step)

    def _handle_arrival(self) -> None:
        """React to having reached the end of the current path."""
        order = self.current_order
        if order is None:
            if self.state != c.STATE_IDLE:
                self._become_idle()
            return

        if self.state == c.STATE_PICKING_UP:
            if self.position != order.res_pos:
                self._set_route(order.res_pos)
                return
            self.state = c.STATE_DELIVERING
            order.status = c.ORDER_DELIVERING
            order.pickup_tick = self._now()
            self._record("arrived_at_merchant", order.id)
            self._set_route(order.cus_pos)

        elif self.state == c.STATE_DELIVERING:
            if self.position != order.cus_pos:
                self._set_route(order.cus_pos)
                return
            self._complete_order(order)

    def _complete_order(self, order) -> None:
        """Mark ``order`` delivered and move on to the next job, if any."""
        now = self._now()
        order.status = c.ORDER_COMPLETED
        order.complete_tick = now
        order.time_taken = now - order.start_tick
        self._record("delivered_to_customer", order.id)
        self.current_order = None
        nxt = self._next_pickup_order()
        if nxt is not None:
            self._begin_pickup(nxt)
        else:
            self._become_idle()

    def _become_idle(self) -> None:
        """Release the rider back into the idle pool."""
        self.state = c.STATE_IDLE
        self.current_order = None
        self.path = []
        self.special_case = False
