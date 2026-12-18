"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Name

try:
    import readline  # noqa: F401  (enables line editing and history)
    _HAS_READLINE = True
except ImportError:
    _HAS_READLINE = False


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "> "
        self.readOnlyMode = read_only
        self.historyEnabled = _HAS_READLINE
        self.debugMode = debug
        self.isParsing = False
        self.interrupted = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        print("PyCombinator 解释器")
        if self.readOnlyMode:
            print("只读模式：显示表达式的 Python 表示。")
        print("输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            text = line.strip()
            if not text:
                continue
            if text in ("exit", "quit"):
                break
            try:
                self.handle_line(text)
            except KeyboardInterrupt:
                self.interrupted = True
                print("\n解析已中断。")
                self.interrupted = False

    def parse(self, text):
        """Parse one expression from text, tracking the parsing status."""
        self.isParsing = True
        try:
            if self.debugMode:
                print("正在解析...")
            return read(text)
        finally:
            self.isParsing = False

    def handle_line(self, text):
        """Process one line of user input and print the outcome."""
        try:
            expr = self.parse(text)
            if self.readOnlyMode:
                print(repr(expr))
                return
            if self.debugMode:
                print(f"[debug] {expr!r}")
            value = expr.eval(self.env)
            if value is None:
                name = expr.string if isinstance(expr, Name) else repr(expr)
                raise NameError(f"Undefined name: {name}")
            print(self.format_value(value))
        except SyntaxError as exc:
            self._report("语法错误", exc)
        except NameError as exc:
            self._report("未定义的名称", exc)
        except TypeError as exc:
            self._report("类型错误", exc)
        except ZeroDivisionError as exc:
            self._report("除零错误", exc)
        except RecursionError as exc:
            self._report("递归深度超出限制", exc)
        except Exception as exc:
            self._report("运行时错误", exc)

    def format_value(self, value):
        """Return the display form of a runtime value."""
        return str(value)

    def _report(self, label, exc):
        print(f"{label}: {exc}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL(read_only="--read" in args, debug="--debug" in args)
    repl.run()


if __name__ == "__main__":
    main()
