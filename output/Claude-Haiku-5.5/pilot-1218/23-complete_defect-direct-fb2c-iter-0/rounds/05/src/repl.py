"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: display repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import eval_strict, global_env
from src.reader import read

WELCOME = (
    "欢迎使用 PyCombinator 解释器。输入表达式后按回车执行，"
    "按 Ctrl-D 或 Ctrl-C 退出。"
)
INCOMPLETE_MESSAGE = "Incomplete expression"


class REPL:
    """Read-eval-print loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _is_incomplete(self, text):
        """Return True if the text is a prefix of a valid expression."""
        try:
            read(text)
            return False
        except SyntaxError as e:
            return str(e) == INCOMPLETE_MESSAGE

    def _read_text(self):
        """Read one complete expression (possibly over several lines).

        Returns the text, or None if the input was blank or was cancelled.
        Raises EOFError or KeyboardInterrupt when the user asks to exit
        at the main prompt.
        """
        lines = []
        prompt = self.prompt
        while True:
            try:
                line = input(prompt)
            except EOFError:
                if lines:
                    # Input ended mid-expression: report it as an error.
                    return "\n".join(lines)
                raise
            except KeyboardInterrupt:
                if lines:
                    # Cancel the partial expression and return to the main prompt.
                    print("\n已取消输入")
                    return None
                raise
            if not lines and not line.strip():
                return None
            lines.append(line)
            text = "\n".join(lines)
            if not self._is_incomplete(text):
                return text
            prompt = self.continuation_prompt

    def _parse(self, text):
        """Parse the text, displaying the parsing status on stderr."""
        print("解析中…", file=sys.stderr, flush=True)
        return read(text)

    def _execute(self, text):
        """Parse and (unless read-only) evaluate the text; return the output string."""
        expr = self._parse(text)
        if self.read_only:
            return repr(expr)
        value = eval_strict(expr, self.env)
        return str(value)

    def run(self):
        """Start the interactive loop until the user exits."""
        print(WELCOME)
        while True:
            try:
                text = self._read_text()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                break
            if text is None:
                continue
            try:
                print(self._execute(text))
            except KeyboardInterrupt:
                print("\n已中断解析或执行")
            except SyntaxError as e:
                print(f"输入错误（语法错误 / SyntaxError）：{e}")
            except NameError as e:
                print(f"输入错误（名称错误 / NameError）：{e}")
            except TypeError as e:
                print(f"输入错误（类型不匹配 / TypeError）：{e}")
            except ZeroDivisionError as e:
                print(f"运行错误（数学错误 / ZeroDivisionError）：{e}")
            except RecursionError:
                print("运行错误（递归深度过大 / RecursionError）")
            except Exception as e:  # keep the REPL alive on unexpected failures
                print(f"运行错误（{type(e).__name__}）：{e}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    unknown = [a for a in args if a != "--read"]
    if unknown:
        print(f"输入错误：未知参数 {' '.join(unknown)}")
        print("用法：python -m src.repl [--read]")
        return 2
    REPL(read_only="--read" in args).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
