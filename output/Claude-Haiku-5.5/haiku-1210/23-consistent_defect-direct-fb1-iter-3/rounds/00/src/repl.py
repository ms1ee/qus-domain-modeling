"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from .reader import read
from .expr import global_env, Name


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def evaluate(self, line):
        """Process one line of input and return the text to display (or None)."""
        if not line.strip():
            return None

        print("正在解析...")
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"
        except KeyboardInterrupt:
            return "已中断解析"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            return "已中断执行"
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError:
            return "运算错误: 除数不能为零"
        except RecursionError:
            return "运行错误: 递归层数过深"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            if isinstance(expr, Name):
                return f"名称错误: 未定义的名称 '{expr.string}'"
            return "名称错误: 表达式结果未定义"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            output = self.evaluate(line)
            if output is not None:
                print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == '--read':
            read_only = True
        else:
            print(f"未知参数: {arg}  (可用参数: --read)")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
