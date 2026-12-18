"""Rider model: state machine, street-based movement, and event log."""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

import config
import globalvar
from path_planner import PathPlanner, Point, cell_index

if TYPE_CHECKING:  # pragma: no cover
    from order_model import Order

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

START_POSITION: Point = (50, 50)
_DEFAULT_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid.

    Riders start idle at the centre of cell (0, 0). Assigned orders are
    processed in order: pick up at the restaurant, then deliver to the
    customer. Movement is axis-aligned, so riders turn only at right
    angles and travel along street-preferring routes.

    Attributes:
        rider_id: Unique identifier.
        x / y: Current position in map units.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first is the active one.
        special_case: True during straight-line moves to a target directly
            above/below/beside, or while waiting on a blocked cell.
        log: Status-change entries (dicts with "event" and "order_id").
        trail: Positions visited while serving the current order.
    """

    def __init__(self, rider_id: int, planner: Optional[PathPlanner] = None):
        """Create an idle rider at the default start position.

        Args:
            rider_id: Unique rider identifier.
            planner: Optional path planner; a shared default is used when
                omitted.
        """
        self.rider_id = rider_id
        self.x, self.y = START_POSITION
        self.speed = max(1, int(config.PARAMS["rider_speed"]))
        self.state = IDLE
        self.orders: List["Order"] = []
        self.special_case = False
        self.route: List[Point] = []
        self.wait_ticks = 0
        self.distance_travelled = 0
        self.planner = planner or _DEFAULT_PLANNER
        self.log: List[Dict[str, Any]] = []
        self.trail: List[Point] = [(self.x, self.y)]
        self._log(EVENT_SPAWN, None, "Rider spawned and idle")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    def current_order(self) -> Optional["Order"]:
        """Return the active order, or None if the rider has none."""
        return self.orders[0] if self.orders else None

    def _now(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _log(self, event: str, order_id: Optional[int], text: str) -> None:
        """Append a status event and trim the log to its size limit."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "description": text,
        }
        self.log.append(entry)
        limit = int(config.PARAMS["log_limit"])
        if len(self.log) > limit:
            del self.log[: len(self.log) - limit]
        logger.debug("Rider %d: %s %s", self.rider_id, event, text)

    def _other_riders(self) -> List["Rider"]:
        """Return all other riders known to the global store."""
        riders = globalvar.get_value("riders", []) or []
        return [r for r in riders if r is not self]

    def _occupied_cells(self) -> Set[Tuple[int, int]]:
        """Return grid indices currently occupied by other riders."""
        return {
            (cell_index(r.x), cell_index(r.y)) for r in self._other_riders()
        }

    def _is_blocked(self, target: Point) -> bool:
        """Return True if another rider stands on ``target``."""
        return any(r.position() == target for r in self._other_riders())

    def _record_trail(self) -> None:
        """Append the current position to the trail if it changed."""
        if not self.trail or self.trail[-1] != (self.x, self.y):
            self.trail.append((self.x, self.y))

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def set_route(self, target: Point) -> None:
        """Plan the route from the current position to ``target``.

        If the target lies directly above/below or beside the rider, the
        rider moves in a straight line (special case). Otherwise the
        street-preferring planner is used and the route avoids cells
        occupied by other riders when possible.

        Args:
            target: Destination cell centre.
        """
        tx, ty = target
        if (tx, ty) == (self.x, self.y):
            self.route = []
            self.special_case = False
            return
        if tx == self.x or ty == self.y:
            self.special_case = True
            self.route = [(tx, ty)]
            return
        self.special_case = False
        path = self.planner.plan(
            (self.x, self.y), target, occupied=self._occupied_cells()
        )
        waypoints = path.waypoints()
        if waypoints and waypoints[0] == (self.x, self.y):
            waypoints = waypoints[1:]
        self.route = waypoints

    def _advance(self) -> bool:
        """Move up to ``speed`` units along the current route.

        Movement is axis-aligned. If the next waypoint is occupied by
        another rider the rider waits, up to the deadlock wait limit,
        after which it proceeds anyway to avoid a deadlock.

        Returns:
            True if the route has been fully traversed (arrived).
        """
        budget = self.speed
        order = self.current_order()
        while self.route and budget > 0:
            tx, ty = self.route[0]
            if (tx, ty) == (self.x, self.y):
                self.route.pop(0)
                continue
            if self._is_blocked((tx, ty)):
                if self.wait_ticks < int(
                    config.PARAMS["deadlock_wait_limit"]
                ):
                    self.wait_ticks += 1
                    self.special_case = True
                    break
                logger.warning(
                    "Rider %d forced past blocked cell (%d, %d)",
                    self.rider_id,
                    tx,
                    ty,
                )
            self.wait_ticks = 0
            if self.x != tx:
                step = min(abs(tx - self.x), budget)
                self.x += step if tx > self.x else -step
            else:
                step = min(abs(ty - self.y), budget)
                self.y += step if ty > self.y else -step
            budget -= step
            self.distance_travelled += step
            if order is not None:
                order.distance += step
        return not self.route

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the state transitions:
        idle -> picking up when an order is accepted (logged as
        ``accepted_order``), picking up -> delivering on arrival at the
        restaurant (``arrived_at_merchant``), and delivering -> idle on
        delivery (``delivered_to_customer``).
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                self.state = IDLE
                self.route = []
                self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            self.trail = [(self.x, self.y)]
            order.status = "picking_up"
            self._log(EVENT_ACCEPTED, order.id, f"Accepted order {order.id}")
            self.set_route(order.restaurant_pos)

        if self.state == PICKING_UP:
            arrived = self._advance()
            self._record_trail()
            if arrived:
                self.state = DELIVERING
                order.status = "delivering"
                self._log(
                    EVENT_ARRIVED,
                    order.id,
                    f"Arrived at restaurant for order {order.id}",
                )
                self.set_route(order.customer_pos)
            return

        if self.state == DELIVERING:
            arrived = self._advance()
            self._record_trail()
            if arrived:
                self._complete_order(order)

    def _complete_order(self, order: "Order") -> None:
        """Finish the active order and return the rider to idle."""
        order.mark_completed(self._now())
        if order in self.orders:
            self.orders.remove(order)
        self.state = IDLE
        self.route = []
        self.special_case = False
        self.wait_ticks = 0
        self._log(
            EVENT_DELIVERED,
            order.id,
            f"Delivered order {order.id} to customer",
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
        }
