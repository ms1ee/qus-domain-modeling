"""Rider model: state machine, movement along streets and event logging.

State machine:
    IDLE (0)        --order assigned-->      PICKING_UP (1)
    PICKING_UP (1)  --reached restaurant-->  DELIVERING (2)
    DELIVERING (2)  --delivered customer-->  IDLE (0)  (or PICKING_UP if more orders)

Every transition and key moment appends an entry to ``Rider.log``.
"""

import logging

from config import CELL_SIZE, DELIVERY_FEE, MAP_SIZE, RIDER_SPEEDS, WAIT_LIMIT
from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Riders are spawned on the bottom edge (y = 0), which is a street.
SPAWN_POINTS = tuple((x, 0) for x in range(0, MAP_SIZE + 1, CELL_SIZE))


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates on the 800x800 map.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: List of assigned orders; the first element is served first.
        special_case: True while the rider is yielding or in a special state.
        log: List of event dictionaries with keys ``event`` and ``order_id``.
        route: Planned waypoint list from the current position to the target.
        wait_ticks: Consecutive ticks spent yielding to another rider.
    """

    def __init__(self, rider_id):
        """Create a rider on a street with a speed and idle status.

        Args:
            rider_id: Positive integer identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        index = (self.rider_id - 1) % len(SPAWN_POINTS)
        self.x, self.y = SPAWN_POINTS[index]
        self.speed = RIDER_SPEEDS[(self.rider_id - 1) % len(RIDER_SPEEDS)]
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.route = []
        self.wait_ticks = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def _now(self):
        """Return the current simulated tick."""
        return get_value("time", 0)

    def _record(self, event, order_id):
        """Append a log entry describing a key moment."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": self._now(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.debug("rider %d %s order=%s", self.rider_id, event, order_id)

    def reset_to_idle(self):
        """Release the rider: state becomes idle and the route is cleared."""
        self.state = STATE_IDLE
        self.route = []
        self.wait_ticks = 0
        self.special_case = False

    def _find_blocker(self, proposed):
        """Return another rider occupying ``proposed``, or None."""
        if proposed == self.position():
            return None
        for other in get_value("riders", []) or []:
            if other is not self and other.position() == proposed:
                return other
        return None

    # ------------------------------------------------------------------
    # Tick behaviour
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick and process state transitions."""
        if self.state == STATE_IDLE:
            if self.orders:
                self._accept_order()
            return

        if not self.orders:
            self.reset_to_idle()
            return

        order = self.orders[0]
        goal = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if self.position() == goal:
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(order)
            else:
                self._deliver(order)
            return
        self._travel(goal)

    def _accept_order(self):
        """Transition IDLE -> PICKING_UP for the first assigned order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        self.route = []
        self.wait_ticks = 0
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Transition PICKING_UP -> DELIVERING when the restaurant is reached."""
        self.state = STATE_DELIVERING
        self.route = []
        self.wait_ticks = 0
        order.mark_picked_up(self._now())
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order):
        """Complete the order at the customer and release the rider."""
        order.complete(self._now())
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        system = get_value("system")
        if system is not None:
            system.funds += DELIVERY_FEE
        self._record("delivered_to_customer", order.id)
        self.reset_to_idle()
        if self.orders:
            self._accept_order()

    def _travel(self, goal):
        """Move one tick toward ``goal`` along the planned street route."""
        pos = self.position()
        if (
            not self.route
            or self.route[0] != pos
            or self.route[-1] != goal
        ):
            self.route = PathPlanner.plan(pos, goal)

        new_pos, remaining = PathPlanner.advance(self.route, self.speed)
        blocker = self._find_blocker(new_pos)
        if blocker is not None and self.wait_ticks < WAIT_LIMIT:
            # Yield to avoid a path conflict; wait this tick.
            self.wait_ticks += 1
            self.special_case = True
            logger.debug(
                "rider %d yields to rider %d", self.rider_id, blocker.rider_id
            )
            return
        if blocker is not None:
            logger.info(
                "rider %d forces passage after %d waits (deadlock avoidance)",
                self.rider_id,
                self.wait_ticks,
            )

        self.wait_ticks = 0
        self.special_case = False
        self.x, self.y = new_pos
        self.route = remaining

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
