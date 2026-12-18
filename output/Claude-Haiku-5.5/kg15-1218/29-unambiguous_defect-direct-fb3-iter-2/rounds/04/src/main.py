"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from order_model import STATUS_COMPLETED
from persistence import save_snapshot
from system import SystemManager

logger = logging.getLogger("dispatch")

BANNER = "Food Delivery Dispatch Simulator. Type 'help' for the command list."


class DispatchApp:
    """Interactive command loop tying all modules together.

    Args:
        reader: Callable used to read input lines (defaults to ``input``).
        writer: Callable used to print output (defaults to ``print``).
    """

    def __init__(self, reader=input, writer=print):
        """Initialize the system state and command table."""
        self._write = writer
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager(reader)
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self):
        """Run the command loop until quit, end of input or interrupt."""
        self._write(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line()
                if line:
                    self.execute(line)
            except (EOFError, KeyboardInterrupt):
                self._write("")
                break
        self._write("Simulator stopped.")

    def execute(self, line):
        """Parse and run one command line, reporting errors gracefully.

        Args:
            line: Raw command text.
        """
        command, args = InputManager.parse(line)
        handler = self._handlers.get(command)
        if handler is None:
            self._write(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except (EOFError, KeyboardInterrupt):
            raise
        except InputError as exc:
            self._write(f"Input error: {exc}")
        except (ValueError, RuntimeError) as exc:
            self._write(f"Error: {exc}")
        except Exception:
            logger.exception("Unexpected failure while executing '%s'", line)
            self._write("Unexpected internal error; checking and repairing state.")
            for issue in self.system.check_consistency(repair=True):
                self._write(f"  repaired: {issue}")

    def _active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in globalvar.get_value("orders") or []
                if o.status != STATUS_COMPLETED]

    def _cmd_start(self, args):
        """Create an order, dispatch it and show the assignment with a route map."""
        if args:
            values = InputManager.parse_coordinates(args)
        else:
            values = self.inputs.prompt_coordinates()
            if values is None:
                self._write("Order entry cancelled.")
                return
        order = self.orders.create_order(values)
        result = self.orders.dispatch(order)
        rider = result.rider
        self._write(f"Order #{order.id} created.")
        self._write(f"  Restaurant: cell {grid.cell_label_text(order.res_pos)} "
                    f"center {order.res_pos}")
        self._write(f"  Customer:   cell {grid.cell_label_text(order.cus_pos)} "
                    f"center {order.cus_pos}")
        if result.new_rider:
            self._write(f"  New rider #{rider.rider_id} recruited "
                        f"(cost {config.CONFIG['recruit_cost']}). "
                        f"Funds: {self.system.funds}")
        else:
            self._write(f"  Assigned to existing rider #{rider.rider_id}.")
        self._write("  " + self.display.format_route_info(
            rider, result.distance, result.eta_ticks))
        self._write(self.display.render_map(
            riders=[rider], orders=[order], route=result.route))

    def _cmd_status(self, _args):
        """Show funds, clock and the state of every rider."""
        self._write(self.display.format_status(
            self.system.funds, self.system.tick, self.system.riders,
            len(self._active_orders())))

    def _cmd_orders(self, _args):
        """Show the full order history."""
        self._write(self.display.format_orders(globalvar.get_value("orders") or []))

    def _cmd_riders(self, _args):
        """Show the status-change log of every rider."""
        self._write(self.display.format_rider_log(self.system.riders))

    def _cmd_map(self, _args):
        """Show the ASCII map with riders and active orders."""
        self._write(self.display.render_map(
            riders=self.system.riders, orders=self._active_orders()))

    def _cmd_tick(self, args):
        """Advance the simulation clock."""
        count = InputManager.parse_tick_count(args)
        self.system.advance(count)
        self._write(f"Advanced {count} tick(s). Clock is now {self.system.tick}.")

    def _cmd_save(self, args):
        """Save a JSON snapshot of configuration and state."""
        path = args[0] if args else "snapshot.json"
        saved = save_snapshot(path)
        self._write(f"Snapshot saved to {saved}.")

    def _cmd_history(self, _args):
        """Print the recorded command history."""
        if not self.inputs.history:
            self._write("No commands yet.")
            return
        for number, line in enumerate(self.inputs.history, start=1):
            self._write(f"{number:>4}  {line}")

    def _cmd_help(self, _args):
        """Print the command reference."""
        self._write(self.display.help_text())

    def _cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()
        self._write("Goodbye.")


def main(argv=None):
    """Parse command-line options and run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file overriding system parameters")
    parser.add_argument("--debug", action="store_true",
                        help="write DEBUG level logs")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="log file path (default: dispatch.log)")
    args = parser.parse_args(argv)

    logging.basicConfig(
        filename=args.log_file,
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.config:
        try:
            config.load_config(args.config)
        except RuntimeError as exc:
            print(f"Configuration error: {exc}", file=sys.stderr)
            return 1

    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
