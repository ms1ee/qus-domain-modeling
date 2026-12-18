"""Evaluation of expression trees with status reporting."""

import sys


class EvaluationResult:
    """Outcome of an evaluation: success flag, value, or error message."""

    def __init__(self, success, value=None, error_message=""):
        self.success = success
        self.value = value
        self.error_message = error_message

    def __repr__(self):
        return (f"EvaluationResult(success={self.success!r}, "
                f"error_message={self.error_message!r})")


class Evaluator:
    """Evaluates expressions in an environment and reports failures."""

    def __init__(self, max_recursion_depth=1000):
        self.max_recursion_depth = max_recursion_depth

    def _fail(self, message):
        return EvaluationResult(False, error_message=message)

    def evaluate(self, expr, env):
        old_limit = sys.getrecursionlimit()
        needed = self.max_recursion_depth * 4
        if old_limit < needed:
            sys.setrecursionlimit(needed)
        try:
            value = expr.eval(env)
        except RecursionError:
            return self._fail(
                f"递归深度超过上限（{self.max_recursion_depth}）")
        except TypeError as e:
            return self._fail(f"类型错误: {e}")
        except ZeroDivisionError:
            return self._fail("除数为零")
        except (ValueError, OverflowError, ArithmeticError) as e:
            return self._fail(f"数值错误: {e}")
        except Exception as e:
            return self._fail(f"运行时错误: {e}")
        finally:
            if sys.getrecursionlimit() != old_limit:
                sys.setrecursionlimit(old_limit)

        if value is None:
            return self._fail("未定义的名称：表达式中包含未绑定的变量")
        return EvaluationResult(True, value=value)
