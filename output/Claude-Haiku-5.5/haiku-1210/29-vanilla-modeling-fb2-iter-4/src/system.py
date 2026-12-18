"""System manager: funds, rider recruitment, simulated time and persistence."""

import json
import logging
import os

import globalvar
import rider as rider_module
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_MIN_FUNDS = 300


class SystemManager:
    """Owns funds, riders, the order manager and the simulated clock.

    Attributes:
        funds (int): Current system funds (may become negative).
        rider_id_counter (int): Last issued rider id.
        running_state (bool): Main loop control flag.
        simulated_time (int): Current tick.
        riders (list[Rider]): All riders in the system.
        order_manager (OrderManager): Order bookkeeping.
    """

    def __init__(self):
        """Initialise parameters and publish shared state to globalvar."""
        self.funds = INITIAL_FUNDS
        self.rider_id_counter = 0
        self.running_state = True
        self.simulated_time = 0
        self.riders = []
        self.order_manager = OrderManager()
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("simulated_time", 0)

    def idle_rider_count(self):
        """Return the number of riders that are idle and have no orders."""
        return sum(1 for r in self.riders if r.state == 0 and not r.orders)

    def recruit_if_needed(self, pending_orders):
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_orders: Number of orders waiting for assignment.

        Returns:
            Rider | None: The new rider, or None if no recruitment happened.
        """
        if self.funds < RECRUIT_MIN_FUNDS:
            return None
        if pending_orders <= self.idle_rider_count():
            return None
        return self._recruit_rider()

    def _recruit_rider(self):
        """Create a rider, charge the recruitment cost and register it."""
        self.rider_id_counter += 1
        new_rider = Rider(self.rider_id_counter)
        new_rider.align_clock(self.simulated_time)
        self.riders.append(new_rider)
        self.funds -= RECRUIT_COST
        logger.info("Recruited rider %d", new_rider.rider_id)
        return new_rider

    def tick(self):
        """Advance the simulation by one tick.

        Returns:
            list[dict]: Status records produced during this tick, each with
            the keys "time", "event", "order_id", "rider_id", "x", "y", "state".
        """
        self.simulated_time += 1
        globalvar.set_value("simulated_time", self.simulated_time)
        events = []
        for current in list(self.riders):
            before = len(current.log)
            current.move()
            events.extend(current.log[before:])
        return events

    def check_consistency(self):
        """Check and repair system state.

        Returns:
            list[str]: Descriptions of issues found and repaired.
        """
        messages = []
        for current in self.riders:
            message = current.check_state()
            if message:
                messages.append(message)
            for order in list(current.orders):
                if order.status == "completed":
                    current.orders.remove(order)
                    messages.append(
                        f"Removed completed order {order.id} from "
                        f"rider R{current.rider_id}")
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            messages.append("Duplicate rider identifiers detected")
        return messages

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save(self, path):
        """Write the system snapshot to ``path`` as JSON."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Supported keys: initial_funds, recruit_cost, recruit_min_funds,
    rider_speed, rider_start_x, rider_start_y. Missing keys keep defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The parsed configuration (empty if the file is missing).
    """
    global INITIAL_FUNDS, RECRUIT_COST, RECRUIT_MIN_FUNDS
    if not os.path.exists(path):
        logger.warning("Config file %s not found; using defaults", path)
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    INITIAL_FUNDS = int(data.get("initial_funds", INITIAL_FUNDS))
    RECRUIT_COST = int(data.get("recruit_cost", RECRUIT_COST))
    RECRUIT_MIN_FUNDS = int(data.get("recruit_min_funds", RECRUIT_MIN_FUNDS))
    rider_module.DEFAULT_SPEED = int(
        data.get("rider_speed", rider_module.DEFAULT_SPEED))
    rider_module.DEFAULT_X = int(
        data.get("rider_start_x", rider_module.DEFAULT_X))
    rider_module.DEFAULT_Y = int(
        data.get("rider_start_y", rider_module.DEFAULT_Y))
    return data


def init_system():
    """Reset global state and create the system manager.

    Returns:
        SystemManager: The initialised system manager (also stored in
        globalvar under the key "system").
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    logger.info("System initialized with funds %d", manager.funds)
    return manager
