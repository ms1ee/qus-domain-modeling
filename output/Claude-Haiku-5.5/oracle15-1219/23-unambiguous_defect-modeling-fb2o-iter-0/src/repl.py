"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    pass

from src.reader import read, INCOMPLETE
from src.expr import global_env, evaluate


class _ExitRepl(Exception):
    """Raised internally when input ends during a multi-line entry."""


def _is_interactive():
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


class REPL:
    """Command-line interactive environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = False
        self.history_enabled = True

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        env = global_env.copy()
        interactive = _is_interactive()
        if interactive:
            print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
            if self.read_only:
                print("只读调试模式: 将显示表达式的 Python 表示 (repr)")
        while True:
            try:
                line = input(self.prompt if interactive else "")
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            if not line.strip():
                continue
            try:
                self._process(line, env, interactive)
            except _ExitRepl:
                if interactive:
                    print()
                break

    def _read_complete(self, first_line, interactive):
        """Parse the input, reading continuation lines while incomplete.

        Returns the parsed expression, or None if the entry was cancelled
        or had a syntax error (the error is already reported).
        """
        source = first_line
        while True:
            try:
                return read(source)
            except SyntaxError as err:
                if str(err) == INCOMPLETE:
                    try:
                        source += "\n" + input(
                            self.continuation_prompt if interactive else "")
                    except KeyboardInterrupt:
                        print("\n已取消输入")
                        return None
                    except EOFError:
                        raise _ExitRepl()
                    continue
                print(f"语法错误: {err}")
                return None

    def _process(self, line, env, interactive=False):
        expr = self._read_complete(line, interactive)
        if expr is None:
            return
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = evaluate(expr, env)
            print(value)
        except KeyboardInterrupt:
            print("\n计算已中断")
        except RecursionError:
            print("递归深度超出限制")
        except NameError as err:
            print(f"未定义的名称: {err}")
        except TypeError as err:
            print(f"类型错误: {err}")
        except ZeroDivisionError:
            print("数学错误: 除数为零")
        except (ArithmeticError, ValueError) as err:
            print(f"数学错误: {err}")
        except Exception as err:
            print(f"运行时错误: {err}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    if '--read' in argv:
        repl.read_only = True
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
