"""Rider entity: state machine, street movement and event log."""

import logging

import config
import globalvar
from order import OrderManager
from order_model import STATUS_ASSIGNED, STATUS_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_STOP_MERCHANT = "merchant"
_STOP_CUSTOMER = "customer"


def _current_tick() -> int:
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current map coordinates (spawn at the configured origin).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders assigned to this rider (the first is active).
        special_case: True while moving straight up/down towards a
            target that is directly above or below the rider.
        log: List of event dicts with keys ``event``, ``order_id``,
            ``tick``, ``x``, ``y`` and ``state``.
        path: Current planned route as a list of node coordinates.
        path_index: Index in ``path`` of the next node to reach.
        stop_events: Maps path indices to "merchant"/"customer" events.
        blocked_ticks: Consecutive ticks spent waiting for a parked rider.
    """

    def __init__(self, rider_id: int, speed=None):
        """Create a rider at the spawn position and log the spawn event.

        Args:
            rider_id: Unique identifier (positive integer).
            speed: Optional speed override in units per tick.

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x = config.RIDER_SPAWN_X
        self.y = config.RIDER_SPAWN_Y
        self.speed = int(speed if speed is not None else config.DEFAULT_SPEED)
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self.path_index = 0
        self.stop_events = {}
        self.blocked_ticks = 0
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> tuple:
        """Current location as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def pos(self) -> tuple:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def location(self) -> tuple:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coordinates(self) -> tuple:
        """Alias of :attr:`position`."""
        return self.position

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id) -> None:
        """Append an event entry to the rider's log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s", self.rider_id, entry)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def _begin_order(self, order) -> None:
        """Accept an order: plan the route restaurant -> customer.

        Args:
            order: The order to start working on.
        """
        start = PathPlanner.snap_to_node(self.x, self.y)
        path, stops = PathPlanner.plan_route(
            start, [order.restaurant, order.customer]
        )
        self.path = path
        self.path_index = 0
        self.stop_events = {
            stops[0]: _STOP_MERCHANT,
            stops[1]: _STOP_CUSTOMER,
        }
        self.blocked_ticks = 0
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)

    def _arrive_at_node(self, index: int) -> None:
        """Handle reaching ``path[index]``; fire stop events if any.

        Args:
            index: Index in ``self.path`` that has just been reached.
        """
        event = self.stop_events.get(index)
        if event is None:
            return
        if not self.orders:
            logger.error("rider %s reached a stop with no order",
                         self.rider_id)
            return
        order = self.orders[0]
        if event == _STOP_MERCHANT:
            self.state = STATE_DELIVERING
            order.mark_picked_up(_current_tick())
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif event == _STOP_CUSTOMER:
            self._record(EVENT_DELIVERED, order.id)
            self.orders.pop(0)
            OrderManager.complete_delivery(order)
            self.path = []
            self.path_index = 0
            self.stop_events = {}
            if self.orders:
                self._begin_order(self.orders[0])
            else:
                self.state = STATE_IDLE
                self.special_case = False

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _at_node(self) -> bool:
        """Return True if the rider stands on a street intersection."""
        return PathPlanner.is_node(self.x, self.y)

    def _target_blocked(self, tx: int, ty: int) -> bool:
        """Return True if an idle rider is parked on the target node.

        Args:
            tx: Target x coordinate.
            ty: Target y coordinate.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if other.state == STATE_IDLE and other.x == tx and other.y == ty:
                return True
        return False

    def _step_towards(self, tx: int, ty: int, budget: int) -> int:
        """Move along the street towards an adjacent node.

        Args:
            tx: Target x coordinate.
            ty: Target y coordinate.
            budget: Remaining movement units this tick.

        Returns:
            Remaining movement units after this step.
        """
        dx = tx - self.x
        dy = ty - self.y
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
            self.special_case = False
        else:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
            self.special_case = True
        return budget - step

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle -> picking up when an order is assigned, the
        pickup and delivery arrivals, and the delivering -> idle
        transition after the last order is delivered.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                self.special_case = False
                return
            self._begin_order(self.orders[0])

        budget = self.speed
        while budget > 0 and self.path_index < len(self.path):
            tx, ty = self.path[self.path_index]
            if self.x == tx and self.y == ty:
                index = self.path_index
                self.path_index += 1
                self._arrive_at_node(index)
                continue
            if (self._at_node() and self._target_blocked(tx, ty)
                    and self.blocked_ticks < config.MAX_BLOCKED_TICKS):
                self.blocked_ticks += 1
                break
            self.blocked_ticks = 0
            budget = self._step_towards(tx, ty, budget)
