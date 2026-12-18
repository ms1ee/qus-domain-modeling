"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history = []

    def process(self, line):
        """Parse and (unless read-only) evaluate one input line.

        Returns the text to display, or None if there is nothing to show.
        """
        text = line.strip()
        if not text:
            return None
        self.history.append(text)

        try:
            expr = read(text)
        except SyntaxError as e:
            return f"语法错误: {e}"
        except KeyboardInterrupt:
            return "解析已被用户中断。"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            return "求值已被用户中断。"
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError:
            return "运行时错误: 除数为零"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except Exception as e:
            return f"运行时错误: {type(e).__name__}: {e}"

        if value is None:
            return "名称错误: 表达式包含未定义的名称"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        if self.read_only:
            print("PyCombinator 只读模式：输入表达式后将显示其 repr 表示。")
        else:
            print("PyCombinator 解释器（Ctrl-D 或 Ctrl-C 退出）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            output = self.process(line)
            if output is not None:
                print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    repl = REPL(read_only=read_only)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
