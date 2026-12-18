"""Rider model: state machine, movement along the grid and event log.

Rider state transitions::

    Idle (0) -> Picking Up (1)   when an order is assigned (accepted_order)
    Picking Up (1) -> Delivering (2)  on reaching the restaurant (arrived_at_merchant)
    Delivering (2) -> Idle (0)   on delivering the order (delivered_to_customer)

If further orders are queued, the rider returns to Picking Up for the next one.

Each rider keeps its own tick counter. It is seeded from the global simulation
clock when the rider is created and advanced by one on every call to
:meth:`Rider.move`, so the rider's log and delivery times are meaningful even
when the rider is driven directly (without the SystemManager clock).
"""

import logging

import globalvar
from config import (
    ORDER_DELIVERING,
    ORDER_PICKING_UP,
    RIDER_SPAWN_POS,
    RIDER_SPEED,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_NAMES,
    STATE_PICKING_UP,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def _global_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active one.
        special_case: True when the target is directly above/below the rider.
        path: Remaining waypoints for the current destination.
        distance_travelled: Total units moved.
        ticks: The rider's own clock (number of ticks it has been stepped).
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the spawn location.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = RIDER_SPAWN_POS
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.distance_travelled = 0
        self.ticks = _global_tick()
        self.log = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> tuple:
        """Current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, point) -> float:
        """Euclidean distance from the rider to ``point``."""
        return ((self.x - point[0]) ** 2 + (self.y - point[1]) ** 2) ** 0.5

    def current_target(self):
        """Return the destination for the rider's active order.

        Returns:
            tuple | None: Restaurant when picking up, customer when delivering,
            or None if the rider has no orders.
        """
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_DELIVERING:
            return order.cus_pos
        return order.res_pos

    def to_dict(self) -> dict:
        """Serialise the rider for persistence."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "ticks": self.ticks,
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: dict, orders_by_id: dict) -> "Rider":
        """Rebuild a rider from its persisted dictionary form.

        Args:
            data: Dictionary produced by :meth:`to_dict`.
            orders_by_id: Mapping of order id to restored Order objects.

        Returns:
            Rider: Restored rider.
        """
        rider = cls(int(data["rider_id"]))
        rider.x = int(data.get("x", RIDER_SPAWN_POS[0]))
        rider.y = int(data.get("y", RIDER_SPAWN_POS[1]))
        rider.speed = int(data.get("speed", RIDER_SPEED))
        rider.state = int(data.get("state", STATE_IDLE))
        rider.special_case = bool(data.get("special_case", False))
        rider.distance_travelled = int(data.get("distance_travelled", 0))
        rider.ticks = int(data.get("ticks", 0))
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", [])
                        if i in orders_by_id]
        rider.log = list(data.get("log", []))
        rider.path = []
        return rider

    # ------------------------------------------------------------------
    # Event logging
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id) -> None:
        """Append an event to the rider log.

        Args:
            event: One of spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer.
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self.ticks,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s order=%s at (%d, %d)",
                     self.rider_id, event, order_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self) -> None:
        """Move along the planned waypoints using at most ``speed`` units."""
        budget = self.speed
        while budget > 0 and self.path:
            wx, wy = self.path[0]
            dx = wx - self.x
            dy = wy - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step

    def _on_arrival(self) -> None:
        """Handle state transitions once the rider reaches the current target."""
        order = self.orders[0]
        self.path = []
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.set_status(ORDER_DELIVERING)
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            self.orders.pop(0)
            order.complete(self.ticks)
            self._record("delivered_to_customer", order.id)
            logger.info("Order #%d completed by rider #%d", order.id, self.rider_id)
            if self.orders:
                self.state = STATE_PICKING_UP
                next_order = self.orders[0]
                next_order.set_status(ORDER_PICKING_UP)
                self._record("accepted_order", next_order.id)
            else:
                self.state = STATE_IDLE
                self.special_case = False

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the Idle -> Picking Up transition when an order is present,
        moves along the grid, and processes arrival at restaurant or customer.
        """
        self.ticks += 1

        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider #%d had state %d without orders; resetting",
                               self.rider_id, self.state)
                self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self.path = []
            self.orders[0].set_status(ORDER_PICKING_UP)
            self._record("accepted_order", self.orders[0].id)

        target = self.current_target()
        if not self.path and self.position != target:
            self.path = PathPlanner.plan(self.position, target)
            self.special_case = PathPlanner.is_special_case(self.position, target)

        self._advance()

        if self.position == target:
            self._on_arrival()
