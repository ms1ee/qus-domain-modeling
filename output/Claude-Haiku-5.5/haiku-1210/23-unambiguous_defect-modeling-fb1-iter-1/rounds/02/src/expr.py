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
    """A built-in function implemented in Python."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def __str__(self):
        return f"<primitive {self.name}/{self.arity}>"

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
        if len(args) != fn.arity:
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

def _int(a):
    return int(a)


def _float(a):
    return float(a)


_BUILTINS = [
    ("add", 2, lambda a, b: a + b),
    ("sub", 2, lambda a, b: a - b),
    ("mul", 2, lambda a, b: a * b),
    ("div", 2, lambda a, b: a / b),
    ("mod", 2, lambda a, b: a % b),
    ("pow", 2, lambda a, b: math.pow(a, b)),
    ("neg", 1, lambda a: -a),
    ("abs", 1, lambda a: abs(a)),
    ("max", 2, lambda a, b: max(a, b)),
    ("min", 2, lambda a, b: min(a, b)),
    ("floor", 1, lambda a: math.floor(a)),
    ("ceil", 1, lambda a: math.ceil(a)),
    ("sqrt", 1, lambda a: math.sqrt(a)),
    ("int", 1, _int),
    ("float", 1, _float),
]

global_env = {
    name: PrimitiveFunction(name, arity, fn) for name, arity, fn in _BUILTINS
}
