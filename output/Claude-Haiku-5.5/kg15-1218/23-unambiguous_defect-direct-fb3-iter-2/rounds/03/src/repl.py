"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


class REPL:
    """The interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...            "
        self.read_only = read_only
        self.env = global_env.copy()

    def _is_incomplete(self, text):
        try:
            read(text)
            return False
        except SyntaxError as e:
            return str(e) == "Incomplete expression"

    def read_input(self):
        """Read one complete input (possibly over several lines).

        Returns None for blank input. EOFError and KeyboardInterrupt propagate.
        """
        lines = []
        prompt = self.prompt
        while True:
            line = input(prompt)
            lines.append(line)
            text = "\n".join(lines)
            if not text.strip():
                return None
            if not self._is_incomplete(text):
                return text
            prompt = self.continuation_prompt

    def evaluate(self, text):
        """Parse and (unless in read-only mode) evaluate text.

        Returns the message to display.
        """
        try:
            expr = read(text)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError as e:
            return f"数学错误: 除数不能为零 ({e})"
        except (ValueError, OverflowError) as e:
            return f"数值错误: {e}"
        except RecursionError:
            return "递归深度超出限制"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            if isinstance(expr, Name):
                return f"名称错误: 未定义的名称 '{expr.string}'"
            return "名称错误: 表达式包含未定义的名称"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        if self.read_only:
            print("PyCombinator 只读调试模式：显示表达式的 repr。")
        else:
            print("欢迎使用 PyCombinator 解释器。按 Ctrl-C 或 Ctrl-D 退出。")
        while True:
            try:
                text = self.read_input()
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if text is None:
                continue
            try:
                output = self.evaluate(text)
            except KeyboardInterrupt:
                output = "已中断当前解析/计算"
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：输入表达式后显示其 Python repr，不求值",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
