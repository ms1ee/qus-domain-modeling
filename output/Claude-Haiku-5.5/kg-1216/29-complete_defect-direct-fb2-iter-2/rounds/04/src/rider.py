"""Rider model: state machine, street-grid movement and event log."""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import PathPlanner, Point, grid_center

if TYPE_CHECKING:  # pragma: no cover
    from order_model import Order

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 10
# Riders spawn at the grid cell centre containing the map centre (400).
DEFAULT_X = grid_center(400)
DEFAULT_Y = grid_center(400)
MAX_WAIT_TICKS = 3


class _OrderList(list):
    """List of a rider's orders whose ``append`` triggers order assignment.

    Appending an order to ``rider.orders`` (directly or via ``accept_order``)
    assigns the order to the rider, starts pickup if the rider is idle and
    logs an ``accepted_order`` event.
    """

    def __init__(self, owner: "Rider") -> None:
        """Create an empty order list bound to ``owner``.

        Args:
            owner: Rider that owns this list.
        """
        super().__init__()
        self._owner = owner

    def append(self, order: "Order") -> None:  # type: ignore[override]
        """Append an order and notify the owning rider.

        Args:
            order: Order being assigned.
        """
        super().append(order)
        self._owner._on_order_added(order)


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (``position`` exposes them as a tuple).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while following a straight move or waiting for
            another rider (special-case handling flag).
        path: Remaining waypoints of the current route.
        log: Status-change records (dicts with keys ``event``, ``order_id``,
            ``time``, ``rider_id``, ``x``, ``y``, ``state``).
        distance_travelled: Total units moved so far.
    """

    def __init__(
        self,
        rider_id: int,
        speed: int = DEFAULT_SPEED,
        x: int = DEFAULT_X,
        y: int = DEFAULT_Y,
    ) -> None:
        """Create an idle rider at the given position.

        Args:
            rider_id: Unique rider identifier.
            speed: Movement speed in units per tick (positive).
            x: Initial x coordinate.
            y: Initial y coordinate.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id: int = int(rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List["Order"] = _OrderList(self)
        self.special_case: bool = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled: int = 0
        self.wait_ticks: int = 0
        self.planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position as a tuple."""
        return (self.x, self.y)

    @position.setter
    def position(self, value: Tuple[int, int]) -> None:
        """Set the current position from an ``(x, y)`` pair.

        Args:
            value: New ``(x, y)`` coordinates.
        """
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def pos(self) -> Point:
        """Current ``(x, y)`` position (alias of ``position``)."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": globalvar.get_value("tick", 0),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _reset_idle(self) -> None:
        """Return the rider to the idle state with no route."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    def _is_blocked(self, candidate: Point, occupied: Optional[Set[Point]]) -> bool:
        """Return True if the next position is held by another rider.

        Deadlock avoidance: after ``MAX_WAIT_TICKS`` consecutive waits the rider
        proceeds regardless, so two riders facing each other cannot block
        forever.

        Args:
            candidate: Position the rider would move to.
            occupied: Positions held by other riders.

        Returns:
            True if the rider must wait this tick.
        """
        if not occupied or candidate == self.pos:
            return False
        if self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        return candidate in occupied

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def _begin_pickup(self, order: "Order") -> None:
        """Switch an idle rider to picking up and plan the route to the restaurant.

        Args:
            order: The order to pick up.
        """
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self.path = self.planner.plan(self.pos, order.res_center)
        self.special_case = self.planner.is_straight(self.pos, order.res_center)

    def _on_order_added(self, order: "Order") -> None:
        """Handle an order appended to ``orders``.

        Args:
            order: The newly assigned order.
        """
        order.assign_to(self.rider_id)
        if self.state == STATE_IDLE:
            self._begin_pickup(order)
        self._record("accepted_order", order.id)
        logger.info("Rider %s accepted order %s", self.rider_id, order.id)

    def accept_order(self, order: "Order") -> None:
        """Assign an order to this rider by appending it to ``orders``.

        Args:
            order: The order to accept.
        """
        self.orders.append(order)

    def planned_route(self) -> List[Point]:
        """Return the full planned route covering all currently assigned orders.

        Returns:
            Waypoints from the current position through every pending stop.
        """
        stops: List[Point] = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == STATE_DELIVERING:
                stops.append(order.cus_center)
            else:
                stops.append(order.res_center)
                stops.append(order.cus_center)
        return self.planner.plan_route(self.pos, stops)

    def _arrive(self) -> None:
        """Handle arrival at the current destination and transition state."""
        order = self.orders[0]
        tick = globalvar.get_value("tick", 0)
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up(tick)
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
            self.path = self.planner.plan(self.pos, order.cus_center)
            self.special_case = self.planner.is_straight(self.pos, order.cus_center)
        elif self.state == STATE_DELIVERING:
            order.complete(tick)
            self.orders.pop(0)
            self._record("delivered_to_customer", order.id)
            history = globalvar.get_value("order_history")
            if history is not None:
                history.append(order)
            logger.info("Rider %s delivered order %s", self.rider_id, order.id)
            if self.orders:
                self._begin_pickup(self.orders[0])
            else:
                self._reset_idle()

    def _settle_arrivals(self) -> None:
        """Process arrivals while the rider has reached its current target."""
        guard = 0
        while (
            self.state != STATE_IDLE
            and self.orders
            and not self.path
            and guard < 10
        ):
            self._arrive()
            guard += 1

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self, occupied: Optional[Set[Point]] = None) -> None:
        """Advance the rider by one tick.

        Moves up to ``speed`` units along the street grid toward the next
        waypoint. Reaching the restaurant switches the rider to delivering;
        reaching the customer completes the order.

        Args:
            occupied: Positions currently held by other riders, used for
                conflict avoidance. Defaults to None (no conflicts).
        """
        if not self.orders:
            self._reset_idle()
            return
        if self.state == STATE_IDLE:
            self.orders[0].assign_to(self.rider_id)
            self._begin_pickup(self.orders[0])

        self._settle_arrivals()
        budget = self.speed
        while budget > 0 and self.path and self.state != STATE_IDLE:
            target = self.path[0]
            dx = target[0] - self.x
            dy = target[1] - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                sign = 1 if dx > 0 else -1
                candidate = (self.x + sign * step, self.y)
            else:
                step = min(budget, abs(dy))
                sign = 1 if dy > 0 else -1
                candidate = (self.x, self.y + sign * step)

            if self._is_blocked(candidate, occupied):
                self.wait_ticks += 1
                self.special_case = True
                break

            self.wait_ticks = 0
            self.distance_travelled += step
            self.x, self.y = candidate
            budget -= step
            if self.pos == target:
                self.path.pop(0)
                if not self.path:
                    self.special_case = False

        self._settle_arrivals()

    def recover(self) -> None:
        """Re-synchronise state and route after an unexpected error."""
        if not self.orders:
            self._reset_idle()
            return
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        order = self.orders[0]
        target = order.res_center if self.state == STATE_PICKING_UP else order.cus_center
        self.path = self.planner.plan(self.pos, target)
        self.wait_ticks = 0
        logger.warning("Rider %s recovered its route", self.rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the rider.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }
