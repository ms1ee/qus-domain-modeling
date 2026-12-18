"""System-level management: funds, rider recruitment, ticks and persistence."""

import json
import logging
import os

import globalvar
from order import OrderManager
from rider import IDLE, STATE_NAMES, Rider
from order_model import STATUS_COMPLETED

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self):
        """Create the manager bound to the global state."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def params(self):
        """Return the system parameter dictionary."""
        return globalvar.get_value("params")

    @property
    def funds(self):
        """Return the current system funds."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value):
        """Set the system funds to an integer value."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """Return the list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self):
        """Return the current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """Return the main loop running flag."""
        return globalvar.get_value("running", False)

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def idle_riders(self):
        """Return riders that are idle and have no queued orders."""
        return [r for r in self.riders if r.state == IDLE and not r.orders]

    def _next_rider_id(self):
        """Increment and return the rider id counter."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def create_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            Rider: The newly created rider.
        """
        cost = self.params["recruit_cost"]
        rider = Rider(self._next_rider_id())
        self.funds = self.funds - cost
        self.riders.append(rider)
        logger.info("Recruited rider #%s (cost %s, funds %s)",
                    rider.rider_id, cost, self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            Rider | None: The new rider, or None if no recruitment happened.
        """
        if (self.funds >= self.params["recruit_threshold"]
                and pending_count > len(self.idle_riders())):
            return self.create_rider()
        return None

    # ------------------------------------------------------------------
    # Orders and dispatch
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create a pending order from raw coordinates.

        Args:
            res_pos: Raw restaurant (x, y).
            cus_pos: Raw customer (x, y).

        Returns:
            Order: The created order (not yet assigned).
        """
        return self.orders.create_order(res_pos, cus_pos)

    def dispatch_pending(self):
        """Assign every pending order, recruiting riders when needed.

        Returns:
            tuple[list[Rider], list[tuple]]: Riders recruited during this
            call, and a list of (order, rider) assignments made.
        """
        pending = self.orders.pending_orders()
        recruited = []
        assigned = []
        for index, order in enumerate(pending):
            remaining = len(pending) - index
            new_rider = self.maybe_recruit(remaining)
            if new_rider is not None:
                recruited.append(new_rider)
            rider = self.orders.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return recruited, assigned

    def tick(self):
        """Advance the simulation by one tick.

        Returns:
            int: The new tick value.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        self.dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation running
                logger.exception("Rider #%s failed during tick; recovering",
                                 rider.rider_id)
                rider.recover()
        return self.tick_count

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self):
        """Check internal state invariants.

        Returns:
            list[str]: Human-readable descriptions of detected issues.
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id #{rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                issues.append(f"rider #{rider.rider_id} has invalid state")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider #{rider.rider_id} is "
                              f"{rider.state_name} without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order #{order.id} not bound to "
                                  f"rider #{rider.rider_id}")
                if order.status == STATUS_COMPLETED:
                    issues.append(f"completed order #{order.id} still queued "
                                  f"on rider #{rider.rider_id}")
        return issues

    def repair(self):
        """Fix recoverable inconsistencies.

        Returns:
            list[str]: Descriptions of the repairs performed.
        """
        fixes = []
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                rider.recover()
                fixes.append(f"reset rider #{rider.rider_id} to idle")
        return fixes

    def save_state(self, path):
        """Write funds, riders, orders and parameters to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "params": dict(self.params),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.orders.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def load_config(path):
    """Load system parameter overrides from a JSON configuration file.

    Only keys that already exist in the parameter dictionary and hold integer
    values are applied.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The parsed JSON document.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the file is not valid JSON.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    params = globalvar.get_value("params")
    for key, value in (data.get("params") or {}).items():
        if key in params and isinstance(value, int) and not isinstance(value, bool):
            params[key] = value
    return data


def init_system(config_path=None):
    """Initialise global state and return the system manager.

    Args:
        config_path: Optional JSON configuration file. Ignored if missing.

    Returns:
        SystemManager: Manager bound to the freshly initialised state.
    """
    globalvar._init()
    manager = SystemManager()
    if config_path and os.path.isfile(config_path):
        try:
            load_config(config_path)
            globalvar.set_value("funds", globalvar.get_value("params")["initial_funds"])
        except (OSError, ValueError) as exc:
            logger.warning("Could not load config %s: %s", config_path, exc)
    return manager
