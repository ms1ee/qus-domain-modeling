"""Rider model: state machine, route execution and movement.

A rider owns a list of assigned orders (``orders``) and a planned route
(``route``) of lane nodes with ``stops`` marking where pickups and deliveries
happen. Each call to :meth:`Rider.move` advances the rider by one tick,
moving at most ``speed`` map units along the planned route.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import config_value, get_value
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

SPAWN_X = 0
SPAWN_Y = 0
DEFAULT_SPEED = 10
BLOCK_WAIT_LIMIT = 2     # ticks blocked before the route is re-planned
FORCE_PASS_LIMIT = 6     # ticks blocked before the rider ignores the block
LOG_LIMIT = 2000         # maximum retained log entries per rider

_planner = PathPlanner()


class Position(tuple):
    """An ``(x, y)`` pair that also compares equal to two-element lists.

    Behaves exactly like a tuple for indexing, hashing and unpacking, but
    ``Position(0, 0) == [0, 0]`` is True, so callers can compare a rider's
    position with either a tuple or a list.
    """

    def __new__(cls, x: int, y: int) -> "Position":
        return tuple.__new__(cls, (x, y))

    @property
    def x(self) -> int:
        """The x coordinate."""
        return self[0]

    @property
    def y(self) -> int:
        """The y coordinate."""
        return self[1]

    def __eq__(self, other: object) -> bool:
        if isinstance(other, (list, tuple)):
            return len(other) == 2 and self[0] == other[0] and self[1] == other[1]
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__

    def __repr__(self) -> str:
        return f"Position({self[0]}, {self[1]})"


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current map coordinates (integers, 0-800).
        speed: Movement budget per tick in map units.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders currently assigned to this rider.
        special_case: True while the rider travels directly above/below or
            beside its current target.
        route: Remaining lane nodes to visit, in order.
        stops: Pending pickup/delivery stops, in order.
        log: Status change records (dicts with "event" and "order_id").
        distance_travelled: Total map units moved.
    """

    def __init__(self, rider_id: int, x: int = SPAWN_X, y: int = SPAWN_Y,
                 speed: Optional[int] = None) -> None:
        """Create a rider at the given position (default: map origin).

        Args:
            rider_id: Unique identifier of the rider.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement units per tick; defaults to the configured value.

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        if speed is None:
            speed = config_value("rider_speed", DEFAULT_SPEED)
        self.speed = int(speed)
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Tuple[int, int]] = []
        self.stops: List[Dict[str, Any]] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self.wait_ticks = 0
        self.planner = _planner
        self._scheduled = set()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def position(self) -> Position:
        """Current position as a ``Position`` (comparable to tuples and lists)."""
        return Position(self.x, self.y)

    @property
    def pos(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def location(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coords(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coordinates(self) -> Position:
        """Alias of :attr:`position`."""
        return self.position

    def get_position(self) -> Position:
        """Return the current position as a ``Position``."""
        return self.position

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def add_order(self, order: Any) -> None:
        """Assign ``order`` to this rider and plan its pickup and delivery.

        Args:
            order: An :class:`order_model.Order` instance.
        """
        if order in self.orders:
            return
        self.orders.append(order)
        self._schedule(order)

    def _schedule(self, order: Any) -> None:
        """Plan the route legs (pickup, then delivery) for ``order``.

        The new legs are appended after the rider's existing route so that
        multiple orders are served as one continuous path (multi-destination
        optimisation). A rider that is not on a lane node first snaps to the
        nearest node of its cell.
        """
        if order.id in self._scheduled or order.status == STATUS_COMPLETED:
            return
        self._scheduled.add(order.id)
        if not self.route and not self._at_node():
            snap = self.planner.to_point(*self.planner.to_index((self.x, self.y)))
            self.route.append(snap)
        anchor = self.route[-1] if self.route else (self.x, self.y)
        reserved = self._reserved_nodes()

        leg_pickup = self.planner.plan(anchor, order.res_pos, reserved)
        mid = leg_pickup[-1] if leg_pickup else anchor
        leg_deliver = self.planner.plan(mid, order.cus_pos, reserved)

        self.route.extend(leg_pickup)
        self.route.extend(leg_deliver)
        self.stops.append({"node": order.res_pos, "kind": "pickup", "order": order})
        self.stops.append({"node": order.cus_pos, "kind": "deliver", "order": order})

        order.assign_to(self.rider_id)
        order.distance += self.planner.path_length(anchor, leg_pickup + leg_deliver)
        order.route_nodes = [anchor] + leg_pickup + leg_deliver
        if self.planner.is_aligned(anchor, order.res_pos) or \
                self.planner.is_aligned(mid, order.cus_pos):
            self.special_case = True

        self._record("accepted_order", order.id)
        self._update_state()

    def _sync_orders(self) -> None:
        """Schedule any order in ``orders`` that has not been planned yet."""
        for order in list(self.orders):
            self._schedule(order)

    def _process_stops(self) -> None:
        """Handle pickups and deliveries whose node the rider has reached."""
        now = int(get_value("tick", 0))
        while self.stops and self.stops[0]["node"] == (self.x, self.y):
            stop = self.stops.pop(0)
            order = stop["order"]
            if stop["kind"] == "pickup":
                order.mark_picked_up(now)
                self._record("arrived_at_merchant", order.id)
            else:
                order.complete(now)
                self._record("delivered_to_customer", order.id)
                if order in self.orders:
                    self.orders.remove(order)
                self._scheduled.discard(order.id)
        self._update_state()

    def _update_state(self) -> None:
        """Derive the rider state from the next pending stop."""
        if not self.stops:
            new_state = IDLE
            self.special_case = False
        elif self.stops[0]["kind"] == "pickup":
            new_state = PICKING_UP
        else:
            new_state = DELIVERING
        self.state = new_state

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Each tick the rider may move up to ``speed`` map units along its
        route. It waits when the next node is occupied by another rider and
        re-plans or eventually passes through after a bounded wait, which
        prevents deadlocks.
        """
        self._sync_orders()
        self._process_stops()
        budget = self.speed
        while budget > 0 and self.route:
            target = self.route[0]
            if self._at_node() and self._is_blocked(target) \
                    and self.wait_ticks < FORCE_PASS_LIMIT:
                self.wait_ticks += 1
                if self.wait_ticks == BLOCK_WAIT_LIMIT:
                    self._replan()
                break
            self.wait_ticks = 0
            moved = self._step_towards(target, budget)
            budget -= moved
            self.distance_travelled += moved
            if moved == 0:
                break
            if (self.x, self.y) == target:
                self.route.pop(0)
                self._process_stops()
        self._update_state()

    def _step_towards(self, target: Tuple[int, int], step: int) -> int:
        """Move along the axis towards ``target`` by at most ``step`` units.

        Returns:
            The number of map units actually moved.
        """
        moved = 0
        dx = target[0] - self.x
        dy = target[1] - self.y
        if dx != 0:
            amount = min(step, abs(dx))
            self.x += amount if dx > 0 else -amount
            moved += amount
            step -= amount
        if dy != 0 and step > 0:
            amount = min(step, abs(dy))
            self.y += amount if dy > 0 else -amount
            moved += amount
        return moved

    def _at_node(self) -> bool:
        """Return True when the rider stands exactly on a lane node."""
        return (self.x - 50) % 100 == 0 and (self.y - 50) % 100 == 0

    def _is_blocked(self, target: Tuple[int, int]) -> bool:
        """Return True when another rider occupies or has claimed ``target``.

        Ties between riders claiming the same node are resolved by rider id,
        so the lower id proceeds first.
        """
        for other in get_value("riders") or []:
            if other is self:
                continue
            if (other.x, other.y) == target:
                return True
            if other.route and other.route[0] == target and \
                    other.rider_id < self.rider_id:
                return True
        return False

    def _reserved_nodes(self) -> List[Tuple[int, int]]:
        """Return the current positions of all other riders."""
        return [(r.x, r.y) for r in (get_value("riders") or []) if r is not self]

    def _replan(self) -> None:
        """Re-plan the route segment that leads to the next stop."""
        if not self.stops or not self.route:
            return
        target = self.stops[0]["node"]
        if target not in self.route:
            return
        idx = self.route.index(target)
        segment = self.planner.plan((self.x, self.y), target, self._reserved_nodes())
        if segment:
            self.route = segment + self.route[idx + 1:]
            logger.debug("Rider %d re-planned route to %s", self.rider_id, target)

    # ------------------------------------------------------------------
    # Maintenance and serialisation
    # ------------------------------------------------------------------
    def repair(self) -> None:
        """Remove completed orders and rebuild schedule state after errors."""
        for order in list(self.orders):
            if order.status == STATUS_COMPLETED:
                self.orders.remove(order)
        active_ids = {o.id for o in self.orders}
        self._scheduled = {oid for oid in self._scheduled if oid in active_ids}
        self.stops = [s for s in self.stops if s["order"].status != STATUS_COMPLETED]
        self._sync_orders()
        self._update_state()

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": int(get_value("tick", 0)),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "state_name": self.state_name,
        })
        if len(self.log) > LOG_LIMIT:
            del self.log[:len(self.log) - LOG_LIMIT]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name}, orders={[o.id for o in self.orders]})")
