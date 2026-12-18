"""Expression tree, values, and evaluation for PyCombinator."""

import math
import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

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


def _describe(value) -> str:
    if isinstance(value, Number):
        return f"number {value}"
    if isinstance(value, PrimitiveFunction):
        return f"primitive function {value.name}"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    return type(value).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity: exact number of arguments, or None for one or more arguments.
    """

    def __init__(self, name: str, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def call(self, args: list) -> Value:
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {_describe(arg)}"
                )
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least one argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function together with the environment it captured."""

    def __init__(self, parameters: list, body, env: dict):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def call(self, args: list):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def apply_value(fn, args: list):
    """Call a function value with a list of argument values."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.call(args)
    raise TypeError(f"Invalid arguments: {fn} is not callable")


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression nodes."""

    def eval(self, env: dict):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env: dict):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name."""

    def __init__(self, string: str):
        self.string = string

    def eval(self, env: dict):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env: dict):
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env: dict):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

global_env = {
    "add": PrimitiveFunction("add", lambda *xs: sum(xs), None),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", lambda *xs: math.prod(xs), None),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), None),
}
