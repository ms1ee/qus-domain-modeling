"""Rider model: state machine, order queue and street movement."""

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_tick, get_value
from path_planner import CELL_SIZE, GRID_CELLS, PathPlanner, manhattan

LOGGER = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking_up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

MAX_LOG_ENTRIES = 10000
DEFAULT_MIN_SPEED = 5
DEFAULT_MAX_SPEED = 10

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves along streets and serves an order queue.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while directly above/below the current target.
        log: Status change records (dicts with "event" and "order_id").
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a random road point (a street, not a hundreds point).

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        min_speed = int(get_value("min_speed", DEFAULT_MIN_SPEED))
        max_speed = int(get_value("max_speed", DEFAULT_MAX_SPEED))
        self.speed = random.randint(min_speed, max(min_speed, max_speed))
        self.x, self.y = self._random_road_start()
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._accepted_ids = set()
        self._record(EVENT_SPAWN, None)

    @staticmethod
    def _random_road_start() -> Point:
        """Pick a random road point: on a street line, strictly inside a block.

        The fixed coordinate is a grid line (a multiple of 100) and the free
        coordinate lies strictly between two grid lines, so the point is a
        road point rather than a restaurant/customer location.
        """
        line = random.randrange(GRID_CELLS + 1) * CELL_SIZE
        offset = random.randint(1, CELL_SIZE - 1)
        block = random.randrange(GRID_CELLS) * CELL_SIZE
        free = block + offset
        if random.random() < 0.5:
            return (free, line)
        return (line, free)

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, point: Point) -> int:
        """Return the Manhattan distance from the rider to ``point``."""
        return manhattan(self.position, point)

    def current_target(self) -> Optional[Point]:
        """Return the point the rider is heading to, or None when idle."""
        if not self.orders:
            return None
        if self.state == PICKING_UP:
            return self.orders[0].res_pos
        if self.state == DELIVERING:
            return self.orders[0].cus_pos
        return None

    def estimated_backlog(self) -> int:
        """Return the approximate remaining travel distance of all orders."""
        total = 0
        pos = self.position
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == DELIVERING:
                total += manhattan(pos, order.cus_pos)
                pos = order.cus_pos
                continue
            total += manhattan(pos, order.res_pos)
            total += manhattan(order.res_pos, order.cus_pos)
            pos = order.cus_pos
        return total

    def accept_pending_orders(self) -> None:
        """Register newly appended orders and start pickup if idle.

        An order is assigned by appending it to ``rider.orders``. This method
        logs the "accepted_order" event for every new order and moves an idle
        rider into the picking-up state.
        """
        for order in self.orders:
            if order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            if order.status == "created":
                order.status = "assigned"
            if getattr(order, "rider_id", None) is None:
                order.rider_id = self.rider_id
            self._record(EVENT_ACCEPTED, order.id)
        if self.orders and self.state == IDLE:
            self.state = PICKING_UP
            self.orders[0].status = "picking_up"

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance, arrival-driven state transitions and
        movement towards the current target along the streets.
        """
        self.accept_pending_orders()
        self._process_arrivals()
        target = self.current_target()
        if target is None:
            self.special_case = False
            return
        tx, ty = target
        self.special_case = self.x == tx and self.y != ty
        for _ in range(self.speed):
            if (self.x, self.y) == target:
                break
            self.x, self.y = self._planner.next_position(self.x, self.y, tx, ty)
        self._process_arrivals()

    def _process_arrivals(self) -> None:
        """Apply state transitions for every target reached at the current position."""
        if not self.orders:
            if self.state != IDLE:
                LOGGER.warning("Rider %s had no orders; resetting to idle", self.rider_id)
                self.state = IDLE
            return
        tick = get_tick()
        while self.orders and self.state != IDLE:
            order = self.orders[0]
            if self.state == PICKING_UP:
                if self.position != order.res_pos:
                    break
                self.state = DELIVERING
                order.status = "delivering"
                self._record(EVENT_ARRIVED_MERCHANT, order.id)
            else:
                if self.position != order.cus_pos:
                    break
                order.complete(tick)
                self.orders.pop(0)
                self._accepted_ids.discard(order.id)
                self._record(EVENT_DELIVERED, order.id)
                if self.orders:
                    self.state = PICKING_UP
                    self.orders[0].status = "picking_up"
                else:
                    self.state = IDLE

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": get_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
