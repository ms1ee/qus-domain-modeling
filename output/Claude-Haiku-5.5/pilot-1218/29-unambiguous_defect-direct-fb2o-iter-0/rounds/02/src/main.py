"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config config.json] [--debug]
"""

import argparse
import logging
import math
import os
import sys

from display import DisplayManager
from globalvar import get_value
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from settings import (CELL_SIZE, DEFAULT_CONFIG_PATH, DEFAULT_SNAPSHOT_PATH,
                      LATTICE_STEP, MAX_TICKS_PER_COMMAND)
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

WELCOME_TEXT = ("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units).\n"
                "Type 'help' for commands. Each command advances the "
                "simulation by one tick.")


def _cell_label(point):
    """Return the grid cell (column, row) of a cell-centre point."""
    return f"(col {point[0] // CELL_SIZE}, row {point[1] // CELL_SIZE})"


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, reader=input, writer=print):
        """Initialise global state and the application components.

        Args:
            reader: Line reader (defaults to ``input``).
            writer: Output function (defaults to ``print``).
        """
        init_system()
        self.out = writer
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.inputs = InputManager(reader=reader, writer=writer)
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until quit, EOF, or interrupt."""
        self.out(WELCOME_TEXT)
        try:
            while self.system.running:
                try:
                    name, args = self.inputs.read_command()
                except EOFError:
                    self.out("")
                    break
                ticks = 1
                if name:
                    handler = self._handlers.get(name)
                    try:
                        if handler is None:
                            self.out(f"Unknown command '{name}'. Type 'help' "
                                     "for the command list.")
                        else:
                            result = handler(args)
                            if isinstance(result, int):
                                ticks = result
                    except EOFError:
                        self.out("Input closed; ending session.")
                        break
                    except Exception as exc:  # error recovery: keep running
                        logger.debug("command %r failed", name, exc_info=True)
                        self.out(f"Error: {exc}")
                self._advance(ticks)
        except KeyboardInterrupt:
            self.out("\nInterrupted.")
        self.out("Simulation ended. Goodbye!")

    def _advance(self, ticks):
        """Advance the simulation, dispatch queued orders, and self-check."""
        for _ in range(ticks):
            if not self.system.running:
                break
            self.system.tick()
            self.orders.dispatch_pending()
            problems = self.system.check_consistency()
            if problems:
                for problem in problems:
                    logger.warning("consistency: %s", problem)
                self.system.repair()

    # ------------------------------------------------------------------
    # Command handlers (return an int to override the tick count)
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, assign a rider, and show the route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                self.out("Order entry cancelled.")
                return None

        order = self.orders.create_order(coords)
        rider, new_rider = self.orders.dispatch(order)

        self.out(f"Order #{order.id} created.")
        self.out(f"  Restaurant: input=({coords[0]},{coords[1]}) "
                 f"-> grid centre {order.res_pos} {_cell_label(order.res_pos)}")
        self.out(f"  Customer  : input=({coords[2]},{coords[3]}) "
                 f"-> grid centre {order.cus_pos} {_cell_label(order.cus_pos)}")

        if rider is None:
            self.out("  No rider can take this order right now. It is queued "
                     "and will be dispatched automatically when capacity "
                     f"frees up (funds={self.system.funds}).")
            return None

        if new_rider is not None:
            self.out(f"  New rider #{new_rider.rider_id} recruited "
                     f"(cost {self.system.config['recruit_cost']}, "
                     f"funds now {self.system.funds}).")
        self.out(f"  Assigned to rider #{rider.rider_id} at "
                 f"({rider.x},{rider.y}), speed {rider.speed} units/tick.")

        pickup_path = self.planner.plan((rider.x, rider.y),
                                        order.res_pos) or []
        delivery_path = self.planner.plan(order.res_pos,
                                          order.cus_pos) or []
        pickup_units = len(pickup_path) * LATTICE_STEP
        delivery_units = len(delivery_path) * LATTICE_STEP
        pickup_ticks = math.ceil(pickup_units / rider.speed)
        delivery_ticks = math.ceil(delivery_units / rider.speed)
        self.out(self.display.render_route_summary(
            rider,
            pickup_ticks=pickup_ticks,
            delivery_ticks=delivery_ticks,
            total_units=pickup_units + delivery_units,
            queued_orders=len(rider.orders) - 1))
        self.out(self.display.render_map(
            riders=[rider], orders=[order],
            route=pickup_path + delivery_path))
        return None

    def cmd_status(self, _args):
        """Show system funds, riders, and their orders."""
        pending = get_value("pending_orders") or []
        self.out(self.display.render_status(self.system.funds,
                                            self.system.riders,
                                            len(pending)))
        return None

    def cmd_orders(self, _args):
        """Show the details of all orders."""
        self.out(self.display.render_orders(get_value("orders") or []))
        return None

    def cmd_riders(self, _args):
        """Show the chronological status-change log of all riders."""
        self.out(self.display.render_rider_log(self.system.riders))
        return None

    def cmd_map(self, _args):
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(
            riders=self.system.riders,
            orders=get_value("orders") or []))
        return None

    def cmd_tick(self, args):
        """Advance the simulation by an additional number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        self.out(f"Advancing {count} extra tick(s).")
        return count

    def cmd_save(self, args):
        """Save a JSON snapshot of the current state."""
        path = args[0] if args else DEFAULT_SNAPSHOT_PATH
        self.system.save_state(path)
        self.out(f"State saved to {path}.")
        return None

    def cmd_history(self, _args):
        """Show the command history."""
        lines = self.inputs.history_lines()
        self.out("\n".join(lines) if lines else "No commands yet.")
        return None

    def cmd_help(self, _args):
        """Show the command help."""
        self.out(self.display.render_help())
        return None

    def cmd_quit(self, _args):
        """Stop the simulation loop."""
        self.system.stop()
        return None


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH,
                        help="JSON file with system parameters "
                             f"(default: {DEFAULT_CONFIG_PATH})")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit status.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = DispatchApp()
    if os.path.exists(args.config):
        try:
            app.system.load_config(args.config)
            print(f"Loaded configuration from {args.config}.")
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration: {exc}. "
                  "Using defaults.")
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
