"""Expression tree nodes, runtime values, and built-in functions."""

import operator
import sys
from functools import reduce

# Evaluating recursive lambdas consumes several Python frames per call level,
# so the default recursion limit is too small for ordinary recursive programs.
_MIN_RECURSION_LIMIT = 10000
if sys.getrecursionlimit() < _MIN_RECURSION_LIMIT:
    sys.setrecursionlimit(_MIN_RECURSION_LIMIT)


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""


def _coerce_arguments(args):
    """Convert raw Python numbers to Number values; reject other non-Values."""
    result = []
    for arg in args:
        if isinstance(arg, Value):
            result.append(arg)
        elif isinstance(arg, (int, float)) and not isinstance(arg, bool):
            result.append(Number(arg))
        else:
            raise TypeError(f"Invalid arguments: unsupported argument {arg!r}")
    return result


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        """Apply the function to a list of Value arguments."""
        args = _coerce_arguments(args)
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._expected_text()} "
                f"argument(s), got {count}"
            )
        if not all(isinstance(arg, Number) for arg in args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' requires numeric arguments"
            )
        return Number(self.fn(*[arg.value for arg in args]))

    def __call__(self, *args):
        return self.apply(list(args))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaValue(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        """Apply the closure to a list of Value arguments."""
        args = _coerce_arguments(args)
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __call__(self, *args):
        return self.apply(list(args))

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaValue({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name reference."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(fn, (PrimitiveFunction, LambdaValue)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaValue(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _add(*xs):
    return reduce(operator.add, xs)


def _sub(a, b):
    return operator.sub(a, b)


def _mul(*xs):
    return reduce(operator.mul, xs)


def _truediv(a, b):
    return operator.truediv(a, b)


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", _add, 2, None),
    "sub": PrimitiveFunction("sub", _sub, 2, 2),
    "mul": PrimitiveFunction("mul", _mul, 2, None),
    "truediv": PrimitiveFunction("truediv", _truediv, 2, 2),
    "abs": PrimitiveFunction("abs", _abs, 1, 1),
    "max": PrimitiveFunction("max", _max, 1, None),
    "min": PrimitiveFunction("min", _min, 1, None),
}
