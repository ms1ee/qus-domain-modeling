"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging
import os

from config import DEFAULT_CONFIG, STATE_IDLE, load_config, STATE_FILE
from globalvar import _init, get_value, set_value
from grid_map import GridMap
from order import find_best_rider_for_order
from order_model import ASSIGNED_STATES, OrderManager
from path_planner import PathPlanner
from rider import Rider

LOGGER = logging.getLogger("dispatch.system")


class SystemManager:
    """Owns the funds, rider list, order manager, map and simulation clock.

    Attributes:
        config: Effective configuration dictionary.
        funds: Integer system funds (may become negative).
        rider_id_counter: Last rider id handed out.
        running_state: True while the main loop should keep running.
        current_time: Simulated tick counter.
        grid_map: GridMap instance.
        path_planner: PathPlanner instance.
        order_manager: OrderManager instance.
    """

    def __init__(self, config=None):
        """Create the system with initial parameters.

        Args:
            config: Optional dictionary overriding DEFAULT_CONFIG values.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.funds = int(cfg["initial_funds"])
        self.rider_id_counter = 0
        self.running_state = True
        self.current_time = 0
        self.grid_map = GridMap()
        self.path_planner = PathPlanner(grid_size=cfg["grid_cells"])
        self.order_manager = OrderManager()
        set_value("riders", [])
        set_value("current_time", 0)
        set_value("rider_speed", int(cfg["rider_speed"]))
        set_value("rider_start_x", int(cfg["rider_start_x"]))
        set_value("rider_start_y", int(cfg["rider_start_y"]))

    @property
    def riders(self):
        """Return the list of riders (stored in the global variable store)."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def idle_rider_count(self):
        """Return the number of riders that are idle and have no orders."""
        return sum(1 for r in self.riders
                   if r.state == STATE_IDLE and not r.active_orders())

    def should_recruit(self, pending_count):
        """Decide whether a new rider must be recruited.

        Args:
            pending_count: Number of unassigned orders.

        Returns:
            bool: True if funds >= recruit_min_funds and pending orders
            exceed idle riders.
        """
        enough_funds = self.funds >= int(self.config["recruit_min_funds"])
        return enough_funds and pending_count > self.idle_rider_count()

    def recruit_rider(self):
        """Create a new rider and charge the recruitment cost.

        Returns:
            Rider: The newly created rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= int(self.config["recruit_cost"])
        LOGGER.info("recruited rider %s; funds now %s", rider.rider_id,
                    self.funds)
        return rider

    def dispatch_order(self, order):
        """Register an order and assign it to the best rider.

        Recruits a rider first when the recruitment rule is met. The order is
        marked as assigned before it is appended, so appending triggers the
        rider's acceptance transition without overwriting the order status.

        Args:
            order: Order to dispatch.

        Returns:
            tuple[Rider | None, bool]: The assigned rider (None if no rider
            could be used, in which case the order stays pending) and whether
            a new rider was recruited.
        """
        self.order_manager.add(order)
        new_rider = False
        if self.should_recruit(self.order_manager.pending_count()):
            self.recruit_rider()
            new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            LOGGER.warning("no rider available for order %s", order.id)
            return None, new_rider
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.sync_state()
        return rider, new_rider

    def tick(self):
        """Advance the simulation by one unit of time.

        Returns:
            None
        """
        self.current_time += 1
        set_value("current_time", self.current_time)
        for rider in list(self.riders):
            rider.move()

    def run_ticks(self, count):
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run.

        Returns:
            None
        """
        for _ in range(int(count)):
            if not self.running_state:
                break
            self.tick()

    def check_consistency(self):
        """Return a list of human-readable state inconsistencies.

        Returns:
            list[str]: Empty when the system is consistent.
        """
        issues = []
        rider_ids = {r.rider_id for r in self.riders}
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state == STATE_IDLE and active:
                issues.append(f"rider {rider.rider_id} is idle with "
                              f"{len(active)} active order(s)")
            if rider.state != STATE_IDLE and not active:
                issues.append(f"rider {rider.rider_id} is busy (state "
                              f"{rider.state}) with no active orders")
        for order in self.order_manager.orders:
            if order.status in ASSIGNED_STATES and order.rider_id not in rider_ids:
                issues.append(f"order {order.id} references missing rider "
                              f"{order.rider_id}")
        return issues

    def recover(self):
        """Detect inconsistencies and repair rider states.

        Returns:
            list[str]: The issues that were found before repair.
        """
        issues = self.check_consistency()
        for rider in self.riders:
            rider.sync_state()
        if issues:
            LOGGER.warning("recovered from %d inconsistency(ies)", len(issues))
        return issues

    def snapshot(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": self.rider_id_counter,
            "running_state": self.running_state,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path=STATE_FILE):
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Returns:
            str: The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2, default=str)
        os.replace(tmp_path, path)
        return path

    def shutdown(self):
        """Stop the main loop.

        Returns:
            None
        """
        self.running_state = False


def init_system(config_path=None):
    """Initialise global state and create the SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file. Defaults to
            ``dispatch_config.json`` in the working directory when present.

    Returns:
        SystemManager: The initialised system.
    """
    _init()
    config = load_config(config_path) if config_path else load_config()
    system = SystemManager(config)
    set_value("system", system)
    return system
