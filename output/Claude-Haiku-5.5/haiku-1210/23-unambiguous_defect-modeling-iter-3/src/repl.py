"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, eval_expr


PROMPT = "PyCombinator> "
HELP_BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = PROMPT
        self.history = []
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def format_value(self, value):
        return str(value)

    def handle_line(self, line):
        """Process one line of user input and print the outcome."""
        line = line.strip()
        if not line:
            return
        self.history.append(line)
        if readline is not None:
            readline.add_history(line)

        if self.debug:
            print("[解析中...]")
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only or self.debug:
            print(f"[表达式] {expr!r}")
        if self.read_only:
            return

        try:
            value = eval_expr(expr, self.env)
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except (ValueError, ZeroDivisionError, OverflowError) as e:
            print(f"数值错误: {e}")
        except KeyboardInterrupt:
            print("已中断当前执行")
        except Exception as e:
            print(f"运行时错误: {e}")
        else:
            print(self.format_value(value))

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode = "只读解析模式" if self.read_only else "交互模式"
        print(f"{HELP_BANNER} [{mode}]")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    valid = {"--read", "--debug"}
    invalid = [arg for arg in argv if arg not in valid]
    if invalid:
        print(f"无效参数: {' '.join(invalid)}")
        print("用法: python -m src.repl [--read] [--debug]")
        return 2
    REPL(read_only="--read" in argv, debug="--debug" in argv).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
