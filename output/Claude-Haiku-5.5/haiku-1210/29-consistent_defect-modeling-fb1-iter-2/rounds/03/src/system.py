"""System-level state management for the dispatch simulator.

Owns the fund balance, the rider pool, the automatic recruitment rule, the
simulation tick loop, consistency checks and JSON persistence.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import globalvar
from order_model import STATUS_PENDING
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise the global variables to their startup defaults.

    Sets funds to 1000, the rider list to empty, the rider ID counter to 0,
    the running state to True and the simulated tick to 0.
    """
    globalvar._init()
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))


class SystemManager:
    """Facade over the global system state.

    Provides funds management, rider creation and recruitment, the tick
    loop, consistency checks and persistence.
    """

    def __init__(self) -> None:
        """Create the manager, initialising globals if required."""
        if globalvar.get_value("riders") is None:
            init_system()

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds"))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick") or 0)

    @property
    def riders(self) -> list[Rider]:
        """The dynamic rider list."""
        return globalvar.get_value("riders")

    @property
    def config(self) -> dict[str, Any]:
        """Configurable system parameters."""
        return globalvar.get_value("config")

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def create_rider(self) -> Rider:
        """Create a new rider with the next unique ID and add it to the pool.

        Returns:
            The newly created :class:`Rider`.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Rider %d recruited", new_id)
        return rider

    def pending_order_count(self) -> int:
        """Number of orders waiting for a rider."""
        orders = globalvar.get_value("orders") or []
        return sum(1 for o in orders if o.status == STATUS_PENDING)

    def idle_rider_count(self) -> int:
        """Number of riders that can accept an order immediately."""
        return sum(1 for r in self.riders if r.is_idle())

    def should_recruit(self) -> bool:
        """Return True when a new rider should be recruited.

        Recruitment happens when funds are at least the threshold and the
        number of pending orders exceeds the number of idle riders.
        """
        return (
            self.funds >= self.config["recruit_fund_threshold"]
            and self.pending_order_count() > self.idle_rider_count()
        )

    def recruit_if_needed(self) -> Rider | None:
        """Recruit a rider if the recruitment rule is satisfied.

        Returns:
            The new rider, or ``None`` if no recruitment took place.
        """
        if not self.should_recruit():
            return None
        self.funds = self.funds - self.config["recruit_cost"]
        rider = self.create_rider()
        logger.info("Recruitment cost deducted; funds now %d", self.funds)
        return rider

    # ------------------------------------------------------------------ #
    # Simulation control
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        if not self.is_running:
            return
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            rider.move()

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False
        logger.info("System shutting down")

    def check_consistency(self, repair: bool = False) -> list[str]:
        """Verify internal state invariants.

        Args:
            repair: When True, attempt to repair inconsistent riders.

        Returns:
            A list of human-readable issue descriptions (empty if healthy).
        """
        issues: list[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected.")
        if ids and max(ids) > self.rider_id_counter:
            issues.append("Rider ID counter is behind the largest rider ID.")

        rider_ids = set(ids)
        for order in globalvar.get_value("orders") or []:
            if order.is_active and order.rider_id not in rider_ids:
                issues.append(
                    f"Order {order.id} is assigned to unknown rider "
                    f"{order.rider_id}."
                )

        for rider in self.riders:
            if rider.state != STATE_IDLE and rider.active_order_count() == 0:
                issues.append(
                    f"Rider {rider.rider_id} is {rider.state_name} "
                    "without an active order."
                )
                if repair:
                    rider.recover_state()
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        Recognised keys: ``funds``, ``recruit_fund_threshold``,
        ``recruit_cost``. Missing or invalid files are ignored.

        Args:
            path: Path to the JSON file.

        Returns:
            True if the file was read and applied.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read config %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            logger.warning("Config %s must contain a JSON object.", path)
            return False
        for key in ("recruit_fund_threshold", "recruit_cost"):
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                self.config[key] = value
        funds = data.get("funds")
        if isinstance(funds, int) and not isinstance(funds, bool):
            self.funds = funds
        return True

    def to_dict(self) -> dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [
                o.to_dict() for o in (globalvar.get_value("orders") or [])
            ],
            "config": dict(self.config),
        }

    def save_state(self, path: str) -> bool:
        """Persist the system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True if the file was written successfully.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True
