"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr

WELCOME = "欢迎使用 PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。"
INCOMPLETE = "Incomplete expression"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, prompt="PyCombinator> ",
                 continuation_prompt="...> "):
        self.read_only = read_only
        self.prompt = prompt
        self.continuation_prompt = continuation_prompt
        self.history_enabled = readline is not None
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until the user exits."""
        mode = "（只读调试模式：显示表达式的 Python repr）" if self.read_only else ""
        print(WELCOME + mode)
        while True:
            try:
                text = self._read_input()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if text is None:
                continue
            self._process(text)
        print("再见！")

    def _read_input(self):
        """Read one complete input, prompting for continuation lines if needed.

        Returns None if the input is blank or was cancelled.
        """
        lines = []
        while True:
            prompt = self.prompt if not lines else self.continuation_prompt
            try:
                line = input(prompt)
            except KeyboardInterrupt:
                if not lines:
                    raise
                print("\n输入已取消")
                return None
            lines.append(line)
            text = "\n".join(lines)
            if not text.strip():
                return None
            try:
                read(text)
            except SyntaxError as e:
                if str(e) == INCOMPLETE:
                    continue
            except KeyboardInterrupt:
                print("\n解析已中断")
                return None
            return text

    def _process(self, text):
        """Parse, evaluate (or display repr in read-only mode), and print the result."""
        try:
            expr = read(text)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已中断")
            return
        except RecursionError:
            print("错误: 递归深度超出限制")
            return
        except ZeroDivisionError:
            print("错误: 除数不能为零")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            name = self._find_undefined(expr)
            if name is not None:
                print(f"错误: 未定义的名称 '{name}'")
            else:
                print("错误: 表达式包含未定义的名称")
            return

        print(str(value))

    def _find_undefined(self, expr, bound=frozenset()):
        """Return the first unbound name referenced by the expression, if any."""
        if isinstance(expr, Name):
            if expr.string in bound or expr.string in self.env:
                return None
            return expr.string
        if isinstance(expr, CallExpr):
            for sub in [expr.operator, *expr.operands]:
                found = self._find_undefined(sub, bound)
                if found is not None:
                    return found
            return None
        if isinstance(expr, LambdaExpr):
            return self._find_undefined(expr.body, bound | frozenset(expr.parameters))
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器 REPL")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：输入表达式后显示其 Python repr，不执行",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
