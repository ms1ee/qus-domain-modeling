"""Rider model: state machine, movement along the grid, and event logging."""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from path_planner import PathPlanner, Point

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
HOME_POSITION: Point = (0, 0)
MAX_LOG_ENTRIES = 5000

_planner = PathPlanner()


class Position(tuple):
    """An immutable (x, y) pair that also compares equal to a list of the same values.

    This lets callers compare a rider position with either ``(x, y)`` or
    ``[x, y]``.
    """

    __slots__ = ()

    def __new__(cls, x: int, y: int) -> "Position":
        """Create a position from two coordinates.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The new Position.
        """
        return tuple.__new__(cls, (int(x), int(y)))

    def __eq__(self, other: object) -> bool:
        """Compare with a tuple or list of two coordinates.

        Args:
            other: Object to compare with.

        Returns:
            True when the coordinates match.
        """
        if isinstance(other, (tuple, list)):
            return len(other) == 2 and tuple(self) == (other[0], other[1])
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        """Negation of __eq__."""
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__


def _is_straight(start: Point, goal: Point) -> bool:
    """Return True when start and goal share an x or y coordinate.

    Args:
        start: Starting point.
        goal: Destination point.

    Returns:
        True for straight-line (special) movement.
    """
    return start != goal and (start[0] == goal[0] or start[1] == goal[1])


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Orders are assigned by appending them to ``orders``. The first order in
    the list is the active one. ``move()`` advances the rider by one tick.

    State transitions:
        idle (0) -> picking up (1): when an order is present and the rider
            starts moving toward the restaurant ("accepted_order").
        picking up (1) -> delivering (2): on reaching the restaurant
            ("arrived_at_merchant").
        delivering (2) -> idle (0) or picking up (1): on reaching the
            customer ("delivered_to_customer"); the rider goes idle if no
            orders remain, otherwise heads to the next restaurant.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders, active order first.
        special_case: True while moving straight to a target sharing a
            coordinate with the rider.
        route: Remaining waypoints for the current leg.
        log: Event dictionaries with keys event, order_id, tick, rider_id,
            x, y and state.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the home position in the idle state.

        Args:
            rider_id: Unique identifier.
            speed: Movement speed in units per tick (default 10).

        Raises:
            ValueError: If speed is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("Rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x, self.y = HOME_POSITION
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0.0
        self._record("spawn", None)

    @property
    def position(self) -> Position:
        """Current position as an (x, y) pair comparable with tuples and lists."""
        return Position(self.x, self.y)

    @position.setter
    def position(self, value: Sequence[int]) -> None:
        """Set the current position from an (x, y) pair.

        Args:
            value: New (x, y) coordinates.
        """
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def pos(self) -> Position:
        """Current position (alias of ``position``)."""
        return self.position

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Moves up to ``speed`` units along the current route, then processes
        any arrival (pickup or delivery) that has been reached.
        """
        tick = int(globalvar.get_value("current_tick", 0))
        if not self.orders:
            if self.state != STATE_IDLE:
                self._become_idle()
            return
        if self.state == STATE_IDLE:
            self._begin_pickup(tick)
        budget = self.speed
        while budget > 0 and self.route:
            target = self.route[0]
            budget = self._step_towards(target, budget)
            if (self.x, self.y) == tuple(target):
                self.route.pop(0)
        self._handle_arrivals(tick)

    def recover(self) -> None:
        """Rebuild the route after an unexpected error.

        The rider keeps its orders and state, and its route is re-planned to
        the current target. Riders with no orders become idle.
        """
        self.route = []
        if not self.orders:
            self._become_idle()
            return
        order = self.orders[0]
        target = order.customer_pos if self.state == STATE_DELIVERING else order.restaurant_pos
        self.route = _planner.plan((self.x, self.y), target)
        self.special_case = _is_straight((self.x, self.y), target)
        logger.warning("Rider #%d recovered route toward %s", self.rider_id, target)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider for persistence.

        Returns:
            Dictionary of rider attributes and active order ids.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
        }

    def _begin_pickup(self, tick: int) -> None:
        """Move from idle to picking up the active order.

        Args:
            tick: Current simulation tick.
        """
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id, tick)
        self.route = _planner.plan((self.x, self.y), order.restaurant_pos)
        self.special_case = _is_straight((self.x, self.y), order.restaurant_pos)

    def _become_idle(self) -> None:
        """Reset the rider to the idle state with no route."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def _step_towards(self, target: Point, budget: int) -> int:
        """Move toward a target along one axis.

        Args:
            target: Point to move toward.
            budget: Remaining movement units this tick.

        Returns:
            Units left unused in this tick.
        """
        dx = target[0] - self.x
        dy = target[1] - self.y
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        elif dy != 0:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
        else:
            return budget
        self._add_distance(step)
        return budget - step

    def _add_distance(self, step: int) -> None:
        """Accumulate travelled distance for the rider and its active order.

        Args:
            step: Distance moved in units.
        """
        self.distance_travelled += step
        if self.orders:
            self.orders[0].distance += step

    def _handle_arrivals(self, tick: int) -> None:
        """Process pickup and delivery arrivals once the route is exhausted.

        Args:
            tick: Current simulation tick.
        """
        while self.orders and not self.route:
            order = self.orders[0]
            here = (self.x, self.y)
            if self.state == STATE_PICKING_UP:
                if here != tuple(order.restaurant_pos):
                    self.route = _planner.plan(here, order.restaurant_pos)
                    break
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id, tick)
                self.route = _planner.plan(here, order.customer_pos)
                self.special_case = _is_straight(here, order.customer_pos)
            elif self.state == STATE_DELIVERING:
                if here != tuple(order.customer_pos):
                    self.route = _planner.plan(here, order.customer_pos)
                    break
                order.complete(tick)
                self._record("delivered_to_customer", order.id, tick)
                self.orders.pop(0)
                self._credit_delivery_fee()
                if self.orders:
                    self._begin_pickup(tick)
                else:
                    self._become_idle()
            else:
                break

    @staticmethod
    def _credit_delivery_fee() -> None:
        """Add the configured delivery fee to the system funds."""
        fee = int(globalvar.get_value("delivery_fee", 0))
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + fee)

    def _record(self, event: str, order_id: Optional[int], tick: Optional[int] = None) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order id, or None.
            tick: Tick of the event; defaults to the current tick.
        """
        if tick is None:
            tick = int(globalvar.get_value("current_tick", 0))
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("Rider #%d %s order=%s tick=%d", self.rider_id, event, order_id, tick)
