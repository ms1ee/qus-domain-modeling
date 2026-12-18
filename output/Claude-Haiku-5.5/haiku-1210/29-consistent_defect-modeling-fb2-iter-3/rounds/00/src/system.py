"""System coordination: funds, rider recruitment, dispatch and ticks.

:class:`SystemManager` is a facade over the global variables stored in
:mod:`globalvar`. :func:`init_system` resets those globals and returns a
ready-to-use manager.
"""

import json
import logging

from globalvar import _init, get_value, set_value
from order import OrderManager, find_best_rider_for_order
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "spawn_x": 400,
    "spawn_y": 400,
    "state_file": "dispatch_state.json",
}


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON object whose keys override
            :data:`DEFAULT_CONFIG`. Unknown keys are ignored.

    Returns:
        A new dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("config %s must contain a JSON object", path)
        return config
    for key, value in data.items():
        if key in config:
            config[key] = value
        else:
            logger.warning("ignoring unknown config key %r", key)
    return config


def init_system(config_path=None):
    """Initialise global state and return a :class:`SystemManager`.

    Sets system funds, an empty rider list, the rider ID counter, the running
    flag, the simulated clock and the order manager.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        A new :class:`SystemManager` instance.
    """
    _init()
    config = load_config(config_path)
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("current_tick", 0)
    set_value("order_manager", OrderManager())
    logger.info("system initialised with funds %s", config["initial_funds"])
    return SystemManager()


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def config(self):
        """Configuration dictionary in use."""
        return get_value("config", DEFAULT_CONFIG)

    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def riders(self):
        """List of all riders."""
        return get_value("riders", [])

    @property
    def rider_id_counter(self):
        """Last issued rider identifier."""
        return get_value("rider_id_counter", 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        set_value("rider_id_counter", int(value))

    @property
    def running(self):
        """True while the main loop should keep running."""
        return get_value("running", False)

    @property
    def current_tick(self):
        """Current simulated time in ticks."""
        return get_value("current_tick", 0)

    @property
    def order_manager(self):
        """The :class:`OrderManager` holding all orders."""
        return get_value("order_manager")

    def stop(self):
        """Request the main loop to terminate."""
        set_value("running", False)

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def create_rider(self):
        """Create a new idle rider at the spawn point and register it.

        Deducts the recruitment cost from system funds.

        Returns:
            The newly created :class:`Rider`.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(
            self.rider_id_counter,
            x=self.config["spawn_x"],
            y=self.config["spawn_y"],
            speed=self.config["rider_speed"],
        )
        self.riders.append(rider)
        self.funds = self.funds - self.config["recruit_cost"]
        logger.info("recruited rider %s", rider.rider_id)
        return rider

    def idle_rider_count(self):
        """Return the number of riders available for new orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def pending_order_count(self):
        """Return the number of orders not yet assigned to a rider."""
        return len(self.order_manager.pending_orders())

    def try_recruit(self):
        """Recruit riders while the recruitment trigger holds.

        Trigger: funds >= 300 and pending orders > idle riders.

        Returns:
            Number of riders recruited by this call.
        """
        recruited = 0
        pending = self.pending_order_count()
        idle = self.idle_rider_count()
        while (
            self.funds >= self.config["recruit_min_funds"]
            and pending > idle
        ):
            self.create_rider()
            recruited += 1
            idle += 1
        return recruited

    def dispatch_pending(self):
        """Assign every pending order to its best rider.

        Returns:
            List of ``(order, rider)`` pairs assigned during this call.
        """
        assigned = []
        if not self.riders:
            return assigned
        for order in self.order_manager.pending_orders():
            rider = find_best_rider_for_order(order)
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            assigned.append((order, rider))
            logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return assigned

    # ------------------------------------------------------------------
    # Order intake and time
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit if needed, and assign it.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            Dictionary with keys ``order``, ``new_rider`` (bool), ``rider``
            (assigned :class:`Rider` or ``None``), ``restaurant`` and
            ``customer`` (snapped grid coordinates).
        """
        order = self.order_manager.create_order(res_pos, cus_pos, self.current_tick)
        recruited = self.try_recruit() > 0
        assigned = self.dispatch_pending()
        rider = None
        for assigned_order, assigned_rider in assigned:
            if assigned_order is order:
                rider = assigned_rider
                break
        return {
            "order": order,
            "new_rider": recruited,
            "rider": rider,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
        }

    def run_tick(self):
        """Advance the simulation by one tick.

        Moves every rider, recruits and dispatches as needed, and checks
        state consistency. A rider that raises an error is recovered rather
        than halting the simulation.

        Returns:
            The new current tick value.
        """
        set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation alive
                logger.exception("error moving rider %s", rider.rider_id)
                rider.recover()
        self.try_recruit()
        self.dispatch_pending()
        for issue in self.check_consistency():
            logger.warning(issue)
        return self.current_tick

    def check_consistency(self):
        """Return a list of human-readable state inconsistencies.

        Returns:
            List of strings describing problems; empty if state is consistent.
        """
        issues = []
        known_ids = {rider.rider_id for rider in self.riders}
        for rider in self.riders:
            if rider.state == STATE_IDLE and rider.current_order is not None:
                issues.append(
                    f"rider {rider.rider_id} is idle but has a current order"
                )
            for order in rider.active_orders():
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        for order in self.order_manager.orders:
            if order.rider_id is not None and order.rider_id not in known_ids:
                issues.append(
                    f"order {order.id} references unknown rider {order.rider_id}"
                )
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)
        return path
