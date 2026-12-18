"""System management: funds, rider pool, recruitment, clock and persistence."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from constants import (
    DEFAULT_CONFIG,
    MAP_SIZE,
    ORDER_COMPLETED,
    ORDER_PENDING,
    STATE_IDLE,
    STATE_NAMES,
)
from globalvar import _init, get_value, set_value
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.system")


@dataclass
class SubmitResult:
    """Outcome of submitting a new order.

    Attributes:
        order: The created order.
        rider: Rider the order was assigned to, or None if still pending.
        new_rider_ids: IDs of riders recruited while handling the order.
    """

    order: Order
    rider: Rider | None
    new_rider_ids: list[int] = field(default_factory=list)

    @property
    def new_rider_added(self) -> bool:
        """Return True if at least one rider was recruited."""
        return bool(self.new_rider_ids)


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Attributes:
        orders: The OrderManager handling orders for this session.
    """

    def __init__(self) -> None:
        """Create the system manager with an empty order manager."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    def _cfg(self, key: str) -> Any:
        """Return a configuration value."""
        config = get_value("config", DEFAULT_CONFIG)
        return config[key]

    @property
    def funds(self) -> int:
        """Return the current system fund balance."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        """Set the system fund balance."""
        set_value("funds", int(value))

    @property
    def riders(self) -> list[Rider]:
        """Return the live rider list."""
        return get_value("riders")

    @property
    def running(self) -> bool:
        """Return the main-loop running flag."""
        return bool(get_value("running", False))

    @running.setter
    def running(self, value: bool) -> None:
        """Set the main-loop running flag."""
        set_value("running", bool(value))

    @property
    def time(self) -> int:
        """Return the current simulated tick."""
        return int(get_value("time", 0))

    # ------------------------------------------------------------------
    # Riders and recruitment
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Issue the next unique rider ID.

        Returns:
            The newly issued ID.
        """
        rider_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", rider_id)
        return rider_id

    def idle_riders(self) -> list[Rider]:
        """Return riders that are idle and have no orders."""
        return [rider for rider in self.riders if rider.is_idle()]

    def create_rider(self) -> Rider:
        """Create a rider with a fresh ID and add it to the rider list.

        Returns:
            The new rider.
        """
        rider = Rider(self.next_rider_id(), speed=int(self._cfg("rider_speed")))
        self.riders.append(rider)
        logger.info("Recruited rider #%d", rider.rider_id)
        return rider

    def recruit_if_needed(self) -> list[Rider]:
        """Recruit riders while pending orders exceed idle riders and funds allow.

        Each recruit costs the configured recruitment fee.

        Returns:
            Riders recruited by this call.
        """
        recruited: list[Rider] = []
        min_funds = int(self._cfg("recruit_min_funds"))
        cost = int(self._cfg("recruit_cost"))
        while (
            self.funds >= min_funds
            and self.orders.pending_count() > len(self.idle_riders())
        ):
            self.funds -= cost
            recruited.append(self.create_rider())
        return recruited

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos) -> SubmitResult:
        """Create an order, recruit if needed and assign it immediately.

        Args:
            res_pos: Restaurant raw ``(x, y)``.
            cus_pos: Customer raw ``(x, y)``.

        Returns:
            A SubmitResult describing the order, its rider and recruits.
        """
        order = self.orders.create_order(res_pos, cus_pos)
        self.orders.enqueue(order)
        recruited = self.recruit_if_needed()
        assigned = self.orders.assign_pending()
        rider = None
        for assigned_order, assigned_rider in assigned:
            if assigned_order is order:
                rider = assigned_rider
                break
        return SubmitResult(
            order=order,
            rider=rider,
            new_rider_ids=[r.rider_id for r in recruited],
        )

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self, steps: int = 1) -> list[dict[str, Any]]:
        """Advance the simulation by one or more ticks.

        Each tick increments the clock, moves every rider, credits delivery
        fees, recruits riders when required and assigns pending orders.
        Exceptions raised by a single rider are logged and recovered so the
        rest of the system keeps running.

        Args:
            steps: Number of ticks to simulate (must be at least 1).

        Returns:
            Log entries generated during the simulated ticks.

        Raises:
            ValueError: If steps is less than 1.
        """
        if steps < 1:
            raise ValueError("steps must be at least 1")
        events: list[dict[str, Any]] = []
        fee = int(self._cfg("delivery_fee"))
        for _ in range(steps):
            set_value("time", self.time + 1)
            for rider in list(self.riders):
                try:
                    entries = rider.move()
                except Exception:  # noqa: BLE001 - recovery path
                    logger.exception(
                        "Rider #%d failed during tick; recovering", rider.rider_id
                    )
                    rider.recover()
                    continue
                for entry in entries:
                    events.append(entry)
                    if entry["event"] == "delivered_to_customer":
                        self.funds += fee
            self.recruit_if_needed()
            self.orders.assign_pending()
        return events

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> list[str]:
        """Verify internal invariants of riders, orders and funds.

        Returns:
            A list of problem descriptions; empty when the state is consistent.
        """
        problems: list[str] = []
        if not isinstance(self.funds, int):
            problems.append("funds is not an integer")

        seen_riders: set[int] = set()
        seen_orders: set[int] = set()
        max_id = 0
        for rider in self.riders:
            if rider.rider_id in seen_riders:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_riders.add(rider.rider_id)
            max_id = max(max_id, rider.rider_id)
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                problems.append(f"rider #{rider.rider_id} outside map")
            if rider.state not in STATE_NAMES:
                problems.append(f"rider #{rider.rider_id} has invalid state")
            if rider.speed <= 0:
                problems.append(f"rider #{rider.rider_id} has non-positive speed")
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(
                    f"rider #{rider.rider_id} is {rider.state_name} with no orders"
                )
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order #{order.id} not linked to rider #{rider.rider_id}"
                    )
                if order.status == ORDER_COMPLETED:
                    problems.append(f"completed order #{order.id} still assigned")
                if order.id in seen_orders:
                    problems.append(f"order #{order.id} assigned twice")
                seen_orders.add(order.id)

        if max_id > int(get_value("rider_id_counter", 0)):
            problems.append("rider id counter behind issued riders")

        for order in self.orders.pending:
            if order.status != ORDER_PENDING:
                problems.append(f"pending order #{order.id} has status {order.status}")
        return problems

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "config": get_value("config", DEFAULT_CONFIG),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "orders": [order.id for order in rider.orders],
                    "completed_orders": rider.completed_orders,
                    "distance_traveled": rider.distance_traveled,
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in self.orders.history],
        }
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)

    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON configuration file.

        Recognised keys: initial_funds, recruit_min_funds, recruit_cost,
        delivery_fee and rider_speed. Unknown keys are ignored with a warning.

        Args:
            path: Path to the JSON configuration file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the content is malformed or a value is invalid.
        """
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration must be a JSON object")
        config = dict(get_value("config", DEFAULT_CONFIG))
        for key, value in data.items():
            if key not in DEFAULT_CONFIG:
                logger.warning("Ignoring unknown configuration key %s", key)
                continue
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"configuration '{key}' must be a non-negative integer")
            config[key] = value
        if config["rider_speed"] <= 0:
            raise ValueError("configuration 'rider_speed' must be positive")
        set_value("config", config)
        if "initial_funds" in data:
            self.funds = config["initial_funds"]
        logger.info("Configuration loaded from %s", path)


def init_system() -> SystemManager:
    """Initialise global state and return a ready SystemManager.

    Resets the global store, sets funds to 1000, an empty rider list, the
    rider ID counter to 0, the running flag to True and the clock to 0.

    Returns:
        A new SystemManager instance.
    """
    _init()
    set_value("config", dict(DEFAULT_CONFIG))
    set_value("funds", DEFAULT_CONFIG["initial_funds"])
    logger.info("System initialised")
    return SystemManager()
