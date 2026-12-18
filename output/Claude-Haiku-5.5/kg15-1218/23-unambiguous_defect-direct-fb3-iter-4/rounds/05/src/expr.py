"""Expression classes, runtime values, and built-in functions for PyCombinator."""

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


class PrimitiveFunction(Procedure):
    """A built-in function implemented in Python.

    fn receives a list of plain Python numbers and returns a Python number.
    """

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._arity_text()} "
                f"argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {type_name(arg)}"
                )
        result = self.fn([arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaFunction(Procedure):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        for name, arg in zip(self.parameters, args):
            new_env[name] = arg
        return self.body.eval(new_env)

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"


def type_name(value):
    """Return a human-readable type name for a runtime value."""
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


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
        if self.string in env:
            return env[self.string]
        print(f"未定义的名字: '{self.string}'", file=sys.stderr)
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(proc, Procedure):
            raise TypeError(f"'{proc}' is not a function")
        return proc.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(args):
    if len(args) == 1:
        return -args[0]
    return args[0] - args[1]


def _pow(args):
    result = args[0] ** args[1]
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


def _sqrt(args):
    return math.sqrt(args[0])


def _div(args):
    """True division; a whole-number quotient is returned as an int."""
    quotient = args[0] / args[1]
    if isinstance(quotient, float) and quotient.is_integer():
        return int(quotient)
    return quotient


_ADD = lambda a: sum(a)
_MUL = lambda a: math.prod(a)
_FLOORDIV = lambda a: a[0] // a[1]
_MOD = lambda a: a[0] % a[1]

global_env = {
    # Word-named built-in functions
    "add": PrimitiveFunction("add", _ADD, 0, None),
    "sub": PrimitiveFunction("sub", _sub, 1, 2),
    "mul": PrimitiveFunction("mul", _MUL, 0, None),
    "div": PrimitiveFunction("div", _div, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _FLOORDIV, 2, 2),
    "mod": PrimitiveFunction("mod", _MOD, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "max": PrimitiveFunction("max", lambda a: max(a), 1, None),
    "min": PrimitiveFunction("min", lambda a: min(a), 1, None),
    "abs": PrimitiveFunction("abs", lambda a: abs(a[0]), 1, 1),
    "sqrt": PrimitiveFunction("sqrt", _sqrt, 1, 1),
    "int": PrimitiveFunction("int", lambda a: int(a[0]), 1, 1),
    "float": PrimitiveFunction("float", lambda a: float(a[0]), 1, 1),
    "round": PrimitiveFunction("round", lambda a: round(a[0]), 1, 1),
    # Operator symbols, used by the parser
    "+": PrimitiveFunction("+", _ADD, 2, 2),
    "-": PrimitiveFunction("-", _sub, 1, 2),
    "*": PrimitiveFunction("*", _MUL, 2, 2),
    "/": PrimitiveFunction("/", _div, 2, 2),
    "//": PrimitiveFunction("//", _FLOORDIV, 2, 2),
    "%": PrimitiveFunction("%", _MOD, 2, 2),
    "**": PrimitiveFunction("**", _pow, 2, 2),
}
