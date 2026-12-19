"""System coordination: funds, rider recruitment and simulation ticks."""

import json
import logging
import os

import globalvar
from config import load_config
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns system funds, the rider roster and the simulation clock.

    Attributes:
        config: Active configuration dictionary.
        funds: Integer system balance (may be negative).
        rider_id_counter: Last issued rider identifier.
        is_running: Boolean controlling the main loop.
        tick_count: Current simulated time.
        riders: Rider roster (shared with globalvar under "riders").
        order_manager: OrderManager instance.
    """

    def __init__(self, config=None):
        """Create the system manager.

        Args:
            config: Optional configuration dictionary. Defaults are loaded
                when omitted.
        """
        self.config = dict(config) if config else load_config()
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.tick_count = 0
        self.riders = globalvar.get_value("riders")
        if self.riders is None:
            self.riders = []
            globalvar.set_value("riders", self.riders)
        self.order_manager = OrderManager()
        globalvar.set_value("tick", 0)

    def add_funds(self, amount):
        """Add (or subtract, if negative) money from the system balance."""
        self.funds += int(amount)

    def can_recruit(self):
        """Return True if funds allow hiring and the roster has space."""
        return (self.funds >= int(self.config["hire_threshold"])
                and len(self.riders) < int(self.config["max_riders"]))

    def spawn_rider(self):
        """Create a new idle rider with an auto-incremented id.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def try_recruit(self):
        """Hire riders while funds are at or above the threshold.

        Each hire deducts ``hire_cost`` from the funds.

        Returns:
            List of newly hired Rider objects (possibly empty).
        """
        hired = []
        while self.can_recruit():
            self.funds -= int(self.config["hire_cost"])
            hired.append(self.spawn_rider())
        return hired

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the roster.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != 0:
            return False
        self.riders.remove(rider)
        logger.info("Rider %s removed", rider_id)
        return True

    def check_consistency(self):
        """Verify and repair cross-module state.

        Completed orders are removed from rider lists and duplicate rider
        identifiers are reported.

        Returns:
            List of human-readable issue descriptions.
        """
        issues = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider identifiers detected")
        for rider in self.riders:
            stale = [o for o in rider.orders if o.status == "completed"]
            if stale:
                issues.append(f"rider {rider.rider_id} held completed orders")
                rider.orders = [o for o in rider.orders if o.status != "completed"]
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch")
        for issue in issues:
            logger.warning(issue)
        return issues

    def tick_once(self):
        """Advance the whole simulation by one tick.

        Moves every rider, credits delivery fees, hires riders when funds
        allow, and assigns queued orders.

        Returns:
            Dictionary with keys "tick", "completed" (delivered orders),
            "hired" (new riders) and "assigned" ((order, rider) tuples).
        """
        self.tick_count += 1
        globalvar.set_value("tick", self.tick_count)
        completed = []
        for rider in list(self.riders):
            try:
                completed.extend(rider.move())
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %s failed; recovering", rider.rider_id)
                rider.recover()
        for _ in completed:
            self.add_funds(self.config["delivery_fee"])
        hired = self.try_recruit()
        assigned = self.order_manager.assign_pending()
        self.check_consistency()
        return {
            "tick": self.tick_count,
            "completed": completed,
            "hired": hired,
            "assigned": assigned,
        }

    def save_state(self, path=None):
        """Persist configuration, funds, riders and orders as JSON.

        Args:
            path: Target file path; defaults to ``config["data_file"]``.

        Returns:
            True on success, False if the file could not be written.
        """
        target = path or self.config["data_file"]
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Failed to save state to %s: %s", target, exc)
            return False
        return True


def init_system(config_path=None):
    """Initialize global storage and create the system manager.

    Resets the global variables, loads configuration, and performs the
    first recruitment check.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()  # pylint: disable=protected-access
    config = load_config(config_path)
    system = SystemManager(config)
    system.try_recruit()
    return system
