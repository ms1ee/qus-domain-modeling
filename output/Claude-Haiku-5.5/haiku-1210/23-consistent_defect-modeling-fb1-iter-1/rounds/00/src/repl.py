"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

from src.expr import global_env, Number, LambdaFunction, PrimitiveFunction
from src.reader import read


def _setup_history():
    """Enable line editing and history if the readline module is available."""
    try:
        import readline  # noqa: F401
        return True
    except ImportError:
        return False


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, LambdaFunction):
        return f"<lambda({', '.join(value.parameters)})>"
    if isinstance(value, PrimitiveFunction):
        return f"<primitive {value.name}>"
    return repr(value)


class REPL:
    """Interactive environment for entering and evaluating expressions."""

    def __init__(self, read_only=False, prompt="> "):
        self.prompt = prompt
        self.read_only_mode = read_only
        self.history_enabled = _setup_history()

    def run(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C."""
        mode = "只读调试模式" if self.read_only_mode else "交互模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)
        print("再见！")

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断。")
            return

        if self.read_only_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("\n求值已被用户中断。")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except NameError as error:
            print(f"运行时错误: 未定义的名字 ({error})")
            return
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except ZeroDivisionError as error:
            print(f"运行时错误: 除数为零 ({error})")
            return
        except Exception as error:
            print(f"运行时错误: {error}")
            return

        if value is None:
            print("错误: 表达式中包含未定义的名字")
        else:
            print(format_value(value))


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互环境")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：仅显示表达式的 repr 表示",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main(sys.argv[1:])
