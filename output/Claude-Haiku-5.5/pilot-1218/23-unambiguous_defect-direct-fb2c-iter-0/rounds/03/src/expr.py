"""Expression tree, runtime values, evaluator and built-in functions."""

import functools
import math
import operator


class Value:
    """Base class for all runtime values."""


def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return evaluate(self.body, local_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"got {_describe(arg)}"
                )
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), "
                f"got {count}"
            )
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as exc:
            raise TypeError(f"Invalid arguments for '{self.name}': {exc}") from exc
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class for expression tree nodes."""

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
    """A variable or function name. Evaluates to None if undefined."""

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
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {_describe(fn)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression, raising NameError if a name is undefined."""
    value = expr.eval(env)
    if value is None:
        name = getattr(expr, 'string', None)
        raise NameError(f"name '{name}' is not defined")
    return value


def _sub(x, *rest):
    if not rest:
        return -x
    return functools.reduce(operator.sub, rest, x)


def _add(*xs):
    return sum(xs)


def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _div(a, b):
    return a / b


def _neg(x):
    return -x


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


def _round(x, n=None):
    if n is None:
        return round(x)
    return round(x, int(n))


_PRIMITIVES = [
    ("add", _add, 0, None),
    ("sub", _sub, 1, None),
    ("mul", _mul, 0, None),
    ("truediv", _div, 2, 2),
    ("div", _div, 2, 2),
    ("floordiv", operator.floordiv, 2, 2),
    ("mod", operator.mod, 2, 2),
    ("pow", operator.pow, 2, 2),
    ("neg", _neg, 1, 1),
    ("abs", abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
    ("round", _round, 1, 2),
    ("sqrt", math.sqrt, 1, 1),
    # Operator symbols as built-in names.
    ("+", _add, 0, None),
    ("-", _sub, 1, None),
    ("*", _mul, 0, None),
    ("/", _div, 2, 2),
    ("//", operator.floordiv, 2, 2),
    ("%", operator.mod, 2, 2),
    ("**", operator.pow, 2, 2),
]

global_env = {
    name: PrimitiveFunction(name, fn, lo, hi)
    for name, fn, lo, hi in _PRIMITIVES
}
