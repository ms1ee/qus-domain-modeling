"""Expressions, runtime values, the evaluator and built-in functions."""

import operator
from functools import reduce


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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closed over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
        return "function"
    return type(value).__name__


def apply_procedure(proc, args):
    """Apply a procedure Value to a list of argument Values."""
    if isinstance(proc, PrimitiveProcedure):
        return proc.apply(args)
    if isinstance(proc, LambdaProcedure):
        if len(args) != len(proc.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(proc.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = proc.env.copy()
        frame.update(zip(proc.parameters, args))
        return proc.body.eval(frame)
    raise TypeError(f"Invalid arguments: {_type_name(proc)} '{proc}' is not callable")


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
    """A name reference. Evaluates to None if the name is not bound."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _numeric(name, func, min_args, max_args=None):
    """Create a primitive that applies func to the raw values of Number arguments."""

    def apply(args):
        n = len(args)
        if n < min_args or (max_args is not None and n > max_args):
            raise TypeError(
                f"Invalid arguments for '{name}': wrong number of arguments ({n})"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments for '{name}': expected number, "
                    f"got {_type_name(a)}"
                )
        result = func(*[a.value for a in args])
        if isinstance(result, complex):
            raise ValueError(f"'{name}' produced a complex result")
        return Number(result)

    return PrimitiveProcedure(name, apply)


def _ifelse(args):
    """ifelse(predicate, then, else): a non-zero predicate selects 'then'.

    A selected function value is called with no arguments and its result is returned;
    a selected plain number is returned as is.
    """
    if len(args) != 3:
        raise TypeError(
            f"Invalid arguments for 'ifelse': wrong number of arguments ({len(args)})"
        )
    pred = args[0]
    if not isinstance(pred, Number):
        raise TypeError(
            f"Invalid arguments for 'ifelse': predicate must be number, "
            f"got {_type_name(pred)}"
        )
    chosen = args[1] if pred.value else args[2]
    if isinstance(chosen, (PrimitiveProcedure, LambdaProcedure)):
        return apply_procedure(chosen, [])
    return chosen


def _minus(a, *rest):
    if not rest:
        return -a
    return reduce(operator.sub, rest, a)


def _div(a, b):
    """Division: returns an int when both operands are ints and the division is exact."""
    if isinstance(a, int) and isinstance(b, int) and b != 0 and a % b == 0:
        return a // b
    return a / b


_BUILTIN_SPECS = [
    # Alphabetic names
    ("add", lambda *xs: reduce(operator.add, xs, 0), 0, None),
    ("mul", lambda *xs: reduce(operator.mul, xs, 1), 0, None),
    ("sub", lambda a, b: a - b, 2, 2),
    ("div", _div, 2, 2),
    ("floordiv", lambda a, b: a // b, 2, 2),
    ("mod", lambda a, b: a % b, 2, 2),
    ("pow", lambda a, b: a ** b, 2, 2),
    ("neg", lambda a: -a, 1, 1),
    ("abs", lambda a: abs(a), 1, 1),
    ("max", lambda *xs: max(xs), 1, None),
    ("min", lambda *xs: min(xs), 1, None),
    ("int", lambda a: int(a), 1, 1),
    ("float", lambda a: float(a), 1, 1),
    ("round", lambda *xs: round(*xs), 1, 2),
    ("eq", lambda a, b: int(a == b), 2, 2),
    ("lt", lambda a, b: int(a < b), 2, 2),
    ("gt", lambda a, b: int(a > b), 2, 2),
    ("le", lambda a, b: int(a <= b), 2, 2),
    ("ge", lambda a, b: int(a >= b), 2, 2),
    # Operator symbols
    ("+", lambda *xs: reduce(operator.add, xs, 0), 0, None),
    ("*", lambda *xs: reduce(operator.mul, xs, 1), 0, None),
    ("-", _minus, 1, None),
    ("/", _div, 2, 2),
    ("//", lambda a, b: a // b, 2, 2),
    ("%", lambda a, b: a % b, 2, 2),
    ("**", lambda a, b: a ** b, 2, 2),
    ("==", lambda a, b: int(a == b), 2, 2),
    ("<", lambda a, b: int(a < b), 2, 2),
    (">", lambda a, b: int(a > b), 2, 2),
    ("<=", lambda a, b: int(a <= b), 2, 2),
    (">=", lambda a, b: int(a >= b), 2, 2),
]

global_env = {}
for _name, _func, _min, _max in _BUILTIN_SPECS:
    global_env[_name] = _numeric(_name, _func, _min, _max)
global_env["ifelse"] = PrimitiveProcedure("ifelse", _ifelse)
