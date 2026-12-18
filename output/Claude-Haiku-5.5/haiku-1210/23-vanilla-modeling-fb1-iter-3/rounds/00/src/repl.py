"""Interactive read-eval-print loop for PyCombinator."""

import argparse

from src.expr import Closure, Number, Primitive, global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history when available)
    _READLINE_AVAILABLE = True
except ImportError:
    _READLINE_AVAILABLE = False


def format_value(value):
    """Return the display form of a runtime value."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, Closure):
        return f"<lambda({', '.join(value.parameters)})>"
    if isinstance(value, Primitive):
        return f"<primitive {value.name}>"
    return str(value)


class REPL:
    """Interactive environment for entering and evaluating expressions."""

    def __init__(self, prompt="> ", read_only=False, debug=False, history_enabled=None):
        self.prompt = prompt
        self.read_only = read_only
        self.debug_mode = debug
        if history_enabled is None:
            history_enabled = _READLINE_AVAILABLE
        self.history_enabled = history_enabled

    def evaluate_line(self, line):
        """Process one line of input and return the text to display (or None)."""
        text = line.strip()
        if not text:
            return "输入无效：请输入一个表达式。"

        try:
            expr = read(text)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        prefix = f"[debug] {expr!r}\n" if self.debug_mode else ""

        try:
            value = expr.eval(global_env.copy())
        except TypeError as e:
            return prefix + f"类型错误: {e}"
        except RecursionError:
            return prefix + "运行时错误: 递归深度超出限制"
        except Exception as e:
            return prefix + f"运行时错误: {type(e).__name__}: {e}"

        if value is None:
            return prefix + "错误: 表达式引用了未定义的名称或无法求值"
        return prefix + format_value(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        if self.read_only:
            print("只读模式：显示每个表达式的 repr 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                output = self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n解析已中断。")
                continue
            if output:
                print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument("--read", action="store_true", help="只读模式：显示表达式的 repr")
    parser.add_argument("--debug", action="store_true", help="调试模式：显示表达式的 repr 与结果")
    args = parser.parse_args(argv)
    REPL(read_only=args.read, debug=args.debug).run()


if __name__ == "__main__":
    main()
