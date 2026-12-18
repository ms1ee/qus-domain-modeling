"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # normal interactive mode
    python -m src.repl --read     # read-only mode: show repr of parsed expressions
"""

import sys

from src.expr import global_env, set_last_error, get_last_error
from src.reader import read


class REPL:
    """The interactive environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        if self.read_only:
            print("PyCombinator 只读调试模式 (输入表达式查看其 repr, Ctrl-D 退出)")
        else:
            print("PyCombinator 解释器 (输入表达式求值, Ctrl-D 或 Ctrl-C 退出)")

        pending = None
        while True:
            prompt = self.prompt if pending is None else self.continuation_prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                if pending is None:
                    break
                pending = None
                print("已取消当前输入")
                continue

            if pending is None and not line.strip():
                continue

            text = line if pending is None else pending + "\n" + line
            try:
                expr = read(text)
            except SyntaxError as e:
                if str(e) == "Incomplete expression":
                    pending = text
                    continue
                pending = None
                print(f"语法错误: {e}")
                continue
            except KeyboardInterrupt:
                pending = None
                print("\n已中断解析")
                continue

            pending = None
            try:
                self._execute(expr)
            except KeyboardInterrupt:
                print("\n已中断执行")

    def _execute(self, expr):
        """Evaluate a parsed expression (or just show its repr in read-only mode)."""
        if self.read_only:
            print(repr(expr))
            return

        set_last_error(None)
        try:
            value = expr.eval(self.env)
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError:
            print("运行时错误: 除数为零")
            return
        except (ValueError, OverflowError) as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            reason = get_last_error() or "求值失败"
            print(f"运行时错误: {reason}")
        else:
            print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    try:
        import readline  # noqa: F401  (enables history and line editing)
    except ImportError:
        pass

    repl = REPL()
    if "--read" in argv:
        repl.read_only = True
    repl.run()


if __name__ == "__main__":
    main()
