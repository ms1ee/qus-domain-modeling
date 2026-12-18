"""Compatibility alias for the order manager (see ``order.OrderManager``)."""

from order import OrderManager, find_best_rider_for_order

__all__ = ["OrderManager", "find_best_rider_for_order"]
