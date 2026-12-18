"""Order data model for the food delivery simulator."""

from globalvar import get_value

MAP_SIZE = 800
CELL_SIZE = 100


def snap_to_cell(value):
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values are clamped to the valid map range 0-800 before conversion.

    Args:
        value: Raw integer coordinate.

    Returns:
        Integer coordinate that is a multiple of 100.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    return (clamped // CELL_SIZE) * CELL_SIZE


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant grid position ``[x, y]``.
        cus_pos: Customer grid position ``[x, y]``.
        status: ``"pending"``, ``"assigned"`` or ``"completed"``.
        rider_id: Identifier of the assigned rider, or None.
        startTime: Simulated tick at which the order was created.
        completionTime: Tick at which the order was delivered, or None.
        distance: Manhattan distance between restaurant and customer.
        timeTaken: Ticks between creation and completion, or None.
        efficiency: Distance units covered per tick, or None.
    """

    _id_counter = 0

    def __init__(self, res_pos, cus_pos):
        """Create a new order from raw coordinates.

        Args:
            res_pos: Sequence ``[x, y]`` of the restaurant (0-800).
            cus_pos: Sequence ``[x, y]`` of the customer (0-800).
        """
        Order._id_counter += 1
        self.id = Order._id_counter
        self.res_pos = [snap_to_cell(res_pos[0]), snap_to_cell(res_pos[1])]
        self.cus_pos = [snap_to_cell(cus_pos[0]), snap_to_cell(cus_pos[1])]
        self.status = "pending"
        self.rider_id = None
        self.startTime = get_value("currentTick", 0)
        self.completionTime = None
        self.distance = (abs(self.cus_pos[0] - self.res_pos[0])
                         + abs(self.cus_pos[1] - self.res_pos[1]))
        self.timeTaken = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, tick):
        """Mark the order as delivered and record completion metrics.

        Args:
            tick: Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.completionTime = tick
        self.timeTaken = max(0, tick - self.startTime)
        if self.timeTaken > 0:
            self.efficiency = round(self.distance / self.timeTaken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self):
        """Serialize the order to a JSON-compatible dictionary.

        Returns:
            Dictionary representation of the order.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "startTime": self.startTime,
            "completionTime": self.completionTime,
            "distance": self.distance,
            "timeTaken": self.timeTaken,
            "efficiency": self.efficiency,
        }
