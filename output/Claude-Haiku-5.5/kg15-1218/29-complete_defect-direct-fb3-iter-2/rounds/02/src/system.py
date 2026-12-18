"""System manager: funds, rider recruitment, tick loop and persistence."""

import copy
import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order_model import ORDER_STATUS_COMPLETED, ORDER_STATUS_PENDING
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 100,
}


def init_system() -> None:
    """Initialise the global system state with default parameters.

    Sets funds, rider ID counter, running flag, tick counter, empty rider and
    order lists and the default configuration. Rider recruitment is performed
    by :meth:`SystemManager.recruit_if_needed`, which the application calls
    after any configuration file has been loaded.
    """
    globalvar._init()
    globalvar.set_value("config", copy.deepcopy(DEFAULT_CONFIG))
    globalvar.set_value("funds", DEFAULT_CONFIG["initial_funds"])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    logger.info("system initialised with funds=%s", DEFAULT_CONFIG["initial_funds"])


class SystemManager:
    """Facade over the global system state.

    Responsible for funds, rider CRUD and recruitment, the simulation tick,
    consistency checks and JSON persistence.
    """

    # ------------------------------------------------------------------
    # Configuration and funds
    # ------------------------------------------------------------------
    @staticmethod
    def config(key: str) -> Any:
        """Return a configuration parameter by name."""
        return globalvar.get_value("config", DEFAULT_CONFIG)[key]

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` (may be negative) to the fund balance.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    @staticmethod
    def get_riders() -> List[Rider]:
        """Return a shallow copy of the rider list."""
        return list(globalvar.get_value("riders", []) or [])

    @staticmethod
    def get_rider(rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in globalvar.get_value("riders", []) or []:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self) -> Rider:
        """Create a new idle rider with a unique, auto-incremented ID.

        Returns:
            The newly created rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=self.config("rider_speed"))
        globalvar.get_value("riders").append(rider)
        logger.info("recruited rider=%s", counter)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``recruit_cost`` from the fund balance.

        Returns:
            List of newly created riders (empty if none were added).
        """
        threshold = self.config("recruit_threshold")
        cost = self.config("recruit_cost")
        added: List[Rider] = []
        while self.funds >= threshold:
            added.append(self.create_rider())
            if cost <= 0:
                break
            self.add_funds(-cost)
        return added

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        riders = globalvar.get_value("riders", [])
        for rider in riders:
            if rider.rider_id == rider_id:
                if rider.state != STATE_IDLE or rider.orders:
                    logger.warning("rider=%s is busy and cannot be removed", rider_id)
                    return False
                riders.remove(rider)
                logger.info("removed rider=%s", rider_id)
                return True
        return False

    # ------------------------------------------------------------------
    # Simulation control
    # ------------------------------------------------------------------
    @staticmethod
    def current_tick() -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def advance_tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        A rider that raises an unexpected error is reset to idle so the rest
        of the simulation keeps running (error recovery).

        Returns:
            The new tick value.
        """
        tick = self.current_tick() + 1
        globalvar.set_value("tick", tick)
        for rider in self.get_riders():
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery must not stop the loop
                logger.exception("rider=%s failed during tick %s", rider.rider_id, tick)
                rider.reset_to_idle()
        return tick

    def is_running(self) -> bool:
        """Return the system running flag."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent state.

        Repairs performed:
            * riders in a non-idle state without orders are reset to idle;
            * completed orders still listed on a rider are removed;
            * orders whose rider no longer exists become pending again.

        Returns:
            Human-readable descriptions of the issues found.
        """
        issues: List[str] = []
        riders = self.get_riders()
        rider_ids = {r.rider_id for r in riders}

        seen = set()
        for rider in riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)

            completed = [o for o in rider.orders if o.status == ORDER_STATUS_COMPLETED]
            if completed:
                rider.orders = [o for o in rider.orders if o.status != ORDER_STATUS_COMPLETED]
                issues.append(f"rider {rider.rider_id}: removed completed orders")

            if rider.state != STATE_IDLE and not rider.orders:
                rider.reset_to_idle()
                issues.append(f"rider {rider.rider_id}: reset to idle without orders")

        for order in globalvar.get_value("orders", []) or []:
            if order.status not in (ORDER_STATUS_COMPLETED, ORDER_STATUS_PENDING):
                if order.rider_id not in rider_ids:
                    order.status = ORDER_STATUS_PENDING
                    order.rider_id = None
                    issues.append(f"order {order.id}: rider missing, reset to pending")

        if not isinstance(globalvar.get_value("funds", 0), int):
            globalvar.set_value("funds", int(globalvar.get_value("funds", 0)))
            issues.append("funds coerced to integer")

        for issue in issues:
            logger.warning("consistency: %s", issue)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write configuration, funds, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": globalvar.get_value("config", {}),
            "funds": self.funds,
            "tick": self.current_tick(),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.get_riders()],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders", []) or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)

    def load_config(self, path: str) -> Dict[str, Any]:
        """Load system parameters from a JSON configuration file.

        The file may either be a flat mapping of parameter names or a
        document with a ``config`` key. Every value is validated before any
        change is applied, so a bad file leaves the configuration untouched.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            The configuration after applying the file.

        Raises:
            ValueError: If the file content is malformed or invalid.
            OSError: If the file cannot be read.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        params = data.get("config", data)
        if not isinstance(params, dict):
            raise ValueError("'config' must be a JSON object")

        updated = dict(globalvar.get_value("config", copy.deepcopy(DEFAULT_CONFIG)))
        for key, value in params.items():
            if key not in DEFAULT_CONFIG:
                logger.warning("ignoring unknown config key %s", key)
                continue
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"config '{key}' must be an integer")
            if value < 0:
                raise ValueError(f"config '{key}' must not be negative")
            updated[key] = value

        if updated["rider_speed"] <= 0:
            raise ValueError("config 'rider_speed' must be positive")
        if updated["recruit_cost"] <= 0:
            raise ValueError("config 'recruit_cost' must be positive")

        globalvar.set_value("config", updated)
        logger.info("configuration loaded from %s", path)
        return updated
