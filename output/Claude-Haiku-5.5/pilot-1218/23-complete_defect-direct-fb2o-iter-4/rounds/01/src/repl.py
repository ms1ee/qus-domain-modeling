"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import (
    global_env,
    Number,
    PrimitiveProc,
    LambdaProc,
    find_undefined_name,
)


def format_value(value):
    """Return a user-friendly string for a runtime value."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, PrimitiveProc):
        return f"<内置函数 {value.name}>"
    if isinstance(value, LambdaProc):
        return f"<匿名函数 lambda {', '.join(value.parameters)}>"
    return str(value)


class REPL:
    """Read-eval-print loop."""

    def __init__(self, prompt="PyCombinator> ", read_only=False):
        self.prompt = prompt
        self.read_only = read_only
        self.env = global_env.copy()

    def process(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"
        if self.read_only:
            return repr(expr)
        missing = find_undefined_name(expr, self.env)
        if missing is not None:
            return f"名称错误: 未定义的名称 '{missing}'"
        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError:
            return "数学错误: 除数不能为零"
        except RecursionError:
            return "运行时错误: 递归深度超过限制"
        except Exception as e:
            return f"运行时错误: {e}"
        if value is None:
            return "求值失败: 表达式中存在未定义的名称"
        return format_value(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        if self.read_only:
            print("PyCombinator 只读调试模式 (输入表达式查看其 Python 表示, Ctrl-D 退出)")
        else:
            print("PyCombinator 解释器 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")
                continue
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式环境")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式: 显示表达式的 Python repr 表示",
    )
    args = parser.parse_args(argv)
    repl = REPL(read_only=args.read)
    repl.run()


if __name__ == "__main__":
    main()
