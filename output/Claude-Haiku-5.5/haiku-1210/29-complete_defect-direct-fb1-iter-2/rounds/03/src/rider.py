"""Rider model: state machine, route-following movement and event log.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is accepted (queued order
    appended and the rider starts it).
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery to the customer, or
    PICKING_UP (1) again if further orders are queued.

Orders are served first-in first-out from ``rider.orders``.
"""

import logging
from typing import List, Optional

try:
    from . import globalvar
    from .order_model import ORDER_FEE  # noqa: F401 - fee documented here
    from .path_planner import PathPlanner, Point, manhattan
except ImportError:  # loaded as a top-level module
    import globalvar  # type: ignore
    from order_model import ORDER_FEE  # type: ignore  # noqa: F401
    from path_planner import PathPlanner, Point, manhattan  # type: ignore

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up",
               DELIVERING: "delivering"}
DEFAULT_SPEED = 50
DEPOT: Point = (400, 400)
MAX_STALL_TICKS = 3

logger = logging.getLogger(__name__)
_planner = PathPlanner()


def _current_tick() -> int:
    """Return the global simulated time (0 when unset)."""
    return globalvar.get_value("tick") or 0


def _add_funds(amount: int) -> None:
    """Credit an amount to the global system funds.

    Args:
        amount: Integer amount to add.
    """
    funds = globalvar.get_value("funds") or 0
    globalvar.set_value("funds", funds + amount)


class Rider:
    """A delivery rider that serves orders along street routes.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position in map units.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True when the target is directly above or below.
        path: Remaining waypoints of the current route.
        target: Current destination point, or None.
        log: Event dictionaries with keys event, order_id, tick, x, y, state.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create an idle rider at the depot.

        Args:
            rider_id: Unique identifier.
            speed: Movement speed in units per tick (must be positive).

        Raises:
            ValueError: If the speed is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = rider_id
        self.x, self.y = DEPOT
        self.speed = int(speed)
        self.state = IDLE
        self.orders: list = []
        self.special_case = False
        self.path: List[Point] = []
        self.target: Optional[Point] = None
        self.stall_ticks = 0
        self.log: List[dict] = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at %s", rider_id, DEPOT)

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return the human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance, movement along the route, arrival at the
        restaurant and delivery completion, logging each key event.
        """
        if not self.orders:
            if self.state != IDLE:
                self._become_idle()
            return
        order = self.orders[0]
        if self.state == IDLE:
            self._begin_pickup(order)
        self._advance()
        if self.path:
            return
        if self.state == PICKING_UP:
            self._arrive_at_merchant(order)
        elif self.state == DELIVERING:
            self._complete_delivery(order)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _begin_pickup(self, order) -> None:
        """Transition to PICKING_UP and route to the restaurant."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order) -> None:
        """Transition to DELIVERING and route to the customer."""
        self.state = DELIVERING
        order.status = "delivering"
        self._plan_to(order.cus_pos)
        self._record("arrived_at_merchant", order.id)

    def _complete_delivery(self, order) -> None:
        """Finish the active order, credit its fee and start the next one."""
        tick = _current_tick()
        fee = order.complete(tick)
        if order in self.orders:
            self.orders.remove(order)
        _add_funds(fee)
        self._record("delivered_to_customer", order.id)
        self._become_idle()
        if self.orders:
            self._begin_pickup(self.orders[0])

    def _become_idle(self) -> None:
        """Reset the rider to the idle state with no route."""
        self.state = IDLE
        self.path = []
        self.target = None
        self.special_case = False
        self.stall_ticks = 0

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _plan_to(self, target: Point) -> None:
        """Compute a route from the current position to ``target``.

        Args:
            target: Destination cell-center point.
        """
        self.target = target
        self.path = _planner.plan(self.position, target)
        self.special_case = self.x == target[0] and self.y != target[1]

    def _advance(self) -> None:
        """Move along the planned route using up to ``speed`` units.

        A waypoint occupied by a working rider that is stationary is avoided
        by waiting. After ``MAX_STALL_TICKS`` waiting ticks the rider
        proceeds anyway, which prevents deadlocks between riders.
        """
        budget = self.speed
        while budget > 0 and self.path:
            nxt = self.path[0]
            if self._blocked(nxt):
                self.stall_ticks += 1
                if self.stall_ticks <= MAX_STALL_TICKS:
                    return
                logger.warning("Rider #%d breaking deadlock at %s",
                               self.rider_id, nxt)
            self.stall_ticks = 0
            dist = manhattan(self.position, nxt)
            if dist <= budget:
                self.x, self.y = nxt
                self.path.pop(0)
                budget -= dist
            else:
                if nxt[0] != self.x:
                    self.x += budget if nxt[0] > self.x else -budget
                else:
                    self.y += budget if nxt[1] > self.y else -budget
                budget = 0

    def _blocked(self, point: Point) -> bool:
        """Return True if a stationary working rider occupies ``point``.

        Only riders that hold orders and have no remaining route count as
        obstacles. Idle riders parked at the depot never block traffic.

        Args:
            point: Waypoint about to be entered.
        """
        for other in globalvar.get_value("riders") or []:
            if other is self or not other.orders:
                continue
            if other.position == point and not other.path:
                return True
        return False

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.info("Rider #%d %s order=%s at (%d,%d)", self.rider_id,
                    event, order_id, self.x, self.y)
