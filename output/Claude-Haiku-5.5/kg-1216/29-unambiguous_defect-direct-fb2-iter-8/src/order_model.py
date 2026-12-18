"""Order data model: coordinate snapping, lifecycle and statistics."""

import globalvar

MAP_SIZE = 800
CELL_SIZE = 100

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def _config(key, default):
    """Read a system parameter from the configuration store."""
    return (globalvar.get_value("config") or {}).get(key, default)


def validate_coordinate(value):
    """Validate that a coordinate is an integer within 0-800.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate {value!r} is not an integer")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
    return value


def snap_to_grid(value):
    """Adjust a coordinate to the nearest grid intersection (multiple of 100).

    Args:
        value: Coordinate value (clamped to 0-800 first).

    Returns:
        Integer grid coordinate.
    """
    v = min(max(int(value), 0), MAP_SIZE)
    return min(MAP_SIZE, ((v + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE)


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _next_order_id():
    """Increment and return the global order id counter."""
    counter = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid position (x, y).
        cus_pos: Customer grid position (x, y).
        status: One of created, assigned, picking_up, delivering,
            completed, rejected.
        rider_id: Identifier of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        completed_tick: Tick of delivery, or None.
        distance: Manhattan distance restaurant -> customer.
        time_taken: Ticks from creation to delivery, or None.
        efficiency: Distance covered per tick, or None.
        fee: Revenue credited on completion.
    """

    def __init__(self, res_pos, cus_pos, order_id=None, start_tick=None):
        """Create an order and snap its coordinates to the grid.

        Args:
            res_pos: Restaurant (x, y) input coordinates.
            cus_pos: Customer (x, y) input coordinates.
            order_id: Optional fixed id (used when restoring state).
            start_tick: Optional creation tick; defaults to the current tick.
        """
        self.id = order_id if order_id is not None else _next_order_id()
        self.res_pos = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.cus_pos = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.status = STATUS_CREATED
        self.rider_id = None
        if start_tick is None:
            start_tick = globalvar.get_value("tick", 0)
        self.start_tick = start_tick
        self.completed_tick = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        self.efficiency = None
        self.fee = 0

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to rider.orders.

        Args:
            rider_id: Identifier of the target rider.

        Returns:
            The Rider object that received the order.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"rider {rider_id} not found")
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        if self not in rider.orders:
            rider.orders.append(self)
        return rider

    def complete(self, tick=None):
        """Mark the order delivered, record statistics and credit the fee.

        Args:
            tick: Completion tick; defaults to the current tick.
        """
        if tick is None:
            tick = globalvar.get_value("tick", 0)
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        self.time_taken = max(tick - self.start_tick, 0)
        if self.time_taken:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        self.fee = _config("delivery_fee", 200)
        globalvar.set_value("funds", globalvar.get_value("funds", 0) + self.fee)

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "fee": self.fee,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from its saved representation."""
        order = cls(data["res_pos"], data["cus_pos"],
                    order_id=int(data["id"]),
                    start_tick=int(data.get("start_tick", 0)))
        order.status = data.get("status", STATUS_CREATED)
        order.rider_id = data.get("rider_id")
        order.completed_tick = data.get("completed_tick")
        order.time_taken = data.get("time_taken")
        order.efficiency = data.get("efficiency")
        order.fee = data.get("fee", 0)
        return order
