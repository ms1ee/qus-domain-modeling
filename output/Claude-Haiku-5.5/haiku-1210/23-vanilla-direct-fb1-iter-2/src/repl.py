"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Value, global_env
from src.reader import read


class REPL:
    """The interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until EOF or interrupt."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            line = line.strip()
            if not line:
                continue
            if line in ("exit", "quit"):
                break
            self.handle_line(line)

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("解析已中断")
            return
        except Exception as e:
            print(f"解析错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("求值已中断")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"求值错误: 除数为零 ({e})")
            return
        except RecursionError:
            print("求值错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"求值错误: {e}")
            return

        if value is None:
            print("求值失败: 表达式中存在未定义的名称或无效的调用")
        elif isinstance(value, Value):
            print(value)
        else:
            print(repr(value))


def main(argv=None):
    """Entry point for `python -m src.repl [--read]`."""
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    if "--read" in args:
        repl.read_only = True
    repl.start()


if __name__ == "__main__":
    main()
