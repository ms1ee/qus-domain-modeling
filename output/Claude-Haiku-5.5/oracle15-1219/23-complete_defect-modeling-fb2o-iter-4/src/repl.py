"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import Name, Number, global_env
from src.reader import read

ERROR_LABELS = {
    SyntaxError: "语法错误",
    NameError: "未定义的名称",
    TypeError: "类型错误",
    ZeroDivisionError: "除零错误",
    RecursionError: "递归深度超出限制",
}


class REPL:
    """Interactive environment for PyCombinator expressions."""

    def __init__(self):
        self.mode = "eval"
        self.prompt = "PyCombinator> "
        self.history = []
        self.running = False
        self.env = global_env.copy()

    def format_error(self, exc):
        label = ERROR_LABELS.get(type(exc), "运行时错误")
        return f"[{label}] {exc}"

    def format_result(self, value):
        if isinstance(value, Number):
            number = value.value
            if isinstance(number, float) and number.is_integer():
                return str(int(number))
            return str(number)
        return str(value)

    def evaluate(self, line):
        """Parse and (in eval mode) evaluate one line.

        Returns a tuple (output, is_error).
        """
        if line.strip():
            self.history.append(line)
        try:
            expr = read(line)
            if self.mode == "read":
                return repr(expr), False
            value = expr.eval(self.env)
            if value is None:
                if isinstance(expr, Name):
                    raise NameError(f"name '{expr.string}' is not defined")
                raise NameError("undefined value")
            return self.format_result(value), False
        except KeyboardInterrupt:
            return "[中断] 已终止当前操作", True
        except Exception as exc:  # report any error to the user
            return self.format_error(exc), True

    def start(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C."""
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

        self.running = True
        print("PyCombinator 解释器")
        if self.mode == "read":
            print("只读调试模式：显示表达式的 Python 表示。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while self.running:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            output, is_error = self.evaluate(line)
            if is_error:
                print(output, file=sys.stderr)
            else:
                print(output)
        self.running = False
        print("再见！")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    repl = REPL()
    if "--read" in args:
        repl.mode = "read"
    repl.start()


if __name__ == "__main__":
    main()
