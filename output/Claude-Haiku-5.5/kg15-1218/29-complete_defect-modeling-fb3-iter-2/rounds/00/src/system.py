"""System orchestration: funds, rider recruitment, simulated clock and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from path_planner import Grid, PathPlanner
from order_model import CELL_SIZE, GRID_CELLS
from rider import Rider

logger = logging.getLogger(__name__)

CONFIG_KEYS = ("rider_speed", "recruit_threshold", "recruit_cost", "delivery_fee")
DEFAULT_STATE_PATH = "dispatch_state.json"


class SystemManager:
    """Owns the global system state and drives the simulation clock.

    Attributes:
        grid: The 8x8 map grid.
        planner: Path planner bound to the grid.
        order_manager: Order creation and assignment service.
    """

    def __init__(self) -> None:
        """Create the manager on top of the already-initialised global store."""
        self.grid = Grid(GRID_CELLS, GRID_CELLS, CELL_SIZE)
        self.planner = PathPlanner(self.grid)
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ #
    # Global state accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """System funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @property
    def running_state(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def current_time(self) -> int:
        """Simulated tick counter."""
        return int(globalvar.get_value("current_time", 0))

    @current_time.setter
    def current_time(self, value: int) -> None:
        globalvar.set_value("current_time", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders")

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def create_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID.

        Returns:
            The created rider.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Rider %d recruited", new_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the system.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider %d removed", rider_id)
        return True

    def recruit_if_possible(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the recruitment threshold.

        The recruitment cost is deducted from funds, so a new rider needs
        the threshold to be reached again.

        Returns:
            The new rider, or None if funds are below the threshold.
        """
        threshold = int(globalvar.get_value("recruit_threshold", 300))
        cost = int(globalvar.get_value("recruit_cost", 300))
        if self.funds >= threshold:
            self.funds = self.funds - cost
            return self.create_rider()
        return None

    # ------------------------------------------------------------------ #
    # Simulation clock
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Every rider moves once. Riders that raise an error are recovered
        individually so one faulty rider cannot stop the system. Afterwards,
        any inconsistent riders are repaired and recruitment is checked.
        """
        self.current_time = self.current_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation alive
                logger.exception("Rider %d failed during tick", rider.rider_id)
                rider.recover()
        for rider in self.riders:
            if not rider.is_consistent():
                logger.warning("Inconsistent state for rider %d; repairing", rider.rider_id)
                rider.recover()
        self.recruit_if_possible()

    def check_consistency(self) -> List[str]:
        """Return a list of human readable consistency problems (empty if none)."""
        problems: List[str] = []
        known_ids = {rider.rider_id for rider in self.riders}
        for rider in self.riders:
            if not rider.is_consistent():
                problems.append(f"rider {rider.rider_id} is in an inconsistent state")
        for order in self.order_manager.active_orders():
            if order.rider_id is not None and order.rider_id not in known_ids:
                problems.append(f"order {order.id} references unknown rider {order.rider_id}")
        return problems

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        Recognised keys: ``initial_funds``, ``rider_speed``,
        ``recruit_threshold``, ``recruit_cost``, ``delivery_fee``.

        Args:
            path: Path to the JSON file.

        Returns:
            True if the file was read, False if it is missing or invalid.
        """
        if not os.path.exists(path):
            logger.info("No configuration file at %s; using defaults", path)
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read configuration %s: %s", path, exc)
            return False
        if "initial_funds" in data:
            self.funds = int(data["initial_funds"])
        for key in CONFIG_KEYS:
            if key in data:
                globalvar.set_value(key, int(data[key]))
        return True

    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "parameters": {
                "rider_speed": globalvar.get_value("rider_speed"),
                "recruit_threshold": globalvar.get_value("recruit_threshold"),
                "recruit_cost": globalvar.get_value("recruit_cost"),
                "delivery_fee": globalvar.get_value("delivery_fee"),
            },
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_time": self.current_time,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.all_orders()],
        }

    def save_state(self, path: str = DEFAULT_STATE_PATH) -> None:
        """Write the system state to a JSON file atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("System state saved to %s", path)


def init_system() -> SystemManager:
    """Initialise global state and return a ready :class:`SystemManager`.

    The rider list starts empty, the rider ID counter is 0, the running flag
    is True and the simulated clock starts at 0.

    Returns:
        A new system manager.
    """
    globalvar._init()
    return SystemManager()
