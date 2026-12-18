"""Rider model: state machine, order handling and movement."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that picks up and delivers orders on the street grid.

    State values:
        0 (IDLE): available for new orders.
        1 (PICKING_UP): en route to the restaurant.
        2 (DELIVERING): en route to the customer.

    Log events recorded in ``log``:
        "spawn", "accepted_order", "arrived_at_merchant",
        "delivered_to_customer".
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2

    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    def __init__(self, rider_id):
        """Create a rider on a road at a deterministic starting point.

        Args:
            rider_id: Unique integer identifier of the rider.
        """
        self.rider_id = rider_id
        self.x, self.y = PathPlanner.spawn_point(rider_id)
        self.speed = config.RIDER_SPEED
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self.stall_ticks = 0
        self._route = None
        self._route_goal = None
        self.record_event("spawn", None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    def position(self):
        """Return the current (x, y) position of the rider."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable name of the current state."""
        return Rider.STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the order being served now, or None if there is none."""
        return self.orders[0] if self.orders else None

    def target(self):
        """Return the current movement target, or None when idle."""
        order = self.current_order()
        if order is None or self.state == Rider.IDLE:
            return None
        if self.state == Rider.PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def record_event(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (for example "accepted_order").
            order_id: Related order id, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("time", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            Idle -> Picking Up when an order is waiting,
            Picking Up -> Delivering on reaching the restaurant,
            Delivering -> Idle on delivering to the customer.
        """
        if self.state == Rider.IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])

        order = self.current_order()
        if order is None:
            logger.warning("Rider %s has no order while busy; resetting",
                           self.rider_id)
            self.state = Rider.IDLE
            return

        target = tuple(order.res_pos) if self.state == Rider.PICKING_UP \
            else tuple(order.cus_pos)
        self._advance_towards(target)

        if self.position() != target:
            return

        if self.state == Rider.PICKING_UP:
            self.state = Rider.DELIVERING
            order.mark_delivering()
            self.record_event("arrived_at_merchant", order.id)
        else:
            self.record_event("delivered_to_customer", order.id)
            order.complete()
            self.orders.remove(order)
            self.state = Rider.IDLE
            self.special_case = False
            self._route = None
            self._route_goal = None

    def _accept_order(self, order):
        """Switch from idle to picking up for the given order."""
        self.state = Rider.PICKING_UP
        order.mark_picking_up()
        self.record_event("accepted_order", order.id)

    def _sync_route(self, target):
        """Ensure the cached route starts at the rider's position and ends at
        ``target``; recompute it otherwise.
        """
        if (self._route is None or self._route_goal != target
                or not self._route or self._route[0] != self.position()):
            self._route = PathPlanner.plan_route(self.position(), target)
            self._route_goal = target

    def _advance_towards(self, target):
        """Move up to ``speed`` units along the street route toward ``target``.

        Riders yield when the next cell is occupied by another rider, up to
        MAX_STALL_TICKS consecutive ticks, after which they force through
        to avoid deadlocks.

        Args:
            target: (x, y) destination point.
        """
        target = (int(target[0]), int(target[1]))
        if self.position() == target:
            self.special_case = False
            return

        # Special case: rider is directly above/below or beside the target.
        self.special_case = (self.x == target[0] or self.y == target[1])

        others = {(r.x, r.y) for r in globalvar.get_value("riders", [])
                  if r is not self}
        steps = self.speed
        while steps > 0 and self.position() != target:
            self._sync_route(target)
            if len(self._route) < 2:
                break
            nxt = self._route[1]
            if nxt in others and self.stall_ticks < config.MAX_STALL_TICKS:
                self.stall_ticks += 1
                return
            self.x, self.y = nxt
            self._route.pop(0)
            self.distance_travelled += 1
            self.stall_ticks = 0
            steps -= 1
