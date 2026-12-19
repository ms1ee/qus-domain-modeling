"""Expression tree, runtime values, and built-in functions for PyCombinator."""

import math
import operator
from functools import reduce


def _format_number(value):
    """Format a numeric value for display; integral floats are shown without '.0'."""
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e16:
        return str(int(value))
    return str(value)


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return _format_number(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=1, max_args=None):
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
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._expected_text()} "
                f"argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A reference to a name. Evaluates to None if the name is not defined."""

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
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _fold(op):
    return lambda *xs: reduce(op, xs)


def _minus(*xs):
    if len(xs) == 1:
        return operator.neg(xs[0])
    return reduce(operator.sub, xs)


def _div(a, b):
    """True division that returns an int when both operands are ints and the division is exact."""
    if (isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool)
            and not isinstance(b, bool) and b != 0 and a % b == 0):
        return a // b
    return a / b


global_env = {
    # Operator-symbol names.
    "+": PrimitiveFunction("+", _fold(operator.add), 1, None),
    "-": PrimitiveFunction("-", _minus, 1, None),
    "*": PrimitiveFunction("*", _fold(operator.mul), 1, None),
    "/": PrimitiveFunction("/", _div, 2, 2),
    "//": PrimitiveFunction("//", operator.floordiv, 2, 2),
    "%": PrimitiveFunction("%", operator.mod, 2, 2),
    "**": PrimitiveFunction("**", operator.pow, 2, 2),
    # Word names.
    "add": PrimitiveFunction("add", _fold(operator.add), 1, None),
    "sub": PrimitiveFunction("sub", operator.sub, 2, 2),
    "mul": PrimitiveFunction("mul", _fold(operator.mul), 1, None),
    "div": PrimitiveFunction("div", _div, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2, 2),
    "neg": PrimitiveFunction("neg", operator.neg, 1, 1),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), 1, None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), 1, None),
    "sqrt": PrimitiveFunction("sqrt", math.sqrt, 1, 1),
    "floor": PrimitiveFunction("floor", math.floor, 1, 1),
    "ceil": PrimitiveFunction("ceil", math.ceil, 1, 1),
    "int": PrimitiveFunction("int", int, 1, 1),
    "float": PrimitiveFunction("float", float, 1, 1),
}
