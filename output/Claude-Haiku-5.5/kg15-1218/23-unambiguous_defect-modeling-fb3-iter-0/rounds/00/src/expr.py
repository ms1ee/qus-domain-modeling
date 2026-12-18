"""Expression tree, runtime values, and built-in functions."""

import functools
import math
import operator


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError(f"name '{_name_of(self.body)}' is not defined")
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is the exact number of arguments, or None for variadic functions
    that require at least min_args arguments.
    """

    def __init__(self, name, fn, arity, min_args=0):
        self.name = name
        self.fn = fn
        self.arity = arity
        self.min_args = min_args

    def apply(self, args):
        if self.arity is not None:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s), got {len(args)}"
                )
        elif len(args) < self.min_args:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least "
                f"{self.min_args} argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric "
                    f"arguments, got {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


def _name_of(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operands...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(f"name '{_name_of(self.operator)}' is not defined")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"name '{_name_of(operand)}' is not defined")
            args.append(value)
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"'{fn}' is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------

def _mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


def _eq(a, b):
    return 1 if a == b else 0


def _lt(a, b):
    return 1 if a < b else 0


def _gt(a, b):
    return 1 if a > b else 0


# (name, python function, arity or None for variadic, min_args)
_PRIMITIVE_SPECS = [
    ("add", lambda *xs: sum(xs), None, 0),
    ("sub", lambda a, b: a - b, 2, 0),
    ("mul", _mul, None, 0),
    ("div", lambda a, b: a / b, 2, 0),
    ("mod", lambda a, b: a % b, 2, 0),
    ("pow", lambda a, b: math.pow(a, b), 2, 0),
    ("neg", lambda a: -a, 1, 0),
    ("abs", abs, 1, 0),
    ("max", max, None, 1),
    ("min", min, None, 1),
    ("floor", math.floor, 1, 0),
    ("ceil", math.ceil, 1, 0),
    ("round", round, 1, 0),
    ("int", int, 1, 0),
    ("float", float, 1, 0),
    ("eq", _eq, 2, 0),
    ("lt", _lt, 2, 0),
    ("gt", _gt, 2, 0),
]

global_env = {
    name: PrimitiveFunction(name, fn, arity, min_args)
    for name, fn, arity, min_args in _PRIMITIVE_SPECS
}
