"""System initialisation, funds management, rider recruitment and clock."""

import copy
import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import DEFAULT_SPEED, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_speed": DEFAULT_SPEED,
}


def init_system() -> None:
    """Initialise all global variables to their startup defaults.

    Sets the rider list to empty, the rider ID counter to 0, the running
    state to True, the funds to 0 and the simulated tick to 0.
    """
    globalvar._init()
    globalvar.set_value("config", copy.deepcopy(DEFAULT_CONFIG))
    logger.info("System initialised")


def load_config(path: str) -> bool:
    """Load system parameters from a JSON configuration file.

    The file may either be a flat object of parameters or an object with a
    ``parameters`` key. Unknown or invalid entries are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        True if the file was read successfully, otherwise False.
    """
    if not os.path.isfile(path):
        logger.info("No configuration file at %s; using defaults", path)
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return False

    params = data.get("parameters", data) if isinstance(data, dict) else {}
    config = globalvar.get_value("config")
    for key, value in params.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key %r", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            logger.warning("Ignoring invalid value for %r: %r", key, value)
            continue
        if key == "rider_speed" and value <= 0:
            logger.warning("rider_speed must be positive")
            continue
        config[key] = value
    return True


class SystemManager:
    """Manages funds, rider resources, the simulation clock and persistence.

    All state lives in the ``globalvar`` store, so the manager is a thin,
    stateless facade over that store.
    """

    # ------------------------------------------------------------------
    # Configuration and funds
    # ------------------------------------------------------------------
    def config_value(self, key: str) -> Any:
        """Return a configuration parameter, falling back to the default.

        Args:
            key: Parameter name.

        Returns:
            The configured value.
        """
        return globalvar.get_value("config", {}).get(key, DEFAULT_CONFIG[key])

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the fund balance.

        Args:
            amount: Amount to add.

        Returns:
            The new balance.
        """
        new_balance = self.funds + int(amount)
        globalvar.set_value("funds", new_balance)
        return new_balance

    # ------------------------------------------------------------------
    # Rider resources (CRUD)
    # ------------------------------------------------------------------
    def riders(self) -> List[Rider]:
        """Return the live rider list."""
        return globalvar.get_value("riders", [])

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Find a rider by ID.

        Args:
            rider_id: Rider identifier.

        Returns:
            The matching Rider or None.
        """
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new idle rider with a unique ID and register it.

        Returns:
            The newly created Rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self.config_value("rider_speed"))
        self.riders().append(rider)
        logger.info("Recruited rider %s", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders().remove(rider)
        return True

    def try_recruit(self) -> Optional[Rider]:
        """Recruit a rider when funds reach the recruitment threshold.

        When recruited, the recruitment cost is deducted from the funds.

        Returns:
            The new Rider, or None if funds are below the threshold.
        """
        if self.funds >= self.config_value("recruit_threshold"):
            self.add_funds(-self.config_value("recruit_cost"))
            return self.create_rider()
        return None

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments the clock, moves every rider (with conflict avoidance),
        recruits if orders are waiting and funds allow, and attempts to
        assign pending orders.
        """
        from order import OrderManager  # local import avoids circular import

        globalvar.set_value("tick", globalvar.get_value("tick", 0) + 1)
        riders = self.riders()
        for rider in list(riders):
            others = {other.pos for other in riders if other is not rider}
            try:
                rider.move(others)
            except Exception:  # error recovery: keep the simulation running
                logger.exception("Rider %s failed during move", rider.rider_id)
                rider.recover()

        pending = globalvar.get_value("pending_orders", [])
        if pending:
            self.try_recruit()
            OrderManager().process_pending()

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def is_running(self) -> bool:
        """Return the running state of the main loop."""
        return bool(globalvar.get_value("running", False))

    def snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of the current system state.

        Returns:
            Dictionary with tick, funds, rider count, pending count and riders.
        """
        return {
            "tick": globalvar.get_value("tick", 0),
            "funds": self.funds,
            "rider_count": len(self.riders()),
            "pending_orders": len(globalvar.get_value("pending_orders", [])),
            "riders": [rider.to_dict() for rider in self.riders()],
        }

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": globalvar.get_value("config", {}),
            "funds": self.funds,
            "tick": globalvar.get_value("tick", 0),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders()],
            "pending_orders": [order.id for order in globalvar.get_value("pending_orders", [])],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
