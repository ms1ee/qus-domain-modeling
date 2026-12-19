"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None


def _format_error(label, error):
    """Format an error with its Chinese label, Python class name and message."""
    return f"{label} ({type(error).__name__}): {error}"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False, history_enabled=True):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.debug_mode = debug
        self.history_enabled = history_enabled
        self.is_parsing = False
        self.global_env = global_env.copy()

    def parse(self, text):
        """Parse text into an expression, tracking parsing status."""
        self.is_parsing = True
        try:
            return read(text)
        finally:
            self.is_parsing = False

    def process_line(self, text):
        """Process one line of input and return the output text (or None)."""
        text = text.strip()
        if not text:
            return None
        try:
            expr = self.parse(text)
        except SyntaxError as error:
            return _format_error("语法错误", error)

        if self.read_only:
            return repr(expr)

        prefix = f"[debug] {expr!r}\n" if self.debug_mode else ""
        try:
            value = expr.eval(self.global_env)
        except NameError as error:
            return prefix + _format_error("名称错误", error)
        except TypeError as error:
            return prefix + _format_error("类型错误", error)
        except (ArithmeticError, ValueError) as error:
            return prefix + _format_error("数值错误", error)
        except RecursionError as error:
            return prefix + _format_error("递归错误", error)
        except Exception as error:
            return prefix + _format_error("运行时错误", error)

        if value is None:
            return prefix + "名称错误 (NameError): 未定义的变量"
        return prefix + str(value)

    def _banner(self):
        mode = "只读解析模式" if self.read_only else "交互模式"
        return f"PyCombinator 解释器 ({mode})，按 Ctrl-D 或 Ctrl-C 退出。"

    def run(self):
        """Start the interactive loop until the user exits."""
        print(self._banner())
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                output = self.process_line(line)
            except KeyboardInterrupt:
                print("\n已中断")
                continue
            if output is not None:
                print(output)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    valid = ("--read", "--debug")
    unknown = [arg for arg in args if arg not in valid]
    if unknown:
        print(f"无效参数: {' '.join(unknown)}", file=sys.stderr)
        return 2
    REPL(read_only="--read" in args, debug="--debug" in args).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
