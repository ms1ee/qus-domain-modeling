"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read

INCOMPLETE = "Incomplete expression"
BYE = "再见！"
USAGE = "用法：python -m src.repl [--read] [--debug] [--no-history]"
KNOWN_FLAGS = ("--read", "--debug", "--no-history")


def _collect_undefined(expr, env, bound, found):
    if isinstance(expr, Name):
        if expr.string not in bound and expr.string not in env and expr.string not in found:
            found.append(expr.string)
    elif isinstance(expr, CallExpr):
        _collect_undefined(expr.operator, env, bound, found)
        for operand in expr.operands:
            _collect_undefined(operand, env, bound, found)
    elif isinstance(expr, LambdaExpr):
        _collect_undefined(expr.body, env, bound | set(expr.parameters), found)


def find_undefined_names(expr, env):
    """Return the list of names referenced by expr that are not bound."""
    found = []
    _collect_undefined(expr, env, set(), found)
    return found


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_mode=False, debug_mode=False, history_enabled=True):
        self.read_mode = read_mode
        self.debug_mode = debug_mode
        self.history_enabled = history_enabled
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.env = global_env.copy()
        self.history = []

    def _info(self, message):
        # Status text goes to stderr so that stdout only carries results.
        sys.stderr.write(message + "\n")
        sys.stderr.flush()

    def _print_banner(self):
        if self.read_mode:
            self._info("PyCombinator 解析调试模式（--read）：输入表达式将显示其 Python 表示。")
        else:
            self._info("欢迎使用 PyCombinator 交互环境。输入 Ctrl-D 或 Ctrl-C 退出。")

    def _read_line(self, prompt):
        if sys.stdin.isatty():
            return input(prompt)
        sys.stderr.write(prompt)
        sys.stderr.flush()
        return input()

    def run(self):
        """Start the read-eval-print loop."""
        self._print_banner()
        pending = None
        while True:
            prompt = self.continuation_prompt if pending is not None else self.prompt
            try:
                line = self._read_line(prompt)
            except (EOFError, KeyboardInterrupt):
                self._info("")
                self._info(BYE)
                break

            if pending is None and not line.strip():
                continue
            text = line if pending is None else pending + "\n" + line

            try:
                if self.debug_mode:
                    self._info("解析中…（按 Ctrl+C 可中断）")
                expr = read(text)
            except KeyboardInterrupt:
                self._info("解析已中断。")
                pending = None
                continue
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE:
                    pending = text
                    continue
                print(f"语法错误：{exc}")
                sys.stdout.flush()
                pending = None
                continue

            pending = None
            if self.history_enabled:
                self.history.append(text)
            self._execute(expr)

    def _execute(self, expr):
        if self.read_mode:
            print(repr(expr))
            sys.stdout.flush()
            return

        if self.debug_mode:
            self._info(f"[调试] {expr!r}")

        missing = find_undefined_names(expr, self.env)
        if missing:
            print("错误：未定义的名称：" + ", ".join(missing))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            self._info("计算已中断。")
            return
        except RecursionError:
            print("错误：递归深度超出限制。")
            return
        except ZeroDivisionError:
            print("错误：除数不能为零。")
            return
        except TypeError as exc:
            print(f"类型错误：{exc}")
            return
        except Exception as exc:
            print(f"运行时错误：{exc}")
            return

        if value is None:
            print("错误：表达式求值失败。")
            return
        print(str(value))
        sys.stdout.flush()


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    args = sys.argv[1:] if argv is None else list(argv)
    unknown = [arg for arg in args if arg not in KNOWN_FLAGS]
    if unknown:
        print(f"无效参数：{' '.join(unknown)}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    repl = REPL(
        read_mode="--read" in args,
        debug_mode="--debug" in args,
        history_enabled="--no-history" not in args,
    )
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
