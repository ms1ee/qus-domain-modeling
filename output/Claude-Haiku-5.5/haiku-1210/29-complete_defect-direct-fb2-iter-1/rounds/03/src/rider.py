"""Rider model: state machine, street movement and event logging."""

import logging
from typing import Any, Dict, List

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
DEFAULT_SPEED = 10
START_POSITION = (100, 100)


def _current_tick() -> int:
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Orders are assigned by appending them to ``rider.orders``. The rider's
    state machine is advanced by ``move()``, which is called once per tick:

        IDLE -> PICKING_UP   when an order is present ("accepted_order")
        PICKING_UP -> DELIVERING on reaching the restaurant ("arrived_at_merchant")
        DELIVERING -> IDLE   on reaching the customer ("delivered_to_customer")

    Attributes:
        rider_id: Unique identifier.
        x: Current horizontal coordinate (0-800).
        y: Current vertical coordinate (0-800).
        speed: Movement in map units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while approaching a target in a straight line
            (directly above, below or beside it).
        path: Remaining waypoints for the current leg.
        log: Chronological list of status-change entries.
        distance_travelled: Total units moved so far.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position with the default speed.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x, self.y = START_POSITION
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[tuple] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self.log_event("spawn", None)

    @property
    def position(self) -> tuple:
        """Return the current position as ``(x, y)``."""
        return self.x, self.y

    def log_event(self, event: str, order_id: Any) -> Dict[str, Any]:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer, recovered).
            order_id: Related order id, or None.

        Returns:
            The created log entry.
        """
        entry = {
            "time": _current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %s event=%s order=%s", self.rider_id, event, order_id)
        return entry

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions, movement along the planned route and the
        arrival events at the restaurant and at the customer.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._begin_pickup()
        if self.path:
            self._advance()
        if self.path:
            return
        if self.state == PICKING_UP:
            self._arrive_at_merchant()
        elif self.state == DELIVERING:
            self._deliver()

    def _plan_to(self, target: tuple) -> None:
        """Compute the street route to ``target`` and update the special-case flag.

        The route first steps along streets to the centre of the rider's
        current cell (if the rider is not already there), then follows the
        grid route to the target cell centre.

        Args:
            target: Destination cell centre ``(x, y)``.
        """
        cell_cx, cell_cy = PathPlanner.cell_center(
            PathPlanner.to_cell(self.x, self.y)
        )
        lead: List[tuple] = []
        if self.x != cell_cx:
            lead.append((cell_cx, self.y))
        if self.y != cell_cy:
            lead.append((cell_cx, cell_cy))
        grid_route = PathPlanner.plan_route((cell_cx, cell_cy), target)
        self.path = lead + grid_route
        self.special_case = (
            self.position != tuple(target)
            and (self.x == target[0] or self.y == target[1])
        )

    def _advance(self) -> None:
        """Move along the current route using up to ``speed`` units.

        Movement is axis-aligned along streets. Waypoints reached within the
        tick are removed from the path.
        """
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            elif dy != 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            else:
                self.path.pop(0)
                continue
            budget -= step
            self.distance_travelled += step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)

    def _begin_pickup(self) -> None:
        """Start the pickup leg for the first queued order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.restaurant)
        self.log_event("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Handle arrival at the restaurant and start the delivery leg."""
        order = self.orders[0]
        order.mark_picked_up(_current_tick())
        self.state = DELIVERING
        order.status = "delivering"
        self._plan_to(order.customer)
        self.log_event("arrived_at_merchant", order.id)

    def _deliver(self) -> None:
        """Handle delivery completion and continue with queued orders."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        if self.orders:
            self._begin_pickup()
        else:
            self.state = IDLE
            self.special_case = False
            self.path = []
        self.log_event("delivered_to_customer", order.id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider.

        Returns:
            Dictionary describing the rider and its queued order ids.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
