"""Rider model: state machine, order handling and movement.

Rider states:
    0 = IDLE          available for new orders
    1 = PICKING_UP    en route to the restaurant
    2 = DELIVERING    en route to the customer

Assigning an order by appending it to ``rider.orders`` moves an idle rider
to PICKING_UP and logs "accepted_order". Each call to ``move()`` advances
the rider by one tick, handling travel and arrival events.
"""

import globalvar
from path_planner import PathPlanner

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

RIDER_SPEED = 10
START_X = 400
START_Y = 400

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}


class _OrderList(list):
    """List of rider orders that reports appended orders to its owner rider."""

    def __init__(self, owner, items=()):
        """Create the order list.

        Args:
            owner: Rider that owns this list.
            items: Optional initial orders.
        """
        super().__init__(items)
        self._owner = owner

    def append(self, order):
        """Append an order and notify the rider that it was assigned.

        Args:
            order: Order being assigned.
        """
        super().append(order)
        self._owner._on_order_assigned(order)

    def insert(self, index, order):
        """Insert an order and notify the rider that it was assigned.

        Args:
            index: Insertion index.
            order: Order being assigned.
        """
        super().insert(index, order)
        self._owner._on_order_assigned(order)


class Rider:
    """A delivery rider that follows orders along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick (initially 10).
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned to this rider, including completed
            orders kept as delivery history.
        special_case: True when the rider is directly above or below its
            current target on the same column.
        log: List of dict entries describing key events. Each entry has
            the keys "event", "order_id", "tick", "x", "y" and "state".
    """

    def __init__(self, rider_id):
        """Create a rider at the default start position (400, 400).

        Args:
            rider_id: Unique integer ID.
        """
        self.rider_id = int(rider_id)
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.orders = _OrderList(self)
        self.special_case = False
        self.log = []
        self._log("spawn", None)

    @property
    def position(self):
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def coordinates(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def status(self):
        """Alias of ``state``."""
        return self.state

    @staticmethod
    def _now():
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def _log(self, event, order_id):
        """Append a key event to the rider's log.

        Args:
            event: Event name.
            order_id: Related order ID or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def state_name(self):
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return the orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if not order.is_completed()]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def _on_order_assigned(self, order):
        """Handle a newly assigned order: idle riders start picking up.

        Args:
            order: The order that was just appended.
        """
        if self.state == IDLE and self.current_order() is order:
            self._accept(order)

    def move(self):
        """Advance the rider by one tick.

        Travels toward the current target and handles the arrival events at
        the restaurant and at the customer. An idle rider with an active
        order starts picking up first.
        """
        if self.state == IDLE:
            pending = self.active_orders()
            if not pending:
                return
            self._accept(pending[0])

        order = self.current_order()
        if order is None:
            self._become_idle()
            return

        target = order.restaurant_pos if self.state == PICKING_UP else order.customer_pos
        self._travel(target)
        if (self.x, self.y) == target:
            self._handle_arrival(order)

    def _accept(self, order):
        """Transition from idle to picking up for ``order``."""
        self.state = PICKING_UP
        order.mark_picking_up()
        self._log("accepted_order", order.id)

    def _handle_arrival(self, order):
        """Process arrival at the current target.

        Arriving at the restaurant switches to delivering. Arriving at the
        customer completes the order and either moves on to the next order
        (picking up) or becomes idle.
        """
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_delivering()
            self._log("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(self._now())
            self._log("delivered_to_customer", order.id)
            remaining = self.active_orders()
            if remaining:
                self.state = PICKING_UP
                remaining[0].mark_picking_up()
            else:
                self._become_idle()

    def _become_idle(self):
        """Set the rider to idle and clear special flags."""
        self.state = IDLE
        self.special_case = False

    def _occupied_by_others(self):
        """Return the set of positions currently held by other riders."""
        occupied = set()
        for other in globalvar.get_value("riders", []) or []:
            if other is not self:
                occupied.add((other.x, other.y))
        return occupied

    def _travel(self, target):
        """Move up to ``speed`` units toward ``target`` along streets.

        Args:
            target: (x, y) destination point.
        """
        occupied = self._occupied_by_others()
        budget = self.speed
        while budget > 0 and (self.x, self.y) != target:
            nx, ny, used = PathPlanner.step(
                self.x, self.y, target[0], target[1], budget, occupied
            )
            if used <= 0:
                break
            self.x, self.y = nx, ny
            budget -= used
        self.special_case = self.x == target[0] and self.y != target[1]

    def repair_state(self):
        """Bring the rider's state back into agreement with its orders.

        Used by the error recovery routine. A rider without active orders
        becomes idle. A rider with active orders that is idle starts
        picking up its first active order.
        """
        if not self.active_orders():
            self._become_idle()
            return
        if self.state == IDLE:
            first = self.current_order()
            self.state = PICKING_UP
            first.mark_picking_up()
            self._log("accepted_order", first.id)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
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

    def __repr__(self):
        return f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), state={self.state})"
