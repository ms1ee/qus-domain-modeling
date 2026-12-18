"""System-level resource management: funds, riders, clock and persistence."""

import json
import logging
import os

import globalvar
from config import load_config, setting
from grid import GridMap
from order import OrderManager
from rider import IDLE, Rider

LOGGER = logging.getLogger("dispatch")


class SystemManager:
    """Owns the simulation state: funds, riders, clock and the order manager.

    Attributes:
        config: Active configuration dictionary.
        funds: Current system funds (may be negative).
        rider_id_counter: Last rider id issued.
        is_running: Main loop control flag.
        current_tick: Current simulated time.
        recruitment_cost: Cost deducted for each recruited rider.
        riders: List of :class:`Rider` objects.
        order_manager: The :class:`OrderManager` owned by this system.
        grid_map: The :class:`GridMap` describing the map.
    """

    def __init__(self, config=None):
        """Create the system state.

        Args:
            config: Optional configuration dictionary. Loaded from disk when omitted.
        """
        self.config = dict(config) if config is not None else load_config()
        globalvar.set_value("config", self.config)
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.recruitment_cost = int(self.config["rider_recruitment_cost"])
        self.riders = []
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("current_tick", self.current_tick)
        self.order_manager = OrderManager(self)
        self.grid_map = GridMap()

    def can_recruit(self):
        """Return True when a new rider may be recruited now."""
        return (len(self.riders) < int(setting("max_riders"))
                and self.funds >= self.recruitment_cost)

    def recruit_rider(self):
        """Recruit a new rider if capacity and funds allow.

        Returns:
            The new :class:`Rider`, or ``None`` when recruitment is not possible.
        """
        if not self.can_recruit():
            LOGGER.info("Recruitment not possible (riders=%d, funds=%d)",
                        len(self.riders), self.funds)
            return None
        self.rider_id_counter += 1
        self.funds -= self.recruitment_cost
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %d", rider.rider_id)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != IDLE:
            return False
        self.riders.remove(rider)
        return True

    def get_rider(self, rider_id):
        """Return the rider with the given id, or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders that are idle and have no orders."""
        return [r for r in self.riders if r.state == IDLE and not r.orders]

    def tick(self):
        """Advance the simulation by one unit of time."""
        if not self.is_running:
            return
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        self.funds -= int(setting("operating_cost_per_rider_per_tick")) * len(self.riders)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Recover the rider instead of stopping the simulation.
                LOGGER.exception("Error moving rider %d; resetting it.", rider.rider_id)
                rider.reset_to_idle()

    def check_consistency(self):
        """Verify and repair system state.

        Returns:
            List of human-readable descriptions of issues found and repaired.
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} active without orders; reset")
                rider.reset_to_idle()
            completed = [o for o in rider.orders if o.is_completed()]
            if completed:
                issues.append(f"rider {rider.rider_id} held {len(completed)} completed order(s)")
                rider.orders = [o for o in rider.orders if not o.is_completed()]
        return issues

    def recover(self):
        """Run consistency checks and log any repairs.

        Returns:
            List of issues found and repaired.
        """
        issues = self.check_consistency()
        for issue in issues:
            LOGGER.warning("Recovered: %s", issue)
        return issues

    def shutdown(self):
        """Stop the main loop."""
        self.is_running = False

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path=None):
        """Persist the system snapshot as JSON.

        Args:
            path: Destination file. Defaults to the configured ``state_file``.

        Returns:
            The path written, or ``None`` if writing failed.
        """
        path = path or setting("state_file")
        temp_path = path + ".tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
            os.replace(temp_path, path)
        except OSError as exc:
            LOGGER.error("Could not save state to %s: %s", path, exc)
            return None
        return path


def init_system():
    """Initialise global variables and create the system manager.

    Returns:
        A ready-to-use :class:`SystemManager`.
    """
    globalvar._init()
    manager = SystemManager()
    LOGGER.info("System initialised with funds=%d", manager.funds)
    return manager
