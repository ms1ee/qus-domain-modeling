"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

from src.buffer import Buffer
from src.expr import global_env
from src.reader import tokenize, parse


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False, debug=False, history=True):
        self.prompt = "PyCombinator> "
        self.read_only_mode = read_only
        self.debug_mode = debug
        self.history_enabled = history
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        if self.history_enabled:
            try:
                import readline  # noqa: F401  (enables history and line editing)
            except ImportError:
                pass
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only_mode:
            print("只读模式：将显示输入表达式的 repr 形式。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            self.process_line(line)
        print("再见！")

    def process_line(self, line):
        """Process one line of user input and print the result or error."""
        if not line.strip():
            return
        try:
            self._execute(line)
        except KeyboardInterrupt:
            print("\n已中断当前输入的处理。")
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
        except RecursionError:
            print("运行时错误: 递归深度超出限制。")
        except (ValueError, ArithmeticError) as e:
            print(f"数值错误: {e}")
        except Exception as e:
            print(f"运行时错误: {e}")

    def _execute(self, line):
        src = Buffer(tokenize(line))
        if src.is_empty():
            return
        if self.debug_mode:
            print("[正在解析...]")
        expr = parse(src)
        if src.current() is not None:
            raise SyntaxError(f"多余的输入 '{src.current()}'")

        if self.read_only_mode:
            print(repr(expr))
            return

        if self.debug_mode:
            print(f"[表达式] {expr!r}")
        value = expr.eval(dict(self.env))
        if value is None:
            print("错误: 存在未定义的名称，或表达式无法求值。")
            return
        if self.debug_mode:
            print(f"[值] {value!r}")
        print(str(value))


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读模式：输出表达式的 repr 形式")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式：显示解析与求值的详细信息")
    parser.add_argument("--no-history", action="store_true",
                        help="禁用历史记录与命令行编辑")
    args = parser.parse_args(argv)

    sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))
    REPL(read_only=args.read, debug=args.debug, history=not args.no_history).run()


if __name__ == "__main__":
    main()
