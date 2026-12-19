"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            interactive environment
    python -m src.repl --read     read-only mode: show the repr of parsed expressions
    python -m src.repl --debug    evaluate, also showing the repr of each expression
"""
import os
import sys

try:
    import readline  # enables line editing and history when available
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Number

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
GOODBYE = "再见！"
HISTORY_FILE = os.path.join(os.path.expanduser("~"), ".pycombinator_history")
HISTORY_LENGTH = 1000


def _configure_stdio():
    """Make sure Chinese messages can always be written to the console."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def _load_history():
    """Load persisted history into readline if available."""
    if readline is None:
        return
    try:
        readline.set_history_length(HISTORY_LENGTH)
        if os.path.exists(HISTORY_FILE):
            readline.read_history_file(HISTORY_FILE)
    except (OSError, AttributeError):
        pass


def _save_history():
    """Persist readline history to disk if available."""
    if readline is None:
        return
    try:
        readline.write_history_file(HISTORY_FILE)
    except (OSError, AttributeError):
        pass


def format_value(value):
    """Format a runtime value for display to the user."""
    if isinstance(value, Number):
        number = value.value
        if isinstance(number, float) and number.is_integer():
            return str(int(number))
        return str(number)
    return str(value)


class REPL:
    """The interactive environment."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.debug = debug

    def process(self, line):
        """Parse and evaluate one line of input, returning the output text."""
        try:
            expr = read(line)
        except SyntaxError as err:
            return f"错误 [语法错误]: {err}"

        if self.read_only:
            return repr(expr)

        prefix = f"[debug] {expr!r}\n" if self.debug else ""
        try:
            value = expr.eval(global_env.copy())
        except NameError as err:
            return prefix + f"错误 [名称错误]: {err}"
        except TypeError as err:
            return prefix + f"错误 [类型错误]: {err}"
        except ZeroDivisionError as err:
            return prefix + f"错误 [数学错误]: {err}"
        except RecursionError:
            return prefix + "错误 [运行时错误]: 递归深度超出限制"
        except Exception as err:
            return prefix + f"错误 [运行时错误]: {type(err).__name__}: {err}"

        if value is None:
            return prefix + "错误 [名称错误]: 未定义的名称"
        return prefix + format_value(value)

    def run(self):
        """Start the interactive loop."""
        _load_history()
        interactive = not self.read_only
        if interactive:
            print(BANNER, flush=True)
        try:
            while True:
                if self.read_only:
                    try:
                        line = input()
                    except (EOFError, KeyboardInterrupt):
                        break
                else:
                    try:
                        line = input(self.prompt)
                    except EOFError:
                        print()
                        break
                    except KeyboardInterrupt:
                        print()
                        break
                if not line.strip():
                    continue
                try:
                    print(self.process(line), flush=True)
                except KeyboardInterrupt:
                    print("\n已中断当前解析/执行", flush=True)
        finally:
            _save_history()
        if interactive:
            print(GOODBYE, flush=True)


def main(argv=None):
    _configure_stdio()
    argv = sys.argv[1:] if argv is None else list(argv)
    known = ("--read", "--debug")
    unknown = [arg for arg in argv if arg not in known]
    if unknown:
        print(f"无效参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read] [--debug]")
        return 2
    repl = REPL(read_only="--read" in argv, debug="--debug" in argv)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
