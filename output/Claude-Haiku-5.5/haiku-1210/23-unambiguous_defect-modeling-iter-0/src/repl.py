"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import Expr, Name, global_env
from src.reader import read

USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = False
        self.history_enabled = False
        self.env = global_env.copy()

    def _enable_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
            self.history_enabled = True
        except ImportError:
            self.history_enabled = False

    def _print_welcome(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读调试模式：显示表达式的 Python 表示（repr）。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    def _report_syntax_error(self, text, err):
        print(f"语法错误：{err}")
        offset = getattr(err, "offset", None)
        if offset:
            pos = min(max(offset - 1, 0), len(text))
            before = text[:pos]
            line_no = before.count("\n") + 1
            line_start = before.rfind("\n") + 1
            col = pos - line_start
            line_end = text.find("\n", line_start)
            if line_end == -1:
                line_end = len(text)
            line_text = text[line_start:line_end]
            print(f"  位置：第 {line_no} 行，第 {col + 1} 列")
            print(f"  {line_text}")
            print(f"  {' ' * col}^")

    def _evaluate(self, expr):
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断执行。")
            return
        except NameError as err:
            print(f"名称错误：{err}")
            return
        except TypeError as err:
            print(f"类型错误：{err}")
            return
        except ArithmeticError as err:
            print(f"算术错误：{err}")
            return
        except RecursionError:
            print("递归错误：递归深度过大。")
            return
        except Exception as err:
            print(f"运行错误：{err}")
            return

        if value is None:
            if isinstance(expr, Name):
                print(f"名称错误：未定义的名称 '{expr.string}'")
            else:
                print("名称错误：表达式引用了未定义的名称。")
            return
        print(value)

    def run(self):
        """Start the interactive loop. Returns when the user exits."""
        self._enable_history()
        self._print_welcome()
        pending = ""
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not pending and not line.strip():
                continue

            text = pending + line
            try:
                expr = read(text)
            except SyntaxError as err:
                if str(err) == "Incomplete expression":
                    pending = text + "\n"
                    continue
                self._report_syntax_error(text, err)
                pending = ""
                continue
            except KeyboardInterrupt:
                print("\n已中断解析。")
                pending = ""
                continue

            pending = ""
            if self.read_only:
                print(repr(expr))
                continue
            if not isinstance(expr, Expr):
                continue
            self._evaluate(expr)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in args:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"未知参数 '{arg}'。{USAGE}")
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
