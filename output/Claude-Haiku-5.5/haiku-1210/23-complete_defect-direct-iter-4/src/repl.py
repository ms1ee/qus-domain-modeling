"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from .expr import Name, eval_checked, global_env
from .reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()

    def _status(self, text):
        sys.stderr.write(text + "\r")
        sys.stderr.flush()

    def _clear_status(self):
        sys.stderr.write(" " * 16 + "\r")
        sys.stderr.flush()

    def _parse(self, line):
        self._status("正在解析...")
        try:
            return read(line)
        finally:
            self._clear_status()

    def handle_line(self, line):
        """Process one line of input and return the text to display."""
        expr = self._parse(line)
        if self.read_only:
            return repr(expr)
        value = eval_checked(expr, self.env.copy())
        return str(value)

    def run(self):
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not line.strip():
                continue

            try:
                output = self.handle_line(line)
            except KeyboardInterrupt:
                self._clear_status()
                print("\n解析已被用户中断")
                continue
            except SyntaxError as e:
                print(f"语法错误: {e}")
            except NameError as e:
                print(f"名称错误: {e}")
            except TypeError as e:
                print(f"类型错误: {e}")
            except ZeroDivisionError as e:
                print(f"数学错误: {e}")
            except RecursionError:
                print("递归深度超出限制")
            except Exception as e:
                print(f"运行时错误: {type(e).__name__}: {e}")
            else:
                print(output)


def main(argv):
    sys.setrecursionlimit(10000)
    repl = REPL()
    if "--read" in argv:
        repl.read_only = True
        repl.prompt = "PyCombinator(read)> "
    repl.run()


if __name__ == "__main__":
    main(sys.argv[1:])
