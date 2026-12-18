"""System-level orchestration: funds, rider recruitment, ticks and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from globalvar import get_config, get_value, set_value
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from rider import Rider

LOGGER = logging.getLogger(__name__)


class NoRiderAvailableError(RuntimeError):
    """Raised when an order cannot be assigned because no rider can be hired."""


class SystemManager:
    """Core manager for funds, riders, simulated time and orders.

    Shared state (funds, riders, tick, rider ID counter, running flag) is kept
    in the ``globalvar`` store so that all modules observe the same values.
    """

    def __init__(self) -> None:
        """Create the manager with an empty order registry."""
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    @property
    def current_tick(self) -> int:
        """Simulated time in ticks."""
        return int(get_value("current_tick") or 0)

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running"))

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        set_value("is_running", False)

    def create_rider(self) -> Rider:
        """Create a new idle rider with a unique ID and add it to the list.

        Returns:
            The newly created rider.
        """
        counter = int(get_value("rider_id_counter") or 0) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %d", counter)
        return rider

    def recruit_riders(self) -> List[Rider]:
        """Hire riders while funds allow, paying the rider cost for each.

        Returns:
            List of riders created by this call.
        """
        created: List[Rider] = []
        cost = int(get_config("rider_cost", 300))
        max_riders = int(get_config("max_riders", 20))
        while self.funds >= cost and len(self.riders) < max_riders:
            self.funds = self.funds - cost
            created.append(self.create_rider())
        return created

    def submit_order(self, res_pos, cus_pos) -> Tuple[Order, Rider, bool]:
        """Create an order and assign it to the best available rider.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            Tuple ``(order, rider, new_rider_added)``.

        Raises:
            ValueError: If the coordinates are invalid.
            NoRiderAvailableError: If no rider exists and none can be hired.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        try:
            new_riders = self.recruit_riders()
            rider = find_best_rider_for_order(order)
            if rider is None:
                raise NoRiderAvailableError(
                    f"no rider available and funds {self.funds} are below the "
                    f"hiring cost {get_config('rider_cost', 300)}"
                )
        except Exception:
            self.order_manager.remove(order)
            raise
        self.order_manager.assign(order, rider)
        return order, rider, bool(new_riders)

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments the clock, moves every rider and recruits riders if funds
        reached the hiring threshold.
        """
        set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the rest of the fleet running
                LOGGER.exception("Rider %d failed to move", rider.rider_id)
        self.recruit_riders()

    def run_until_idle(self, max_ticks: int = 1000) -> int:
        """Advance time until every rider has no pending orders.

        Args:
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks simulated.
        """
        ticks = 0
        while ticks < max_ticks and any(r.orders for r in self.riders):
            self.tick()
            ticks += 1
        return ticks

    def status_snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of the system state.

        Returns:
            Dictionary with tick, funds, rider count, active order count and
            per-rider details.
        """
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_count": len(self.riders),
            "active_orders": len(self.order_manager.active_orders()),
            "riders": [r.to_dict() for r in self.riders],
        }

    def save_state(self, path: str) -> None:
        """Persist configuration, funds, riders and orders as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": get_config_dict(),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": get_value("rider_id_counter"),
            "riders": [dict(r.to_dict(), log=r.log) for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        LOGGER.info("State saved to %s", path)


def get_config_dict() -> Dict[str, Any]:
    """Return a copy of the current configuration dictionary."""
    return dict(get_value("config") or {})


def _load_config_file(path: str) -> None:
    """Merge a JSON configuration file into the global configuration.

    Unknown keys are kept; invalid files are logged and ignored so that the
    system can still start with default parameters.

    Args:
        path: Path to the JSON configuration file.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Could not load configuration %s: %s", path, exc)
        return
    if not isinstance(data, dict):
        LOGGER.error("Configuration file %s must contain a JSON object", path)
        return
    config = get_value("config")
    for key, value in data.items():
        if isinstance(value, int) and not isinstance(value, bool):
            config[key] = value
        else:
            LOGGER.warning("Ignoring non-integer configuration key %s", key)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and create the system manager.

    Resets the global store, optionally loads a JSON configuration file,
    sets the initial funds, empties the rider list, sets the rider ID
    counter to 0, sets the running flag and tick, and runs the automatic
    recruitment check.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    if config_path:
        _load_config_file(config_path)
    set_value("riders", [])
    set_value("funds", int(get_config("initial_funds", 300)))
    set_value("rider_id_counter", 0)
    set_value("is_running", True)
    set_value("current_tick", 0)
    manager = SystemManager()
    manager.recruit_riders()
    LOGGER.info("System initialised with %d rider(s)", len(manager.riders))
    return manager
