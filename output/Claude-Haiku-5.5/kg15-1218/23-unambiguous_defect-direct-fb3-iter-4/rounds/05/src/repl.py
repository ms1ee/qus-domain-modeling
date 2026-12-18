"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show Python repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from .reader import read, INCOMPLETE_MESSAGE
from .expr import global_env


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...        "
        self.read_only = False
        self.env = global_env.copy()

    def _report_syntax_error(self, source, err):
        print(f"语法错误: {err}")
        position = getattr(err, "position", None)
        if position is not None:
            print(f"位置: 第 {position + 1} 个字符")
            if "\n" not in source:
                print(f"  {source}")
                print("  " + " " * position + "^")

    def _read_expression(self):
        """Prompt for input until a complete expression is parsed.

        Returns (source, expr), or None if the input was discarded or invalid.
        Raises EOFError (Ctrl-D) or KeyboardInterrupt (Ctrl-C) at top level.
        """
        lines = []
        while True:
            prompt = self.continuation_prompt if lines else self.prompt
            try:
                line = input(prompt)
            except KeyboardInterrupt:
                if not lines:
                    raise
                print("\n已取消当前输入")
                return None
            lines.append(line)
            source = "\n".join(lines)
            if not source.strip():
                lines = []
                continue
            print("解析中...", end="", flush=True)
            try:
                expr = read(source)
            except KeyboardInterrupt:
                print("\r\033[K已中断解析")
                return None
            except SyntaxError as err:
                print("\r\033[K", end="", flush=True)
                if str(err) == INCOMPLETE_MESSAGE:
                    continue
                self._report_syntax_error(source, err)
                return None
            print("\r\033[K", end="", flush=True)
            return source, expr

    def _evaluate(self, expr):
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断计算")
            return
        except RecursionError:
            print("运行时错误: 递归层数过深")
            return
        except TypeError as err:
            print(f"类型错误: {err}")
            return
        except ZeroDivisionError as err:
            print(f"数学错误: {err}")
            return
        except (ValueError, OverflowError) as err:
            print(f"数值错误: {err}")
            return
        except Exception as err:
            print(f"运行时错误: {err}")
            return
        if value is None:
            print("求值失败: 表达式中存在未定义的名字")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits."""
        if self.read_only:
            print("PyCombinator 只读模式: 显示表达式的 Python 表示 (Ctrl-D 或 Ctrl-C 退出)")
        else:
            print("PyCombinator 解释器 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                result = self._read_expression()
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见!")
                break
            if result is None:
                continue
            _source, expr = result
            if self.read_only:
                print(repr(expr))
                continue
            self._evaluate(expr)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    repl = REPL()
    if "--read" in args:
        repl.read_only = True
    repl.run()


if __name__ == "__main__":
    main()
