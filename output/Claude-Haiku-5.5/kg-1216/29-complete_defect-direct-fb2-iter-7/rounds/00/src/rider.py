"""Rider entity: state machine, grid movement and status-change logging."""

import logging
from typing import Any, Dict, List, Tuple

import globalvar
from config import CONFIG
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves along the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier issued by the system.
        x, y: Current integer coordinates (0-800).
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up (to restaurant),
            2 = delivering (to customer).
        orders: Assigned orders; the first element is the active order.
        special_case: True while following a straight (aligned) route.
        path: Remaining node centers of the current route.
        log: Chronological status-change entries (dicts with "event" and
            "order_id" keys, plus time and location).
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the configured spawn position.

        Args:
            rider_id: Unique identifier for the rider.
        """
        spawn_x, spawn_y = CONFIG["spawn_position"]
        self.rider_id = int(rider_id)
        self.x = int(spawn_x)
        self.y = int(spawn_y)
        self.speed = int(CONFIG["default_rider_speed"])
        self.state = self.IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return self.STATE_NAMES.get(self.state, "unknown")

    def current_node(self) -> Point:
        """Return the grid cell center nearest to the rider's position."""
        return PathPlanner.to_grid_center(self.x, self.y)

    @staticmethod
    def _current_tick() -> int:
        """Return the global simulated time."""
        return int(globalvar.get_value("tick") or 0)

    def _record(self, event: str, order_id: Any, tick: Any = None) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._current_tick() if tick is None else tick,
            "rider_id": self.rider_id,
            "state": self.state,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug(
            "rider %d event=%s order=%s tick=%s",
            self.rider_id,
            event,
            order_id,
            entry["time"],
        )

    def _set_route(self, goal: Point) -> None:
        """Plan a street route from the current position to ``goal``.

        Sets ``special_case`` when the rider is directly above/below or beside
        the goal, i.e. the route is a single straight street segment.
        """
        self.path = PathPlanner.plan(self.position, goal)
        start_node = self.current_node()
        goal_node = PathPlanner.to_grid_center(*goal)
        self.special_case = start_node[0] == goal_node[0] or start_node[1] == goal_node[1]

    def _drop_reached(self) -> None:
        """Remove leading path nodes that the rider already occupies."""
        while self.path and self.position == self.path[0]:
            self.path.pop(0)

    def _is_blocked(self) -> bool:
        """Return True if an idle rider occupies the next node on the route."""
        if not self.path:
            return False
        next_node = self.path[0]
        for other in globalvar.get_value("riders") or []:
            if other is self:
                continue
            if other.state == self.IDLE and other.position == next_node:
                return True
        return False

    def _advance(self) -> bool:
        """Move up to ``speed`` units along the route.

        Movement is axis-aligned: the rider first closes the gap on the x axis
        toward the next node, then on the y axis.

        Returns:
            True if the whole route has been completed, else False.
        """
        remaining = self.speed
        while True:
            self._drop_reached()
            if not self.path:
                return True
            if remaining <= 0:
                return False
            target_x, target_y = self.path[0]
            if self.x != target_x:
                step = min(remaining, abs(target_x - self.x))
                self.x += step if target_x > self.x else -step
            else:
                step = min(remaining, abs(target_y - self.y))
                self.y += step if target_y > self.y else -step
            remaining -= step

    def _credit_delivery_fee(self) -> None:
        """Add the delivery fee to the system funds."""
        funds = int(globalvar.get_value("funds") or 0)
        globalvar.set_value("funds", funds + int(CONFIG["delivery_fee"]))

    def _on_arrival(self, tick: int) -> None:
        """Handle reaching the end of the current route.

        Pickup arrival switches to DELIVERING and plans the route to the
        customer. Delivery arrival completes the order and returns to IDLE.
        """
        order = self.orders[0]
        if self.state == self.PICKING_UP:
            self.state = self.DELIVERING
            order.status = order.DELIVERING
            self._record("arrived_at_merchant", order.id, tick)
            self._set_route(order.cus_node)
        elif self.state == self.DELIVERING:
            self.orders.pop(0)
            order.complete(tick)
            self.state = self.IDLE
            self.path = []
            self.special_case = False
            self._record("delivered_to_customer", order.id, tick)
            self._credit_delivery_fee()
            logger.info("Order %d delivered by rider %d", order.id, self.rider_id)

    def move(self) -> None:
        """Advance the rider by one simulation tick.

        State transitions:
            IDLE -> PICKING_UP when an order is assigned (logs
            "accepted_order"), PICKING_UP -> DELIVERING on reaching the
            restaurant (logs "arrived_at_merchant"), DELIVERING -> IDLE on
            reaching the customer (logs "delivered_to_customer").

        Conflict avoidance: if the next node is occupied by an idle rider the
        rider yields for up to ``max_wait_ticks`` ticks, then passes through.
        """
        tick = self._current_tick()
        if self.state == self.IDLE:
            if not self.orders:
                return
            order = self.orders[0]
            self.state = self.PICKING_UP
            order.status = order.PICKING_UP
            self._set_route(order.res_node)
            self._record("accepted_order", order.id, tick)

        if not self.orders:
            self.recover()
            return

        if self._is_blocked() and self.wait_ticks < int(CONFIG["max_wait_ticks"]):
            self.wait_ticks += 1
            return
        self.wait_ticks = 0

        if self._advance():
            self._on_arrival(tick)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error."""
        logger.warning("Recovering rider %d", self.rider_id)
        self.path = []
        self.wait_ticks = 0
        if not self.orders:
            self.state = self.IDLE
            self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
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
