"""Expression tree, values, built-in functions and evaluation."""

import math


class Value:
    """Base class of all runtime values."""

    type_name = "value"


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _arity_ok(arity, count):
    if arity is None:
        return count >= 1
    if isinstance(arity, tuple):
        return count in arity
    return count == arity


def _arity_text(arity):
    if arity is None:
        return "at least 1"
    if isinstance(arity, tuple):
        return " or ".join(str(a) for a in arity)
    return str(arity)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    type_name = "primitive function"

    def __init__(self, name, arity, function):
        self.name = name
        self.arity = arity
        self.function = function

    def apply(self, args):
        if not _arity_ok(self.arity, len(args)):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {_arity_text(self.arity)} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {arg.type_name}"
                )
        return Number(self.function(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function closing over its defining environment."""

    type_name = "lambda function"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return evaluate(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal. Its repr is the Python repr of the number read."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return repr(self.value)


class Name(Expr):
    """A name reference. eval returns None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate an expression and guarantee a non-None Value.

    Raises NameError for undefined names.
    """
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression refers to an undefined name")
    return value


def _sub(*a):
    return -a[0] if len(a) == 1 else a[0] - a[1]


_ADD = (2, lambda a, b: a + b)
_SUB = ((1, 2), _sub)
_MUL = (2, lambda a, b: a * b)
_DIV = (2, lambda a, b: a / b)
_FLOORDIV = (2, lambda a, b: a // b)
_MOD = (2, lambda a, b: a % b)
_POW = (2, lambda a, b: a ** b)
_NEG = (1, lambda a: -a)

_BUILTIN_SPECS = {
    # Infix operator symbols
    "+": _ADD,
    "-": _SUB,
    "*": _MUL,
    "/": _DIV,
    "//": _FLOORDIV,
    "%": _MOD,
    "**": _POW,
    # Addition / subtraction
    "add": _ADD,
    "plus": _ADD,
    "sub": (2, lambda a, b: a - b),
    "subtract": (2, lambda a, b: a - b),
    "minus": (2, lambda a, b: a - b),
    # Multiplication / division
    "mul": _MUL,
    "mult": _MUL,
    "multiply": _MUL,
    "times": _MUL,
    "div": _DIV,
    "divide": _DIV,
    "truediv": _DIV,
    "quotient": _FLOORDIV,
    "floordiv": _FLOORDIV,
    "idiv": _FLOORDIV,
    # Modulo
    "mod": _MOD,
    "modulo": _MOD,
    "remainder": _MOD,
    # Power
    "pow": _POW,
    "power": _POW,
    "expt": _POW,
    # Unary
    "neg": _NEG,
    "negate": _NEG,
    "abs": (1, lambda a: abs(a)),
    "absolute": (1, lambda a: abs(a)),
    # Extremes
    "max": (None, lambda *a: max(a)),
    "min": (None, lambda *a: min(a)),
    # Conversions and other math
    "floor": (1, lambda a: math.floor(a)),
    "ceil": (1, lambda a: math.ceil(a)),
    "round": (1, lambda a: round(a)),
    "sqrt": (1, lambda a: math.sqrt(a)),
    "int": (1, lambda a: int(a)),
    "float": (1, lambda a: float(a)),
}

global_env = {
    _name: PrimitiveFunction(_name, _arity, _fn)
    for _name, (_arity, _fn) in _BUILTIN_SPECS.items()
}
