"""Rider model: state machine, grid movement and event logging."""

import logging

import globalvar
from path_planner import PathPlanner, manhattan

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
DEFAULT_SPEED = 10
DEFAULT_X = 100  # street intersection near the map origin
DEFAULT_Y = 100


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of value."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider moving on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (starts at the street intersection (100, 100)).
        speed: Movement speed in units per tick (default 10).
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; orders[0] is the active order.
        special_case: True while following a straight-line (special) route.
        log: List of dicts with keys "event" and "order_id".
        status_records: Detailed snapshots with tick, location and state.
        route: Remaining waypoints of the active leg sequence.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED):
        """Create a rider at the intersection (100, 100) in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system manager.
            speed: Movement speed in units per tick (must be positive).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = DEFAULT_X
        self.y = DEFAULT_Y
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.status_records = []
        self.route = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ---------------------------------------------------------- position access
    @property
    def position(self) -> tuple:
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @position.setter
    def position(self, value: tuple) -> None:
        """Set the current position from an (x, y) pair."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def location(self) -> tuple:
        """Alias of position: current (x, y) as a tuple."""
        return self.position

    @location.setter
    def location(self, value: tuple) -> None:
        self.position = value

    # ------------------------------------------------------------------ helpers
    def _record(self, event: str, order_id) -> None:
        """Append an event to the log and a detailed status record."""
        self.log.append({"event": event, "order_id": order_id})
        self.status_records.append(
            {
                "tick": globalvar.get_value("current_tick", 0),
                "rider_id": self.rider_id,
                "event": event,
                "state": self.state,
                "x": self.x,
                "y": self.y,
                "order_id": order_id,
            }
        )
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)

    def _plan(self, target: tuple) -> None:
        """Plan a route from the current position to target."""
        route = self._planner.plan((self.x, self.y), target)
        self.route = list(route.waypoints)
        self.special_case = route.straight

    def _advance(self) -> float:
        """Move up to `speed` units along the planned route.

        Returns:
            The distance actually travelled this tick.
        """
        remaining = self.speed
        moved = 0
        while remaining > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = manhattan((self.x, self.y), (tx, ty))
            if dist <= remaining:
                self.x, self.y = tx, ty
                remaining -= dist
                moved += dist
                self.route.pop(0)
            else:
                if dx != 0:
                    self.x += _sign(dx) * remaining
                else:
                    self.y += _sign(dy) * remaining
                moved += remaining
                remaining = 0
        return moved

    # --------------------------------------------------------------- public API
    def is_available(self) -> bool:
        """Return True if the rider is idle and has no queued orders."""
        return self.state == IDLE and not self.orders

    def move(self):
        """Advance the rider by one tick and process state transitions.

        Transitions:
            idle -> picking up   when an order is queued (logs accepted_order)
            picking up -> delivering when the restaurant is reached
                                   (logs arrived_at_merchant)
            delivering -> idle   when the customer is reached
                                   (logs delivered_to_customer)

        Returns:
            The Order completed during this tick, or None.
        """
        tick = globalvar.get_value("current_tick", 0)
        if self.state == IDLE:
            if not self.orders:
                return None
            order = self.orders[0]
            self.state = PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)
            self._plan(order.restaurant_pos)

        if not self.orders:
            return None
        order = self.orders[0]

        moved = self._advance()
        order.distance += moved

        if self.state == PICKING_UP and not self.route:
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.status = "delivering"
            self._plan(order.customer_pos)

        if self.state == DELIVERING and not self.route:
            self._record("delivered_to_customer", order.id)
            order.complete(tick)
            self.orders.pop(0)
            self.state = IDLE
            self.special_case = False
            self.route = []
            return order
        return None

    def to_dict(self) -> dict:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
