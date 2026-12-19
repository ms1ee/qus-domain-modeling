"""Expression AST, values, primitive procedures and the global environment."""

import math
import sys


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class Procedure(Value):
    """Base class of callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function operating on numeric values."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, got {a}"
                )
        return Number(self.fn(*[a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaProcedure(Procedure):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


class Expr:
    """Base class of expression nodes."""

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
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        print(f"未定义的名称: {self.string}", file=sys.stderr)
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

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
        if not isinstance(op, Procedure):
            raise TypeError(f"Invalid arguments: {op} is not a function")
        return op.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    return sum(xs)


def _sub(a, *rest):
    if not rest:
        return -a
    result = a
    for r in rest:
        result -= r
    return result


def _mul(*xs):
    result = 1
    for x in xs:
        result *= x
    return result


def _div(a, b):
    # Exact integer division yields an integer; otherwise true division.
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


def _floordiv(a, b):
    return a // b


def _mod(a, b):
    return a % b


_BUILTINS = [
    ("add", _add, 0, None),
    ("sub", _sub, 1, None),
    ("mul", _mul, 0, None),
    ("div", _div, 2, 2),
    ("floordiv", _floordiv, 2, 2),
    ("mod", _mod, 2, 2),
    ("pow", lambda a, b: a ** b, 2, 2),
    ("neg", lambda a: -a, 1, 1),
    ("abs", abs, 1, 1),
    ("max", lambda *xs: max(xs), 1, None),
    ("min", lambda *xs: min(xs), 1, None),
    ("floor", math.floor, 1, 1),
    ("ceil", math.ceil, 1, 1),
    ("round", lambda x: round(x), 1, 1),
    ("sqrt", math.sqrt, 1, 1),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

_ALIASES = {
    "plus": "add",
    "addition": "add",
    "sum": "add",
    "subtract": "sub",
    "minus": "sub",
    "subtraction": "sub",
    "difference": "sub",
    "multiply": "mul",
    "multiplication": "mul",
    "times": "mul",
    "mult": "mul",
    "product": "mul",
    "divide": "div",
    "division": "div",
    "quotient": "div",
}

_SYMBOLS = {
    "+": "add",
    "-": "sub",
    "*": "mul",
    "/": "div",
    "//": "floordiv",
    "%": "mod",
    "**": "pow",
}

global_env = {}
for _name, _fn, _mn, _mx in _BUILTINS:
    global_env[_name] = PrimitiveProcedure(_name, _fn, _mn, _mx)
for _alias, _name in _ALIASES.items():
    global_env[_alias] = global_env[_name]
for _sym, _name in _SYMBOLS.items():
    global_env[_sym] = global_env[_name]
global_env["pi"] = Number(math.pi)
