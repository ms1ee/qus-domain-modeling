"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr() of parsed expressions
"""

import sys

from src.expr import Name, LambdaFunction, PrimitiveFunction, Number, global_env
from src.reader import read, INCOMPLETE_MESSAGE

try:
    import readline  # noqa: F401  (enables history and line editing when available)
    _HAS_READLINE = True
except ImportError:
    _HAS_READLINE = False


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...        "
        self.read_only_mode = read_only
        self.history_enabled = True
        self.history = []
        self.env = global_env.copy()

    # -- input -------------------------------------------------------------

    def _parse(self, text):
        return read(text)

    def _read_expression(self):
        """Read and parse one expression, prompting for more lines if needed.

        Returns an Expr, or None when the input is blank or cancelled.
        Raises EOFError / KeyboardInterrupt at the main prompt to request exit.
        """
        text = input(self.prompt)
        while True:
            if not text.strip():
                return None
            try:
                expr = self._parse(text)
            except SyntaxError as error:
                if str(error) != INCOMPLETE_MESSAGE:
                    raise
            except KeyboardInterrupt:
                print("\n解析已中断")
                return None
            else:
                if self.history_enabled:
                    self.history.append(text.strip())
                return expr
            try:
                more = input(self.continuation_prompt)
            except KeyboardInterrupt:
                print("\n输入已取消")
                return None
            text = text + "\n" + more

    # -- evaluation and formatting -----------------------------------------

    def _evaluate(self, expr):
        value = expr.eval(self.env)
        if value is None:
            name = expr.string if isinstance(expr, Name) else "?"
            raise NameError(f"name '{name}' is not defined")
        return value

    def format_value(self, value):
        if isinstance(value, (Number, LambdaFunction, PrimitiveFunction)):
            return str(value)
        return repr(value)

    def format_error(self, error):
        if isinstance(error, SyntaxError):
            return f"语法错误：{error}"
        if isinstance(error, NameError):
            return f"名称错误：{error}"
        if isinstance(error, TypeError):
            return f"类型错误：{error}"
        if isinstance(error, ZeroDivisionError):
            return f"除零错误：{error}"
        if isinstance(error, RecursionError):
            return "递归深度超出限制"
        if isinstance(error, OverflowError):
            return f"数值溢出：{error}"
        return f"运行时错误：{error}"

    # -- main loop ---------------------------------------------------------

    def _print_welcome(self):
        print("欢迎使用 PyCombinator 解释器！")
        print("输入表达式后按回车即可求值，按 Ctrl-D 或 Ctrl-C 退出。")
        if self.read_only_mode:
            print("当前为只读模式：显示表达式的 Python repr 表示，不进行求值。")

    def run(self):
        self._print_welcome()
        while True:
            try:
                expr = self._read_expression()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                break
            except SyntaxError as error:
                print(self.format_error(error))
                continue

            if expr is None:
                continue

            if self.read_only_mode:
                print(repr(expr))
                continue

            try:
                value = self._evaluate(expr)
                print(self.format_value(value))
            except KeyboardInterrupt:
                print("\n求值已中断")
            except Exception as error:  # noqa: BLE001 - report all runtime errors
                print(self.format_error(error))


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数：{arg}")
            print("用法：python -m src.repl [--read]")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
