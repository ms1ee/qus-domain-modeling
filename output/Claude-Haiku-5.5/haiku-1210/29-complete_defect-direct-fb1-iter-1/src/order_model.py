"""Order data model with coordinate conversion and lifecycle tracking."""

import globalvar
import grid

ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering",
                  "completed")


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: Raw restaurant ``(x, y)`` input (0-800).
        cus_pos: Raw customer ``(x, y)`` input (0-800).
        res_cell / cus_cell: Grid cell indices ``(col, row)``.
        res_center / cus_center: Cell centre points.
        res_access / cus_access: Street intersections used for routing.
        status: One of ``ORDER_STATUSES``; ``"completed"`` after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time / pickup_time / end_time: Simulated tick values.
        distance: Units travelled by the rider for this order.
        time_taken: Ticks between creation and completion.
        efficiency: Distance per tick over the order lifetime.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, integers in 0-800.
            cus_pos: ``(x, y)`` customer location, integers in 0-800.

        Raises:
            grid.CoordinateError: If any coordinate is invalid.
        """
        self.res_pos = grid.validate_position(res_pos, "restaurant")
        self.cus_pos = grid.validate_position(cus_pos, "customer")

        counter = (globalvar.get_value("order_counter") or 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.res_cell = grid.cell_of(*self.res_pos)
        self.cus_cell = grid.cell_of(*self.cus_pos)
        self.res_center = grid.cell_center(*self.res_pos)
        self.cus_center = grid.cell_center(*self.cus_pos)
        self.res_access = grid.access_point(*self.res_pos)
        self.cus_access = grid.access_point(*self.cus_pos)

        self.status = "pending"
        self.rider_id = None
        self.start_time = globalvar.get_value("tick") or 0
        self.pickup_time = None
        self.end_time = None
        self.distance = 0
        self.time_taken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, end_time):
        """Mark the order as delivered and compute efficiency metrics.

        Args:
            end_time: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.end_time = end_time
        self.time_taken = max(0, end_time - self.start_time)
        self.efficiency = round(self.distance / max(self.time_taken, 1), 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "pickup_time": self.pickup_time,
            "end_time": self.end_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
