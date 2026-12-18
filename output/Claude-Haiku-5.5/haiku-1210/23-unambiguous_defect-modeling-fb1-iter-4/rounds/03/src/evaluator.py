"""Evaluation of expression trees with success/failure reporting."""

import sys

from src.expr import Name, CallExpr, LambdaExpr

DEFAULT_MAX_RECURSION_DEPTH = 1000


class EvaluationError:
    """Describes why an evaluation failed."""

    def __init__(self, error_type, reason):
        self.error_type = error_type
        self.reason = reason

    def __repr__(self):
        return f"EvaluationError({self.error_type!r}, {self.reason!r})"


class EvaluationResult:
    """Outcome of an evaluation: either a value or an error."""

    def __init__(self, success, value=None, error=None):
        self.success = success
        self.value = value
        self.error = error

    @property
    def error_type(self):
        return self.error.error_type if self.error else None

    @property
    def reason(self):
        return self.error.reason if self.error else None

    @classmethod
    def ok(cls, value):
        return cls(True, value=value)

    @classmethod
    def failure(cls, error_type, reason):
        return cls(False, error=EvaluationError(error_type, reason))


def _find_undefined(expr, env, bound=frozenset()):
    """Return the name of the first unbound identifier in expr, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + expr.operands:
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class Evaluator:
    """Evaluates expressions in an environment and reports the result status."""

    def __init__(self, max_recursion_depth=DEFAULT_MAX_RECURSION_DEPTH):
        self.max_recursion_depth = max_recursion_depth
        needed = max_recursion_depth * 4 + 100
        if sys.getrecursionlimit() < needed:
            sys.setrecursionlimit(needed)

    def evaluate(self, expr, env):
        try:
            value = expr.eval(env)
        except RecursionError:
            return EvaluationResult.failure("RecursionError", "递归深度超过限制")
        except ZeroDivisionError:
            return EvaluationResult.failure("ZeroDivisionError", "除数不能为零")
        except TypeError as e:
            return EvaluationResult.failure("TypeError", str(e))
        except OverflowError:
            return EvaluationResult.failure("ValueError", "数值溢出")
        except ValueError as e:
            return EvaluationResult.failure("ValueError", str(e))
        except Exception as e:  # pragma: no cover - defensive
            return EvaluationResult.failure("RuntimeError", str(e))

        if value is None:
            name = _find_undefined(expr, env)
            if name is not None:
                return EvaluationResult.failure("NameError", f"未定义的名称 '{name}'")
            return EvaluationResult.failure("NameError", "表达式没有结果")
        return EvaluationResult.ok(value)
