"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging

import globalvar
from config import CONFIG, CONFIG_FILE, load_config_file
from grid import Grid
from order import OrderManager
from order_model import Order
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)


class SystemManager:
    """Central coordinator for funds, riders, orders and simulated time.

    Attributes:
        grid: The 8x8 map.
        order_manager: Creates and assigns orders.
    """

    def __init__(self):
        """Initialise global state and the core subsystems."""
        globalvar._init()
        globalvar.set_value("funds", CONFIG["initial_funds"])
        globalvar.set_value("riders", [])
        globalvar.set_value("rider_id_counter", 0)
        globalvar.set_value("running_state", True)
        globalvar.set_value("simulated_time", 0)
        self.grid = Grid()
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """System funds (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The dynamic list of Rider objects."""
        return globalvar.get_value("riders")

    @property
    def rider_id_counter(self):
        """The last rider ID issued."""
        return globalvar.get_value("rider_id_counter", 0)

    @property
    def running_state(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running_state", True)

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running_state", bool(value))

    @property
    def simulated_time(self):
        """Current simulated tick."""
        return globalvar.get_value("simulated_time", 0)

    def create_rider(self):
        """Create and register a new idle rider with an auto-incremented ID.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If the maximum number of riders is reached.
        """
        if len(self.riders) >= CONFIG["max_riders"]:
            raise RuntimeError(f"maximum of {CONFIG['max_riders']} riders reached")
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider R%d", new_id)
        return rider

    def recruit_if_needed(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruitment costs ``recruit_cost`` from the funds.

        Returns:
            Number of riders recruited.
        """
        recruited = 0
        while (
            self.funds >= CONFIG["recruit_threshold"]
            and len(self.riders) < CONFIG["max_riders"]
        ):
            self.create_rider()
            self.funds -= CONFIG["recruit_cost"]
            recruited += 1
        return recruited

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id: ID of the rider to remove.

        Raises:
            ValueError: If no such rider exists.
            RuntimeError: If the rider still has orders.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    raise RuntimeError(f"R{rider_id} still has active orders")
                self.riders.remove(rider)
                logger.info("Removed rider R%d", rider_id)
                return
        raise ValueError(f"rider R{rider_id} does not exist")

    def tick(self):
        """Advance the simulation by one tick.

        Returns:
            List of Orders completed during this tick.
        """
        globalvar.set_value("simulated_time", self.simulated_time + 1)
        completed = []
        for rider in list(self.riders):
            completed.extend(rider.move())
        for _ in completed:
            self.funds += CONFIG["delivery_fee"]
        if completed:
            self.recruit_if_needed()
        self.check_consistency()
        return completed

    def check_consistency(self):
        """Repair inconsistent rider states.

        Returns:
            Number of repairs performed.
        """
        repairs = 0
        width = Grid.validate_coordinate
        for rider in self.riders:
            if not rider.orders and rider.state != STATE_IDLE:
                logger.warning("Repairing R%d: state without orders", rider.rider_id)
                rider.reset_idle()
                repairs += 1
            rider.x = min(max(rider.x, 0), 800)
            rider.y = min(max(rider.y, 0), 800)
            width(rider.x)
            width(rider.y)
        return repairs

    def place_order(self, res_pos, cus_pos):
        """Create an order, assign it, and run the simulation until delivered.

        Other riders keep moving during the wait, so concurrent deliveries
        progress together.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)``.
            cus_pos: ``(customer_x, customer_y)``.

        Returns:
            Dict with keys "order", "rider", and "new_rider" (bool).

        Raises:
            ValueError: If a coordinate is invalid.
            RuntimeError: If no rider is available or delivery times out.
        """
        recruited = self.recruit_if_needed()
        if not self.riders:
            raise RuntimeError("no rider available and funds are below the recruitment threshold")
        order = self.order_manager.create_order(res_pos, cus_pos)
        try:
            rider = self.order_manager.assign_order(order)
        except RuntimeError:
            self.order_manager.orders.remove(order)
            raise

        ticks = 0
        while not order.is_completed:
            if ticks >= CONFIG["max_ticks_per_order"]:
                raise RuntimeError(
                    f"order #{order.id} was not delivered within "
                    f"{CONFIG['max_ticks_per_order']} ticks"
                )
            self.tick()
            ticks += 1
        return {"order": order, "rider": rider, "new_rider": recruited > 0}

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "config": dict(CONFIG),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            RuntimeError: If the file cannot be written.
        """
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.to_dict(), fh, indent=2)
        except (OSError, TypeError) as exc:
            raise RuntimeError(f"could not save state to {path}: {exc}") from exc
        logger.info("State saved to %s", path)


def init_system():
    """Load configuration, create the system and recruit initial riders.

    Returns:
        A ready-to-use SystemManager.
    """
    load_config_file(CONFIG_FILE)
    system = SystemManager()
    system.recruit_if_needed()
    logger.info("System initialised with %d rider(s)", len(system.riders))
    return system
