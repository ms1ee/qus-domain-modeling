"""Rider model: movement, state transitions, and delivery event logging.

Rider state machine:
    idle (0)        -> picking up (1)  when a new order is accepted
    picking up (1)  -> delivering (2)  on arrival at the restaurant
    delivering (2)  -> picking up (1)  when a delivery completes and other
                                        accepted orders remain
    delivering (2)  -> idle (0)        when no active orders remain
"""

import logging
from typing import Any, Dict, List, Optional, Set

import globalvar
from config import (
    MAX_WAIT_TICKS,
    RIDER_SPEED,
    RIDER_START_X,
    RIDER_START_Y,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_NAMES,
    STATE_PICKING_UP,
)
from order_model import (
    STATUS_ACCEPTED,
    STATUS_ASSIGNED,
    STATUS_CREATED,
    STATUS_PICKED_UP,
    Order,
)
from path_planner import PathPlanner, Point

logger = logging.getLogger("dispatch.rider")

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Coord(tuple):
    """An ``(x, y)`` coordinate that also compares equal to a list ``[x, y]``."""

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            other = tuple(other)
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier of the rider.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: Status enum (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (delivery history included).
        special_case: True while performing a straight-line special movement.
        log: Event entries, each a dict with keys ``"event"`` and ``"order_id"``.
        events: Detailed event history (tick, location, state) used for display.
        distance_travelled: Total map units travelled.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = RIDER_START_X,
        y: int = RIDER_START_Y,
        speed: int = RIDER_SPEED,
    ) -> None:
        """Create an idle rider at the given position (default 400, 400).

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.events: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._wait_ticks = 0
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Public query helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Coord:
        """Current ``(x, y)`` position."""
        return Coord((self.x, self.y))

    @property
    def location(self) -> Coord:
        """Alias of :attr:`position`."""
        return Coord((self.x, self.y))

    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been delivered."""
        return [order for order in self.orders if order.is_active()]

    def active_order_count(self) -> int:
        """Return the number of orders currently being handled."""
        return len(self.active_orders())

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return self.active_order_count() == 0

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Order of operations within a tick:
            1. Accept newly assigned orders (logs ``accepted_order``).
            2. Handle arrivals at the current location.
            3. Move toward the current target along the street grid.
            4. Handle arrivals at the new location and update the state.
        """
        self._accept_new_orders()
        self._handle_arrivals()
        target = self.current_target()
        if target is None:
            self.special_case = False
            self._wait_ticks = 0
            self._update_state()
            return

        new_x, new_y, special = self._planner.next_position(tuple(self.position), target, self.speed)
        if (new_x, new_y) != (self.x, self.y):
            if (new_x, new_y) in self._occupied_positions() and self._wait_ticks < MAX_WAIT_TICKS:
                # Conflict avoidance: yield to the other rider for a short time.
                self._wait_ticks += 1
                return
            self._wait_ticks = 0
            self.distance_travelled += abs(new_x - self.x) + abs(new_y - self.y)
            self.x, self.y = new_x, new_y
        self.special_case = special
        self._handle_arrivals()
        self._update_state()

    def current_target(self) -> Optional[Point]:
        """Return the next destination, or None if the rider has nothing to do.

        Delivery has priority over pickup. Among several destinations the
        nearest one (Manhattan distance) is chosen first.
        """
        picked = [order for order in self.orders if order.status == STATUS_PICKED_UP]
        if picked:
            return self._planner.nearest(tuple(self.position), [o.cus_pos for o in picked])
        accepted = [order for order in self.orders if order.status == STATUS_ACCEPTED]
        if accepted:
            return self._planner.nearest(tuple(self.position), [o.res_pos for o in accepted])
        return None

    def recover(self) -> None:
        """Restore a consistent internal state after an unexpected error."""
        self._wait_ticks = 0
        self.special_case = False
        self._update_state()
        logger.warning("Rider R%d recovered to a consistent state", self.rider_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _current_tick(self) -> int:
        """Return the current simulation tick from the global store."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event to ``log`` (spec format) and ``events`` (detailed)."""
        self.log.append({"event": event, "order_id": order_id})
        self.events.append(
            {
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "tick": self._current_tick(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.debug("R%d %s order=%s at (%d,%d)", self.rider_id, event, order_id, self.x, self.y)

    def _accept_new_orders(self) -> None:
        """Accept orders that were freshly appended to this rider's order list.

        Orders added directly to ``rider.orders`` may still carry the
        ``created`` status; they are bound to this rider and accepted here.
        """
        accepted_any = False
        for order in self.orders:
            if order.status in (STATUS_CREATED, STATUS_ASSIGNED):
                if order.status == STATUS_CREATED or order.rider_id != self.rider_id:
                    order.assign_to(self.rider_id)
                order.mark_accepted()
                self._record(EVENT_ACCEPTED, order.id)
                accepted_any = True
        if accepted_any:
            self._update_state()

    def _handle_arrivals(self) -> None:
        """Process pickups and deliveries that happen at the current position."""
        pos = (self.x, self.y)
        tick = self._current_tick()
        for order in self.orders:
            if order.status == STATUS_ACCEPTED and tuple(order.res_pos) == pos:
                order.mark_picked_up(tick)
                self._record(EVENT_ARRIVED_MERCHANT, order.id)
        for order in self.orders:
            if order.status == STATUS_PICKED_UP and tuple(order.cus_pos) == pos:
                order.complete(tick)
                self._record(EVENT_DELIVERED, order.id)

    def _update_state(self) -> None:
        """Derive the rider state from the statuses of its orders."""
        if any(o.status == STATUS_PICKED_UP for o in self.orders):
            new_state = STATE_DELIVERING
        elif any(o.status in (STATUS_CREATED, STATUS_ASSIGNED, STATUS_ACCEPTED) for o in self.orders):
            new_state = STATE_PICKING_UP
        else:
            new_state = STATE_IDLE
        if new_state != self.state:
            logger.debug("R%d state %s -> %s", self.rider_id, self.state, new_state)
        self.state = new_state

    def _occupied_positions(self) -> Set[Point]:
        """Return positions of other moving riders (used for conflict avoidance)."""
        occupied: Set[Point] = set()
        for other in globalvar.get_value("riders", []) or []:
            if other is self or other.rider_id == self.rider_id:
                continue
            if other.state != STATE_IDLE:
                occupied.add((other.x, other.y))
        return occupied

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "order_ids": [order.id for order in self.orders],
            "log": self.log,
            "events": self.events,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], orders_by_id: Dict[int, Order]) -> "Rider":
        """Restore a rider from :meth:`to_dict` output.

        Args:
            data: Serialised rider data.
            orders_by_id: Mapping of order identifiers to restored Order objects.
        """
        rider = cls(data["rider_id"], data["x"], data["y"], data.get("speed", RIDER_SPEED))
        rider.state = int(data.get("state", STATE_IDLE))
        rider.special_case = bool(data.get("special_case", False))
        rider.distance_travelled = int(data.get("distance_travelled", 0))
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", []) if i in orders_by_id]
        rider.log = list(data.get("log", []))
        rider.events = list(data.get("events", []))
        return rider
