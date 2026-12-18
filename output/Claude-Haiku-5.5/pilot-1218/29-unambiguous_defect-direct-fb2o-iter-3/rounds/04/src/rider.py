"""Rider model: state machine, street movement and order event log."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that travels along streets to pick up and deliver orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current map coordinates.
        speed: Movement speed in map units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders (``Order`` objects) not yet completed.
        special_case: True when the rider is mid-block or heading directly
            above/below its target.
        log: List of event dictionaries with keys ``event``, ``order_id``,
            ``tick``, ``x``, ``y`` and ``state``.
        route: Remaining waypoints for the current leg.
        current_order: Order currently being served, or None.
        completed_orders: Orders finished since the last ``pop_completed``.
    """

    def __init__(self, rider_id):
        """Create a rider placed on a road at its spawn point.

        Args:
            rider_id: Unique integer identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = self._spawn_point(self.rider_id)
        config = globalvar.get_value("config", {}) or {}
        self.speed = int(config.get("rider_speed", 10))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.route = []
        self.current_order = None
        self.completed_orders = []
        self._planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @staticmethod
    def _spawn_point(rider_id):
        """Return a road spawn point at a cell centre.

        Roads are the non-location points: a point is a restaurant/customer
        location only when both coordinates are integer hundreds. Riders
        spread over the 8x8 cell centres ``(grid_x // 100) * 100 + 50``.
        """
        index = (rider_id - 1) % 64
        cell_x = index % 8
        cell_y = (index // 8) % 8
        return (cell_x * 100 + 50, cell_y * 100 + 50)

    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
        idle -> picking up when an assigned order exists,
        picking up -> delivering on reaching the restaurant,
        delivering -> idle on reaching the customer.

        When the rider reaches a restaurant or customer, the transition and its
        log entry happen at that location and the rider stops for the rest of
        the tick.
        """
        if self.state == IDLE and not self._start_next_order():
            return
        budget = self.speed
        while self.state != IDLE:
            if not self.route:
                self._arrive()
                # Stop at the reached location; movement resumes next tick.
                break
            if budget <= 0:
                break
            budget = self._advance(budget)

    def pop_completed(self):
        """Return and clear the orders completed since the last call."""
        done = self.completed_orders
        self.completed_orders = []
        return done

    def recover(self):
        """Reset the rider to a consistent idle state after an error.

        Orders that were in progress are returned to the ``assigned`` status
        so they can be served again.
        """
        if self.current_order is not None and self.current_order.status != "completed":
            self.current_order.status = "assigned"
        self.state = IDLE
        self.route = []
        self.current_order = None
        self.special_case = False
        logger.warning("Rider %d recovered to idle state", self.rider_id)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def _start_next_order(self):
        """Begin the first pending order if any. Returns True when started.

        An order is pending when its status is ``created`` or ``assigned``;
        orders may be placed in ``rider.orders`` directly or via ``assign_to``.
        """
        for order in self.orders:
            if order.status in ("created", "assigned"):
                break
        else:
            return False
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self.current_order = order
        order.status = "picking_up"
        self.state = PICKING_UP
        self._plan_route(order.res_pos)
        self._record("accepted_order", order.id)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)
        return True

    def _plan_route(self, target):
        """Compute the route to ``target`` and update the special flag."""
        self.route = self._planner.plan((self.x, self.y), target)
        self.special_case = (not PathPlanner.is_lattice(self.x, self.y)) or self.x == target[0]

    def _advance(self, budget):
        """Move toward the next waypoint using at most ``budget`` units.

        Returns:
            The remaining movement budget for this tick.
        """
        target_x, target_y = self.route[0]
        dx = target_x - self.x
        dy = target_y - self.y
        distance = abs(dx) + abs(dy)
        if distance <= budget:
            self.x, self.y = target_x, target_y
            self.route.pop(0)
            return budget - distance
        # Partial move: segments are axis-aligned, so only one axis changes.
        if dx != 0:
            self.x += budget if dx > 0 else -budget
        else:
            self.y += budget if dy > 0 else -budget
        return 0

    def _arrive(self):
        """Handle reaching the end of the current leg."""
        order = self.current_order
        if order is None:
            self.state = IDLE
            self.route = []
            return
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            self._plan_route(order.cus_pos)
            logger.info("Rider %d picked up order %d", self.rider_id, order.id)
        elif self.state == DELIVERING:
            order.complete(_current_tick())
            if order in self.orders:
                self.orders.remove(order)
            self.completed_orders.append(order)
            self._record("delivered_to_customer", order.id)
            self.current_order = None
            self.route = []
            self.special_case = False
            self.state = IDLE
            logger.info("Rider %d delivered order %d", self.rider_id, order.id)

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={STATE_NAMES[self.state]}, orders={len(self.orders)})")
