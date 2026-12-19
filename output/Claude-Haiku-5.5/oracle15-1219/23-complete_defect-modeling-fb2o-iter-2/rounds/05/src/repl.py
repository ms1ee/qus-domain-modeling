"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables line editing and history where available.
    import readline
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Number, check_defined


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.history_enabled = True
        self.history = []
        self.env = global_env.copy()

    def format_value(self, value):
        if isinstance(value, Number):
            return str(value)
        return str(value)

    def _record_history(self, line):
        """Store an entered line in the history records."""
        if not self.history_enabled:
            return
        self.history.append(line)
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # noqa: BLE001 - history is best effort
                pass

    def _show_location(self, line, err):
        offset = getattr(err, "offset", None)
        if not offset:
            return
        col = max(int(offset), 1)
        print(f"  {line}")
        print("  " + " " * (col - 1) + "^")
        print(f"  位置: 第 1 行 第 {col} 列")

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            self._show_location(line, e)
            return
        except KeyboardInterrupt:
            print("\n已中断解析。")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = check_defined(expr, expr.eval(self.env))
            print(self.format_value(value))
        except KeyboardInterrupt:
            print("\n已中断求值。")
        except NameError as e:
            print(f"名称错误: 未定义的名称 - {e}")
        except TypeError as e:
            print(f"类型错误: 类型不匹配 - {e}")
        except ZeroDivisionError as e:
            print(f"运行错误: 除数不能为零 ({e})")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:  # noqa: BLE001 - report any other failure
            print(f"运行错误: {e}")

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})。按 Ctrl-C 或 Ctrl-D 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            self._record_history(line)
            self.handle_line(line)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"未知参数: {arg}", file=sys.stderr)
            print("用法: python -m src.repl [--read]", file=sys.stderr)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
