"""Interactive read-eval-print loop for PyCombinator."""

import re
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env, Name
from src.reader import read

_ASSIGN_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)\s*(.+)", re.S)

WELCOME = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
READ_WELCOME = "PyCombinator 解析调试模式 (--read)，按 Ctrl-D 或 Ctrl-C 退出"


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.env = global_env.copy()
        self.read_only = False

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D."""
        print(READ_WELCOME if self.read_only else WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断 (Interrupted)")
            except SyntaxError as e:
                print(f"语法错误 (SyntaxError): {e}")
            except NameError as e:
                print(f"名称错误 (NameError): {e}")
            except TypeError as e:
                print(f"类型错误 (TypeError): {e}")
            except ZeroDivisionError as e:
                print(f"数学错误 (ZeroDivisionError): {e}")
            except RecursionError:
                print("递归错误 (RecursionError): 递归深度超出限制")
            except Exception as e:
                print(f"运行错误 (RuntimeError): {e}")

    def process(self, line):
        """Handle one line of user input."""
        if self.read_only:
            print(repr(read(line)))
            return
        stripped = line.strip()
        match = _ASSIGN_RE.fullmatch(stripped)
        if match:
            name, rhs = match.group(1), match.group(2)
            if name == "lambda":
                raise SyntaxError("'lambda' is a keyword and cannot be assigned")
            self.env[name] = self.evaluate(rhs)
        else:
            print(self.evaluate(stripped))

    def evaluate(self, text):
        """Parse and evaluate text, returning the resulting Value."""
        expr = read(text)
        value = expr.eval(self.env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"name '{expr.string}' is not defined")
            raise NameError("undefined name")
        return value


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in args:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"无效参数 (Invalid argument): {arg}")
            print("用法 (Usage): python -m src.repl [--read]")
            return 1
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
