"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()

    def handle_line(self, line):
        """Process one line of user input, printing the result or an error."""
        try:
            # Parsing status goes to stderr so stdout only carries results.
            print("解析中...", file=sys.stderr, flush=True)
            expr = read(line)
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                if isinstance(expr, Name):
                    print(
                        f"错误 (NameError): 未定义的名称 '{expr.string}' "
                        f"(name '{expr.string}' is not defined)"
                    )
                else:
                    print("错误 (NameError): 未定义的名称 (undefined name)")
                return
            print(value)
        except KeyboardInterrupt:
            print("\n已中断当前输入 (interrupted)")
        except SyntaxError as e:
            print(f"语法错误 (SyntaxError): {e}")
        except NameError as e:
            print(f"名称错误 (NameError): {e}")
        except TypeError as e:
            print(f"类型错误 (TypeError): {e}")
        except ZeroDivisionError:
            print("运算错误 (ZeroDivisionError): 除数不能为零 (division by zero)")
        except RecursionError:
            print("递归错误 (RecursionError): 递归深度超出限制 (maximum recursion depth exceeded)")
        except ValueError as e:
            print(f"数值错误 (ValueError): {e}")
        except Exception as e:
            print(f"运行时错误 (RuntimeError): {e}")

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        if self.read_only:
            print("PyCombinator 只读调试模式：输入表达式将显示其 Python 表示 (Ctrl-D/Ctrl-C 退出)")
        else:
            print("PyCombinator 交互环境 (Ctrl-D/Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            if not line.strip():
                continue
            if line.strip() in ("exit", "quit"):
                break
            self.handle_line(line)


def main(argv=None):
    """Entry point for `python -m src.repl [--read]`."""
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in args:
        if arg == "--read":
            repl.read_only = True
            repl.prompt = "PyCombinator(read)> "
        else:
            print(f"未知参数: '{arg}'。用法: python -m src.repl [--read]")
            return 2
    sys.setrecursionlimit(10000)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
