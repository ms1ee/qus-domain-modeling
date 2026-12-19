"""System-level management: funds, rider recruitment, clock and persistence."""

import json
import logging
import os

import globalvar
from config import SETTINGS, STATE_FILE
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.system")


def init_system():
    """Initialize global variables and run the startup rider recruitment.

    Returns:
        None
    """
    globalvar._init()
    globalvar.set_value("funds", SETTINGS["initial_funds"])
    globalvar.set_value("time", 0)
    globalvar.set_value("running", True)
    manager = SystemManager()
    added = manager.recruit_if_needed()
    logger.info("System initialized with %d rider(s)", len(added))


class SystemManager:
    """Core manager for funds, riders, simulation clock and persistence."""

    # ------------------------------------------------------------------ state
    @property
    def funds(self):
        """int: Current system funds."""
        return globalvar.get_value("funds", 0)

    @property
    def time(self):
        """int: Current simulated tick."""
        return globalvar.get_value("time", 0)

    @property
    def running(self):
        """bool: Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    @property
    def riders(self):
        """list[Rider]: The dynamic rider list stored in globals."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def stop(self):
        """Signal the main loop to terminate.

        Returns:
            None
        """
        globalvar.set_value("running", False)

    def add_funds(self, amount):
        """Add (or subtract when negative) an amount from system funds.

        Args:
            amount: Integer amount to add.

        Returns:
            int: The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    # ---------------------------------------------------------------- riders
    def create_rider(self):
        """Create a new rider with an auto-incremented unique ID.

        Returns:
            Rider: The newly created rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %d recruited", counter)
        return rider

    def recruit_if_needed(self):
        """Recruit riders while funds are at or above the recruit threshold.

        Returns:
            list[int]: IDs of riders recruited during this call (may be empty).
        """
        added = []
        while self.funds >= SETTINGS["recruit_threshold"]:
            self.add_funds(-SETTINGS["recruit_cost"])
            rider = self.create_rider()
            added.append(rider.rider_id)
        return added

    def get_rider(self, rider_id):
        """Look up a rider by ID.

        Args:
            rider_id: Rider identifier.

        Returns:
            Rider or None: The matching rider, if any.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove a rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            bool: True when a rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            return False
        self.riders.remove(rider)
        logger.info("Rider %d removed", rider_id)
        return True

    # ----------------------------------------------------------- simulation
    def tick(self):
        """Advance the simulation by one tick and move every rider.

        Returns:
            None
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            rider.move()

    def run_order(self, order, rider):
        """Run ticks until the given order is completed.

        Args:
            order: The Order being delivered.
            rider: The Rider assigned to the order.

        Returns:
            dict: Keys ``route`` (list of (x, y) positions per tick, starting
            at the spawn position), ``ticks`` (elapsed ticks), ``start_time``
            and ``rider_id``.

        Raises:
            RuntimeError: If the order does not complete within the tick limit.
        """
        start_time = self.time
        route = [(rider.x, rider.y)]
        ticks = 0
        while order.status != "completed":
            if ticks >= SETTINGS["max_route_ticks"]:
                raise RuntimeError(
                    f"Order {order.id} not completed within "
                    f"{SETTINGS['max_route_ticks']} ticks"
                )
            self.tick()
            ticks += 1
            route.append((rider.x, rider.y))
        return {
            "route": route,
            "ticks": ticks,
            "start_time": start_time,
            "rider_id": rider.rider_id,
        }

    def check_consistency(self):
        """Verify and repair rider/order state consistency.

        Returns:
            list[str]: Human-readable descriptions of repairs applied.
        """
        issues = []
        for rider in self.riders:
            for message in rider.repair():
                issues.append(f"Rider {rider.rider_id}: {message}")
        for message in issues:
            logger.warning("Consistency repair - %s", message)
        return issues

    # ---------------------------------------------------------- persistence
    def to_dict(self):
        """Serialize system state to a JSON-compatible dictionary.

        Returns:
            dict: Snapshot containing configuration, funds, riders and orders.
        """
        return {
            "time": self.time,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "config": dict(SETTINGS),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "order_ids": [order.id for order in rider.orders],
                    "special_case": rider.special_case,
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path=STATE_FILE):
        """Write the system state to a JSON file atomically.

        Args:
            path: Destination file path.

        Returns:
            str: The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.to_dict()
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path
