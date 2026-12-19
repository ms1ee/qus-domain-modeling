"""Rider model: state machine, movement and order handling.

Rider states:
    0 (IDLE)        available for new orders
    1 (PICKING_UP)  travelling to the restaurant
    2 (DELIVERING)  travelling to the customer
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "Idle", PICKING_UP: "Picking Up", DELIVERING: "Delivering"}

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the current simulation tick from the global table."""
    return int(globalvar.get_value("tick") or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    An order is assigned to a rider by appending it to ``orders``; the rider
    registers newly appended orders automatically on its next move.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement budget in units per tick.
        state: One of IDLE, PICKING_UP, DELIVERING.
        orders: Assigned orders; index 0 is the active order.
        special_case: True when approaching directly above/below a target or
            when waiting for a congested node.
        route: Remaining road nodes to visit (excluding the current node).
        wait_ticks: Consecutive ticks spent waiting for a blocked node.
        completed_orders: Number of orders delivered by this rider.
        log: Status-change records with keys event, order_id, time, x, y, state.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a street point.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self._planner = PathPlanner()
        self.x, self.y = self._planner.spawn_point(self.rider_id)
        self.speed = config.RIDER_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.wait_ticks = 0
        self.completed_orders = 0
        self.log: List[Dict[str, Any]] = []
        self._registered: Set[int] = set()
        self._current_target: Optional[Point] = None
        self.log_event("spawn", None)

    # ------------------------------------------------------------------ helpers
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "Unknown")

    def log_event(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: One of spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer.
            order_id: Related order identifier, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if event == "accepted_order" and order_id is not None:
            self._registered.add(order_id)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def register_new_orders(self) -> None:
        """Assign and log acceptance of orders appended directly to ``orders``."""
        for order in self.orders:
            if order.id not in self._registered:
                order.assign_to(self.rider_id)
                self.log_event("accepted_order", order.id)

    def location_for(self, order: Any) -> Point:
        """Return the cell-centre location of the current leg's destination.

        Raw order positions are normalised to grid cell centres so that any
        coordinate maps to a valid street access point.
        """
        raw = order.restaurant_pos if self.state == PICKING_UP else order.customer_pos
        return self._planner.map.cell_center(int(raw[0]), int(raw[1]))

    def target_for(self, order: Any) -> Point:
        """Return the road node the rider must reach for the current leg."""
        return self._planner.map.road_access(self.location_for(order))

    def is_near_location(self, order: Any) -> bool:
        """Return True when the rider is near the current leg's location."""
        loc = self.location_for(order)
        distance = abs(self.x - loc[0]) + abs(self.y - loc[1])
        return distance <= config.ARRIVAL_RADIUS

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "completed_orders": self.completed_orders,
        }

    def _occupied_by_others(self) -> Set[Point]:
        """Return the positions of all other riders."""
        riders = globalvar.get_value("riders") or []
        return {rider.position for rider in riders if rider is not self}

    def _at_node(self) -> bool:
        """Return True when the rider stands exactly on a road-network node."""
        step = config.ROAD_STEP
        return self.x % step == 0 and self.y % step == 0

    def _reset_to_idle(self) -> None:
        """Clear route and flags and set the rider to idle."""
        self.state = IDLE
        self.route = []
        self.special_case = False
        self.wait_ticks = 0
        self._current_target = None

    # ----------------------------------------------------------------- movement
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the order life cycle: idle riders with an assigned order start
        picking up; arriving near the restaurant switches to delivering;
        arriving near the customer completes the order and frees the rider
        (or starts the next queued order).
        """
        self.register_new_orders()
        if not self.orders:
            self._reset_to_idle()
            return

        order = self.orders[0]
        if self.state == IDLE:
            self.state = PICKING_UP
            self.route = []
        order.status = "picking_up" if self.state == PICKING_UP else "delivering"

        if self.is_near_location(order):
            self._arrive(order)
            return

        target = self.target_for(order)
        self._current_target = target
        self.special_case = self._planner.is_directly_above_or_below(self.position, target)

        if not self.route or self.route[-1] != target:
            path = self._planner.plan_route(self.position, target,
                                            avoid=self._occupied_by_others())
            if path is None:
                path = self._planner.plan_route(self.position, target)
            if path is None:
                self.special_case = True
                logger.warning("Rider %d cannot find a route to %s", self.rider_id, target)
                return
            self.route = path[1:]

        self._advance(order)
        if self.orders and order is self.orders[0] and self.is_near_location(order):
            self._arrive(order)

    def _advance(self, order: Any) -> None:
        """Spend this tick's movement budget along the planned route.

        Args:
            order: The active order; movement stops early once the rider is
                near the current leg's location.
        """
        budget = self.speed
        while budget > 0 and self.route:
            if self.is_near_location(order):
                return
            tx, ty = self.route[0]
            dx, dy = tx - self.x, ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.route.pop(0)
                continue

            if self._at_node() and (tx, ty) in self._occupied_by_others():
                if self._reroute():
                    continue
                self.special_case = True
                self.wait_ticks += 1
                if self.wait_ticks <= config.MAX_WAIT_TICKS:
                    logger.debug("Rider %d waits for node %s", self.rider_id, (tx, ty))
                    return
                logger.warning("Rider %d forces through congested node %s",
                               self.rider_id, (tx, ty))

            self.wait_ticks = 0
            self.special_case = False
            step = min(budget, dist)
            if dx != 0:
                self.x += step if dx > 0 else -step
            else:
                self.y += step if dy > 0 else -step
            budget -= step

    def _reroute(self) -> bool:
        """Try to find an alternative route that avoids occupied nodes.

        Returns:
            True when a new route with a free next node was installed.
        """
        if self._current_target is None:
            return False
        occupied = self._occupied_by_others()
        path = self._planner.plan_route(self.position, self._current_target, avoid=occupied)
        if path and len(path) > 1 and path[1] not in occupied:
            self.route = path[1:]
            return True
        return False

    def _arrive(self, order: Any) -> None:
        """Handle arrival near the current leg's location.

        Args:
            order: The active order being served.
        """
        self.route = []
        self.wait_ticks = 0
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self.log_event("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            self.orders = [o for o in self.orders if o is not order]
            order.complete(_current_tick())
            self.completed_orders += 1
            self.state = PICKING_UP if self.orders else IDLE
            self.special_case = False
            self._current_target = None
            self.log_event("delivered_to_customer", order.id)
            funds = int(globalvar.get_value("funds") or 0)
            globalvar.set_value("funds", funds + config.DELIVERY_FEE)
            logger.info("Rider %d delivered order %d", self.rider_id, order.id)
