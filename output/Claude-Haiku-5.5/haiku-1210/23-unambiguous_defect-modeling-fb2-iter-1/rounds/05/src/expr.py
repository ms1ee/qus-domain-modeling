"""Expression tree, runtime values, and built-in functions for PyCombinator."""

import functools
import math
import operator


def _type_name(value):
    return getattr(value, "type_name", type(value).__name__)


class Value:
    """Base class of all runtime values."""

    type_name = "value"

    def __str__(self):
        raise NotImplementedError


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        v = self.value
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is None for variadic functions; the implementation validates the count.
    """

    type_name = "primitive function"

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity is not None and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), "
                f"but got {len(args)}"
            )
        return self.fn(*args)

    def __str__(self):
        arity = "*" if self.arity is None else self.arity
        return f"<primitive {self.name}/{arity}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    type_name = "lambda function"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env
        self.arity = len(self.parameters)

    def apply(self, args):
        if len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: lambda expects {self.arity} argument(s), "
                f"but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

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
    """A variable or function name."""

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
        op = self.operator.eval(env)
        if op is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(op, (PrimitiveFunction, LambdaFunction)):
            return op.apply(args)
        raise TypeError(f"Invalid arguments: {_type_name(op)} is not callable")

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


def _make_numeric(name, arity, fn):
    def apply_numeric(*args):
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{name}' expects number arguments, "
                    f"but got {_type_name(arg)}"
                )
            values.append(arg.value)
        return Number(fn(*values))

    return PrimitiveFunction(name, arity, apply_numeric)


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


def _div(a, b):
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _fold(name, op):
    def folded(*values):
        if not values:
            raise TypeError(f"Invalid arguments: '{name}' needs at least one argument")
        return functools.reduce(op, values)

    return folded


def _extremum(name, fn):
    def chosen(*values):
        if not values:
            raise TypeError(f"Invalid arguments: '{name}' needs at least one argument")
        return fn(*values)

    return chosen


def _minus(*values):
    if len(values) == 1:
        return -values[0]
    if len(values) == 2:
        return values[0] - values[1]
    raise TypeError("Invalid arguments: '-' expects 1 or 2 arguments")


_BUILTIN_SPECS = [
    # Symbolic operators
    ("+", None, _fold("+", operator.add)),
    ("-", None, _minus),
    ("*", None, _fold("*", operator.mul)),
    ("/", 2, _div),
    ("//", 2, operator.floordiv),
    ("%", 2, operator.mod),
    ("**", 2, _pow),
    # Named arithmetic
    ("add", None, _fold("add", operator.add)),
    ("sub", 2, operator.sub),
    ("mul", None, _fold("mul", operator.mul)),
    ("div", 2, _div),
    ("floordiv", 2, operator.floordiv),
    ("mod", 2, operator.mod),
    ("pow", 2, _pow),
    ("neg", 1, operator.neg),
    ("abs", 1, abs),
    ("max", None, _extremum("max", max)),
    ("min", None, _extremum("min", min)),
    # Conversion and math
    ("int", 1, int),
    ("float", 1, float),
    ("floor", 1, math.floor),
    ("ceil", 1, math.ceil),
    ("sqrt", 1, math.sqrt),
]

# English-word aliases for the same built-in functions.
_ALIASES = {
    "subtract": "sub",
    "multiply": "mul",
    "divide": "div",
    "truediv": "div",
    "floor_divide": "floordiv",
    "modulo": "mod",
    "power": "pow",
    "negate": "neg",
    "absolute": "abs",
    "maximum": "max",
    "minimum": "min",
    "plus": "+",
    "minus": "-",
    "times": "*",
    "quotient": "//",
    "remainder": "%",
    "exp": "**",
}

global_env = {name: _make_numeric(name, arity, fn) for name, arity, fn in _BUILTIN_SPECS}
for _alias, _target in _ALIASES.items():
    global_env[_alias] = global_env[_target]
global_env["pi"] = Number(math.pi)
global_env["e"] = Number(math.e)
