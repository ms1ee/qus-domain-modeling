"""Expression tree, runtime values, and evaluation logic for PyCombinator."""

import math
import sys

# User-defined recursive functions consume several Python frames per call,
# so ensure the interpreter can recurse to a reasonable depth.
if sys.getrecursionlimit() < 20000:
    sys.setrecursionlimit(20000)


# ---------------------------------------------------------------------------
# Runtime values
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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    For fixed-arity functions, ``arity`` is the exact number of arguments.
    For variadic functions, ``arity`` is the minimum number of arguments.
    """

    def __init__(self, name, arity, fn, variadic=False):
        self.name = name
        self.arity = arity
        self.fn = fn
        self.variadic = variadic

    def __str__(self):
        suffix = "+" if self.variadic else ""
        return f"<primitive {self.name}/{self.arity}{suffix}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(value).__name__


def apply_value(fn, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        if fn.variadic:
            if len(args) < fn.arity:
                raise TypeError(
                    f"Invalid arguments: '{fn.name}' expects at least {fn.arity} "
                    f"argument(s), got {len(args)}"
                )
        elif len(args) != fn.arity:
            raise TypeError(
                f"Invalid arguments: '{fn.name}' expects {fn.arity} argument(s), "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{fn.name}' expects number arguments, "
                    f"got {_type_name(arg)}"
                )
        result = fn.fn(*[arg.value for arg in args])
        return Number(result)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = fn.env.copy()
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not a function")


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression AST nodes."""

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
    """A variable or function name reference."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression: operator(operand, ...)."""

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
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


def _div(a, b):
    return a / b


def _sub(a, b):
    return a - b


def _add(*args):
    total = 0
    for x in args:
        total += x
    return total


def _mul(*args):
    product = 1
    for x in args:
        product *= x
    return product


def _max(*args):
    return max(args)


def _min(*args):
    return min(args)


def _round(a, digits=None):
    if digits is None:
        return round(a)
    return round(a, int(digits))


def _sign(a):
    if a > 0:
        return 1
    if a < 0:
        return -1
    return 0


# (name, arity, function, variadic)
_BUILTINS = [
    ("add", 0, _add, True),
    ("mul", 0, _mul, True),
    ("sub", 2, _sub, False),
    ("div", 2, _div, False),
    ("mod", 2, lambda a, b: a % b, False),
    ("pow", 2, _pow, False),
    ("neg", 1, lambda a: -a, False),
    ("abs", 1, lambda a: abs(a), False),
    ("max", 1, _max, True),
    ("min", 1, _min, True),
    ("floor", 1, lambda a: math.floor(a), False),
    ("ceil", 1, lambda a: math.ceil(a), False),
    ("round", 1, _round, True),
    ("trunc", 1, lambda a: math.trunc(a), False),
    ("sign", 1, _sign, False),
    ("sqrt", 1, lambda a: math.sqrt(a), False),
    ("exp", 1, lambda a: math.exp(a), False),
    ("log", 1, lambda a: math.log(a), False),
    ("sin", 1, lambda a: math.sin(a), False),
    ("cos", 1, lambda a: math.cos(a), False),
    ("tan", 1, lambda a: math.tan(a), False),
    ("int", 1, lambda a: int(a), False),
    ("float", 1, lambda a: float(a), False),
]

global_env = {
    name: PrimitiveFunction(name, arity, fn, variadic)
    for name, arity, fn, variadic in _BUILTINS
}
