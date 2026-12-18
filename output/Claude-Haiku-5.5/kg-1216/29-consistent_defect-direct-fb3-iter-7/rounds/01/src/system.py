"""System initialisation, funds, rider recruitment, ticking and persistence."""

import json
import logging
import os

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500


def init_system() -> None:
    """Initialise all global system parameters.

    Sets funds to 1000, an empty rider list, the rider id counter to 0,
    the running flag to True and the simulation clock to 0.
    """
    globalvar._init()
    logger.info("System initialised with funds=%s", INITIAL_FUNDS)


class SystemManager:
    """Core manager for funds, riders and simulation state."""

    def __init__(self) -> None:
        """Create the manager, initialising globals if necessary."""
        if globalvar.get_value("riders") is None:
            init_system()
        self.recruit_threshold = RECRUIT_THRESHOLD
        self.recruit_cost = RECRUIT_COST

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    def _set_funds(self, value: int) -> None:
        """Store a new fund balance."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> list:
        """List of all riders."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> list:
        """List of all orders."""
        return globalvar.get_value("orders")

    @property
    def sim_time(self) -> int:
        """Current simulation tick."""
        return globalvar.get_value("sim_time", 0)

    def idle_riders(self) -> list:
        """Return riders whose state is idle (0)."""
        return [rider for rider in self.riders if rider.state == 0]

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id``, or None if not found."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------ #
    # Rider CRUD and recruitment
    # ------------------------------------------------------------------ #
    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented id on a road.

        Returns:
            The newly created ``Rider``.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Created rider #%s", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no active orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.active_order_count() > 0:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider #%s", rider_id)
        return True

    def recruit_if_needed(self, pending_count: int) -> list:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            List of riders created during this call.
        """
        created = []
        while (self.funds >= self.recruit_threshold
               and pending_count > len(self.idle_riders())):
            created.append(self.create_rider())
            self._set_funds(self.funds - self.recruit_cost)
        return created

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time and move all riders."""
        globalvar.set_value("sim_time", self.sim_time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation running
                logger.exception("Rider #%s failed to move", rider.rider_id)

    def check_consistency(self) -> list:
        """Check the internal state for inconsistencies.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"Duplicate rider id #{rider.rider_id}")
            seen.add(rider.rider_id)
            active = rider.active_order_count()
            if rider.state == 0 and active:
                issues.append(f"Rider #{rider.rider_id} is idle but has {active} active order(s)")
            if rider.state != 0 and active == 0:
                issues.append(f"Rider #{rider.rider_id} is busy but has no active order")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"Rider #{rider.rider_id} is outside the map")
            for order in rider.orders:
                if order.status != "completed" and order.rider_id != rider.rider_id:
                    issues.append(f"Order #{order.id} is held by rider #{rider.rider_id} "
                                  f"but records rider #{order.rider_id}")
        for order in self.orders:
            if order.status in ("assigned", "picking_up", "delivering"):
                owner = self.find_rider(order.rider_id)
                if owner is None or order not in owner.orders:
                    issues.append(f"Order #{order.id} is {order.status} but not held by a rider")
        return issues

    def repair_state(self) -> None:
        """Repair rider and order states so they match each other."""
        for rider in self.riders:
            active = rider.current_order()
            if active is None:
                rider.state = 0
                rider.special_case = False
                continue
            if active.status == "assigned":
                active.status = "picking_up"
            if rider.state == 0:
                rider.state = 1
            if rider.state == 2:
                active.status = "delivering"
            elif active.status == "delivering":
                rider.state = 2
            else:
                rider.state = 1
        for order in self.orders:
            if order.status in ("assigned", "picking_up", "delivering"):
                owner = self.find_rider(order.rider_id)
                if owner is None or order not in owner.orders:
                    order.status = "pending"
                    order.rider_id = None
        logger.warning("Repaired system state")

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def snapshot(self) -> dict:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "config": {
                "recruit_threshold": self.recruit_threshold,
                "recruit_cost": self.recruit_cost,
            },
            "funds": self.funds,
            "sim_time": self.sim_time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }

    def save_state(self, path: str) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path

    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file if present.

        Supported keys: ``recruit_threshold``, ``recruit_cost``.

        Args:
            path: Configuration file path.

        Returns:
            True if a configuration was loaded, False otherwise.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            self.recruit_threshold = int(data.get("recruit_threshold", self.recruit_threshold))
            self.recruit_cost = int(data.get("recruit_cost", self.recruit_cost))
            logger.info("Configuration loaded from %s", path)
            return True
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            logger.warning("Could not load configuration %s: %s", path, exc)
            return False
