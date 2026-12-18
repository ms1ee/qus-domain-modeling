"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

from src.reader import read
from src.expr import global_env, evaluate

try:
    import readline  # noqa: F401  (enables history and line editing)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only_mode = read_only
        self.history_enabled = _HISTORY_AVAILABLE
        self.global_env = global_env.copy()

    def execute(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
            if self.read_only_mode:
                return repr(expr)
            value = evaluate(expr, self.global_env)
            return str(value)
        except KeyboardInterrupt:
            return "已中断当前操作"
        except SyntaxError as e:
            return f"语法错误: {e}"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except Exception as e:  # noqa: BLE001 - report any runtime failure
            return f"运行时错误: {type(e).__name__}: {e}"

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        interactive = sys.stdin.isatty()
        if interactive:
            print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
            if self.read_only_mode:
                print("只读模式: 仅显示表达式的 Python 表示")
        while True:
            try:
                line = input(self.prompt if interactive else "")
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            if not line.strip():
                continue
            if interactive:
                print("正在解析…", flush=True)
            output = self.execute(line)
            if output is not None:
                print(output)
        if interactive:
            print("再见!")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式: 显示表达式的 Python 表示而不执行",
    )
    args = parser.parse_args(argv)
    try:
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))
    except (ValueError, RecursionError):
        pass
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
