"""Rider model: state machine, grid movement and event logging."""

import logging

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

DEFAULT_SPEED = 50
MAX_WAIT_TICKS = 2

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Distance units travelled per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Orders currently assigned (FIFO order).
        completed_orders (list[Order]): Orders delivered by this rider.
        special_case (bool): True when the rider is aligned with its target
            on the same street line (directly above, below, left or right).
        log (list[dict]): Status-change records with keys ``event``,
            ``order_id``, ``time``, ``rider_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED, position=None, planner=None):
        """Create a rider placed on a road.

        Args:
            rider_id: Unique identifier.
            speed: Units moved per tick.
            position: Optional starting ``(x, y)`` on a road. Defaults to a
                spawn point derived from the rider ID.
            planner: Optional ``PathPlanner`` instance.
        """
        self.rider_id = int(rider_id)
        self.planner = planner or PathPlanner()
        if position is None:
            position = self.planner.default_spawn(self.rider_id - 1)
        self.x = int(position[0])
        self.y = int(position[1])
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.completed_orders = []
        self.special_case = False
        self.log = []
        self._waypoints = []
        self._seen_order_ids = set()
        self._wait_ticks = 0
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> tuple:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def is_idle(self) -> bool:
        """True when the rider is idle and has no assigned orders."""
        return self.state == IDLE and not self.orders

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(get_value("simulated_time", 0) or 0)

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _set_state(self, new_state: int) -> None:
        """Change the state, logging the transition at debug level."""
        if new_state != self.state:
            logger.debug("Rider %s state %s -> %s", self.rider_id, self.state, new_state)
            self.state = new_state

    def _sync_orders(self) -> None:
        """Log an ``accepted_order`` entry for every newly assigned order."""
        for order in self.orders:
            if order.id not in self._seen_order_ids:
                self._seen_order_ids.add(order.id)
                self._record(EVENT_ACCEPTED, order.id)

    def sync_state(self) -> bool:
        """Repair an inconsistent state (for example, idle with orders pending).

        Returns:
            True if a correction was applied.
        """
        if not self.orders and (self.state != IDLE or self._waypoints):
            self.state = IDLE
            self._waypoints = []
            return True
        return False

    def _target(self) -> tuple:
        """Return the current destination: restaurant while picking up, else customer."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _point_after(self, wx: int, wy: int, step: int) -> tuple:
        """Return the position reached after moving ``step`` units toward a waypoint.

        Movement first consumes the horizontal distance, then the vertical one.
        """
        dx = wx - self.x
        dy = wy - self.y
        mx = min(step, abs(dx))
        x = self.x + (mx if dx >= 0 else -mx)
        rem = step - mx
        my = min(rem, abs(dy))
        y = self.y + (my if dy >= 0 else -my)
        return x, y

    def _is_blocked(self, nx: int, ny: int) -> bool:
        """Check whether another active rider with a lower ID occupies the next point.

        Only active riders (with orders) block movement. A rider yields for at
        most ``MAX_WAIT_TICKS`` consecutive ticks, after which it proceeds, so
        no rider can be stalled indefinitely.
        """
        if self._wait_ticks >= MAX_WAIT_TICKS:
            return False
        riders = get_value("riders") or []
        for other in riders:
            if other is self:
                continue
            if other.rider_id < self.rider_id and other.orders and other.position == (nx, ny):
                return True
        return False

    def _on_arrival(self) -> None:
        """Handle reaching the current destination and advance the state machine."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self._set_state(DELIVERING)
            self._waypoints = []
            order.mark_picked_up()
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        else:
            self._set_state(DELIVERING)
            order.complete(self._now())
            self.orders.pop(0)
            self._seen_order_ids.discard(order.id)
            self.completed_orders.append(order)
            self._waypoints = []
            self._record(EVENT_DELIVERED, order.id)
            self._set_state(PICKING_UP if self.orders else IDLE)
            if self.orders:
                self.orders[0].mark_picking_up()
        logger.info("Rider %s event at order %s", self.rider_id, order.id)

    def _update_special_case(self) -> None:
        """Set ``special_case`` when the rider is aligned with its target."""
        self.special_case = False
        if self.orders:
            tx, ty = self._target()
            if (tx, ty) != (self.x, self.y) and (tx == self.x or ty == self.y):
                self.special_case = True

    def move(self) -> None:
        """Advance the rider by one tick.

        The rider spends up to ``speed`` distance units along the street
        network toward its current target. Arrivals at the restaurant and at
        the customer trigger state transitions and log entries immediately.
        """
        self._sync_orders()
        if not self.orders:
            self._set_state(IDLE)
            self._waypoints = []
            self.special_case = False
            self._wait_ticks = 0
            return
        if self.state == IDLE:
            self._set_state(PICKING_UP)
            self._waypoints = []
            self.orders[0].mark_picking_up()

        budget = self.speed
        moved = False
        blocked = False
        while True:
            if not self._waypoints:
                target = self._target()
                if self.position == target:
                    self._on_arrival()
                    if not self.orders:
                        break
                    continue
                self._waypoints = self.planner.plan(self.position, target)
                if not self._waypoints:
                    break
            if self._waypoints[0] == self.position:
                self._waypoints.pop(0)
                continue
            if budget <= 0:
                break
            wx, wy = self._waypoints[0]
            step = min(budget, abs(wx - self.x) + abs(wy - self.y))
            nx, ny = self._point_after(wx, wy, step)
            if self._is_blocked(nx, ny):
                blocked = True
                break
            self.x, self.y = nx, ny
            budget -= step
            moved = True
        if blocked and not moved:
            self._wait_ticks += 1
        else:
            self._wait_ticks = 0
        self._update_special_case()

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state}, orders={[o.id for o in self.orders]})")
