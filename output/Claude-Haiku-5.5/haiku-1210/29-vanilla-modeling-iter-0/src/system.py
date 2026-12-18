"""System manager: funds, rider lifecycle, recruitment and simulation clock."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import Configuration
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders and the simulation clock.

    Attributes:
        config: Active Configuration.
        funds: Current system funds (may be negative in principle).
        rider_id_counter: Last issued rider id.
        is_running: Main loop control flag.
        current_tick: Current simulated time.
    """

    def __init__(self, config: Optional[Configuration] = None) -> None:
        """Create the system manager and publish shared state.

        Args:
            config: Configuration to use; defaults are used when None.
        """
        self.config = config or Configuration()
        self.funds = self.config.initial_funds
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        globalvar.set_value("riders", [])
        globalvar.set_value("tick", 0)
        globalvar.set_value("is_running", True)

    @property
    def riders(self) -> List[Rider]:
        """Return the shared rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def idle_riders(self) -> List[Rider]:
        """Return riders that currently have no assigned work."""
        return [r for r in self.riders if r.is_idle]

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def should_recruit(self, pending_count: int) -> bool:
        """Return True when a new rider should be recruited.

        Recruitment happens when funds are at least the threshold and the
        number of pending orders exceeds the number of idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            Whether a rider should be recruited now.
        """
        return (
            self.funds >= self.config.recruitment_threshold
            and pending_count > len(self.idle_riders)
        )

    def recruit_rider(self) -> Rider:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=self.config.default_rider_speed)
        self.riders.append(rider)
        self.funds -= self.config.recruitment_cost
        logger.info("Recruited rider %d; funds now %d", rider.rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the system.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.

        Raises:
            ValueError: If the rider is busy or does not exist.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        if not rider.is_idle:
            raise ValueError(f"Rider {rider_id} is busy and cannot be removed")
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def process_pending(self, order_manager) -> Tuple[List[Tuple[Any, Rider]], int]:
        """Dispatch pending orders, recruiting riders when required.

        Args:
            order_manager: OrderManager holding pending orders.

        Returns:
            Tuple of (list of (order, rider) assignments, recruited count).
        """
        assigned: List[Tuple[Any, Rider]] = []
        recruited = 0
        for order in list(order_manager.pending_orders):
            if self.should_recruit(len(order_manager.pending_orders)):
                self.recruit_rider()
                recruited += 1
            rider = order_manager.dispatch(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned, recruited

    def submit_order(self, order_manager, restaurant, customer) -> Dict[str, Any]:
        """Create an order and try to assign it immediately.

        Args:
            order_manager: OrderManager used to create and track the order.
            restaurant: ``(x, y)`` restaurant coordinates.
            customer: ``(x, y)`` customer coordinates.

        Returns:
            Dict with keys "order", "rider" (or None), "recruited" (bool)
            and "recruited_count" (int).
        """
        order = order_manager.create_order(restaurant, customer)
        assigned, recruited = self.process_pending(order_manager)
        rider = next((r for o, r in assigned if o is order), None)
        return {
            "order": order,
            "rider": rider,
            "recruited": recruited > 0,
            "recruited_count": recruited,
        }

    def tick(self) -> int:
        """Advance the simulation by one tick and move every rider.

        Returns:
            The new current tick.
        """
        self.current_tick += 1
        globalvar.set_value("tick", self.current_tick)
        for rider in list(self.riders):
            rider.move()
        return self.current_tick

    def verify_consistency(self) -> List[str]:
        """Check and repair system state consistency.

        Returns:
            List of human readable issues found (empty when consistent).
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} had no orders; reset to idle")
                rider.state = IDLE
        for issue in issues:
            logger.warning(issue)
        return issues

    def save_state(self, path: str) -> None:
        """Persist configuration, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            ValueError: If the file cannot be written.
        """
        data = {
            "config": asdict(self.config),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            raise ValueError(f"Cannot save to '{path}': {exc}") from exc
        logger.info("State saved to %s", path)


def init_system(config: Optional[Configuration] = None) -> SystemManager:
    """Initialise global state and create the SystemManager.

    Args:
        config: Optional configuration overriding the defaults.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
