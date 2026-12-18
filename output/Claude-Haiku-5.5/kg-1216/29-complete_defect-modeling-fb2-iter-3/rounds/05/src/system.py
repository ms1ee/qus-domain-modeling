"""System-level state: funds, rider recruitment, simulation clock and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from config import DEFAULT_CONFIG, load_config
from grid import Grid
from order import OrderManager
from path_planner import configure_default_planner
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns funds, the rider list, the simulation clock and the order manager.

    All mutable state is kept in ``globalvar`` so that every module observes
    the same values.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise system state from a configuration dictionary.

        Args:
            config: System parameters; defaults are used when omitted.
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG if config is None else config)
        globalvar.set_value("config", self.config)
        self.grid = Grid()
        globalvar.set_value("riders", [])
        self.running_state = True
        self.rider_id_counter = 0
        self.simulated_time = 0
        self.funds = int(self.config["initial_funds"])
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """System funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", True))

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running_state", bool(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID issued."""
        return int(globalvar.get_value("rider_id_counter", 0) or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    def create_rider(self) -> Rider:
        """Create a new idle rider with the next unique ID.

        Returns:
            The new ``Rider``.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that holds no orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id and not rider.orders:
                self.riders.remove(rider)
                return True
        return False

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the recruitment threshold.

        Returns:
            The newly recruited rider, or None if funds are below threshold.
        """
        threshold = int(self.config["recruit_threshold"])
        if self.funds < threshold:
            return None
        self.funds = self.funds - int(self.config["recruit_cost"])
        return self.create_rider()

    def tick(self) -> Optional[Rider]:
        """Advance the whole simulation by one tick.

        Every rider moves once, then recruitment is checked.

        Returns:
            A rider recruited during this tick, or None.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation alive on unexpected errors
                logger.exception("Rider #%d failed to move; state preserved", rider.rider_id)
        return self.check_recruitment()

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running_state = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.order_list],
        }

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file; defaults to the configured ``state_file``.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or str(self.config.get("state_file", DEFAULT_CONFIG["state_file"]))
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("System state saved to %s", target)
        return target


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state, load configuration and build the system.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A fully initialised ``SystemManager``.
    """
    globalvar._init()
    config = load_config(config_path)
    configure_default_planner(config)
    return SystemManager(config)
