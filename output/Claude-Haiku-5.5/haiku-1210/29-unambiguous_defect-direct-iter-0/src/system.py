"""System lifecycle: initialization, rider recruitment, ticking, persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from order import assign_order
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialize global variables and core parameters.

    Sets funds, an empty rider list, the rider ID counter, the running flag,
    the simulated time, and the order history.
    """
    globalvar._init()
    globalvar.set_value("funds", config.get("initial_funds"))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    Order.reset_counter(1)
    logger.info("System initialized with funds %s", config.get("initial_funds"))


class SystemManager:
    """Manages funds, riders, dispatching, simulation ticks, and persistence."""

    @property
    def funds(self) -> int:
        """Return the current system fund balance."""
        return globalvar.get_value("funds") or 0

    @property
    def riders(self) -> List[Rider]:
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def time(self) -> int:
        """Return the simulated time in ticks."""
        return globalvar.get_value("time") or 0

    def recruit_rider(self) -> Optional[Rider]:
        """Create and register a new rider if limits and funds allow.

        Returns:
            The new Rider, or None if the rider cap or funds prevent recruitment.
        """
        if len(self.riders) >= config.get("max_riders"):
            logger.info("Recruitment blocked: rider cap reached")
            return None
        cost = config.get("recruit_cost")
        if self.funds < cost:
            logger.info("Recruitment blocked: insufficient funds")
            return None
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        globalvar.set_value("funds", self.funds - cost)
        logger.info("Recruited rider %s", counter)
        return rider

    def maybe_recruit(self) -> Optional[Rider]:
        """Recruit a rider when no rider is idle and funds allow.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.riders and any(not rider.orders for rider in self.riders):
            return None
        return self.recruit_rider()

    def dispatch_order(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Recruit if needed, then assign an order to the best rider.

        Args:
            order: The order to dispatch.

        Returns:
            A tuple (rider, recruited). rider is None if no rider could take
            the order. recruited is True if a new rider was added.
        """
        recruited = self.maybe_recruit() is not None
        rider = assign_order(order)
        if rider is None:
            order.status = "unassigned"
        return rider, recruited

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Each rider moves once. Riders that raise an error are recovered.
        Busy riders incur an operating cost.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover from any rider fault
                logger.exception("Rider %s failed; recovering state", rider.rider_id)
                self._recover_rider(rider)
        busy = sum(1 for rider in self.riders if rider.orders)
        globalvar.set_value(
            "funds", self.funds - busy * config.get("operating_cost_per_tick")
        )

    def run_until_idle(self, max_ticks: Optional[int] = None) -> int:
        """Tick until no rider has an assigned order or the limit is reached.

        Args:
            max_ticks: Maximum ticks to run. Defaults to the configured limit.

        Returns:
            Number of ticks executed.
        """
        limit = max_ticks if max_ticks is not None else config.get("max_ticks_finish")
        ticks = 0
        while ticks < limit and any(rider.orders for rider in self.riders):
            self.tick()
            ticks += 1
        return ticks

    def _recover_rider(self, rider: Rider) -> None:
        """Drop completed orders and reset an inconsistent rider.

        Args:
            rider: Rider to repair.
        """
        rider.orders = [o for o in rider.orders if o.status != "completed"]
        if not rider.orders:
            rider.state = STATE_IDLE
        rider.special_case = False

    def check_consistency(self) -> List[str]:
        """Check internal invariants and report problems.

        Returns:
            List of issue descriptions. An empty list means the state is consistent.
        """
        issues: List[str] = []
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is active without orders")
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(f"rider {rider.rider_id} holds completed order {order.id}")
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is held by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        return issues

    def save_state(self, path: str) -> None:
        """Save the system state to a JSON file atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (globalvar.get_value("orders") or [])],
        }
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)

    def load_state(self, path: str) -> None:
        """Restore the system state from a JSON file.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the content is malformed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        try:
            orders = [Order.from_dict(item) for item in data.get("orders", [])]
            by_id = {order.id: order for order in orders}
            riders: List[Rider] = []
            for item in data.get("riders", []):
                rider = Rider(int(item["rider_id"]))
                rider.x = int(item["x"])
                rider.y = int(item["y"])
                rider.speed = int(item["speed"])
                rider.state = int(item["state"])
                rider.special_case = bool(item.get("special_case", False))
                rider.orders = [by_id[i] for i in item.get("order_ids", []) if i in by_id]
                rider.log = []
                riders.append(rider)
            funds = int(data["funds"])
            time_value = int(data["time"])
            counter = int(data["rider_id_counter"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"malformed state file: {exc}") from exc

        self.riders[:] = riders
        globalvar.set_value("orders", orders)
        globalvar.set_value("funds", funds)
        globalvar.set_value("time", time_value)
        globalvar.set_value("rider_id_counter", counter)
        Order.reset_counter(max(by_id, default=0) + 1)
        logger.info("State loaded from %s", path)
