"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither in env nor bound, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | set(expr.parameters))
    return None


def _print_error(message):
    """Write a formatted error message to standard error."""
    print(message, file=sys.stderr, flush=True)


def _format_syntax_error(message):
    return f"语法错误 (SyntaxError): {message}"


def _format_type_error(message):
    return f"类型错误 (TypeError): {message}"


def _format_runtime_error(message):
    return f"运算错误 (RuntimeError): {message}"


def _format_eval_failure(message):
    return f"求值失败 (EvaluationError): {message}"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def execute(self, expr):
        """Evaluate a parsed expression and print the result or an error."""
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except TypeError as e:
            _print_error(_format_type_error(str(e)))
            return
        except ZeroDivisionError:
            _print_error(_format_runtime_error("除数为零 (division by zero)"))
            return
        except RecursionError:
            _print_error(
                _format_runtime_error("递归深度超出限制 (maximum recursion depth exceeded)")
            )
            return
        except KeyboardInterrupt:
            _print_error("\n已中断求值 (evaluation interrupted)")
            return
        if value is None:
            name = _find_undefined(expr, self.env)
            if name is not None:
                _print_error(
                    _format_eval_failure(f"未定义的名称 '{name}' (undefined name '{name}')")
                )
            else:
                _print_error(_format_eval_failure("表达式包含无效的调用 (invalid call)"))
        else:
            print(value)

    def _report_pending(self, pending):
        """Report the syntax error for an input that was never completed."""
        source = "\n".join(pending)
        try:
            read(source)
        except SyntaxError as e:
            _print_error(_format_syntax_error(str(e)))
        else:
            _print_error(_format_syntax_error("Incomplete expression"))

    def run(self):
        """Start the interactive loop until the user exits."""
        mode = "读取模式（仅显示表达式的 repr）" if self.read_only else "求值模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                if pending:
                    self._report_pending(pending)
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    _print_error("已取消当前输入 (input cancelled)")
                    continue
                break

            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)
            try:
                expr = read(source)
            except SyntaxError as e:
                if str(e) == "Incomplete expression":
                    continue
                _print_error(_format_syntax_error(str(e)))
                pending = []
                continue
            pending = []
            self.execute(expr)


def main(argv=None):
    """Command-line entry point."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg in ("--read", "-r"):
            read_only = True
        else:
            _print_error(f"无效参数: {arg}")
            _print_error("用法: python -m src.repl [--read]")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
