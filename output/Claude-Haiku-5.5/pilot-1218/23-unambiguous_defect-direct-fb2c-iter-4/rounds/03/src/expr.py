"""Expression tree nodes, runtime values, evaluation and built-in functions."""

import math
import operator
from functools import reduce


class Expr:
    """Base class for all expression nodes of the abstract syntax tree."""

    def eval(self, env):
        """Evaluate this expression in environment env (a dict).

        Returns a Value, or None if a name referenced by this expression is undefined.
        """
        raise NotImplementedError


class Value:
    """Base class for all runtime values."""


class Number(Value):
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(self.value)


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        """Apply this function to a list of Values and return the resulting Value."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return evaluate(self.body, frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn receives the Python numbers of the arguments and returns a Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        """Apply this built-in function to a list of Values and return a Value."""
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
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        pyargs = [arg.value for arg in args]
        result = self.fn(*pyargs)
        if isinstance(result, complex):
            raise ValueError("math domain error")
        if (isinstance(result, float) and result.is_integer()
                and all(type(v) is int for v in pyargs)):
            result = int(result)
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name (variable or function identifier)."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to zero or more operands."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if not isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(f"Invalid arguments: {fn} is not callable")
        return fn.apply(args)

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


def evaluate(expr, env):
    """Evaluate expr in env, raising NameError if it yields no value (undefined name)."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: {expr.string}")
        raise NameError("Undefined value")
    return value


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for x in rest:
        result = result - x
    return result


def _div(first, *rest):
    if not rest:
        return 1 / first
    result = first
    for x in rest:
        result = result / x
    return result


def _build_global_env():
    env = {}

    def prim(name, fn, min_args, max_args=None):
        env[name] = PrimitiveFunction(name, fn, min_args, max_args)

    # Variadic arithmetic
    prim('add', lambda *xs: sum(xs), 0, None)
    prim('sub', _sub, 1, None)
    prim('mul', lambda *xs: reduce(operator.mul, xs, 1), 0, None)
    prim('div', _div, 1, None)

    # Other arithmetic
    prim('floordiv', lambda a, b: a // b, 2, 2)
    prim('mod', lambda a, b: a % b, 2, 2)
    prim('pow', lambda a, b: a ** b, 2, 2)
    prim('neg', lambda a: -a, 1, 1)
    prim('abs', lambda a: abs(a), 1, 1)
    prim('sqrt', lambda a: math.sqrt(a), 1, 1)

    # Operator symbols usable as prefix function names, e.g. -(3, 2)
    env['+'] = env['add']
    env['-'] = env['sub']
    env['*'] = env['mul']
    env['/'] = env['div']
    env['//'] = env['floordiv']
    env['%'] = env['mod']
    env['**'] = env['pow']

    # Extremum operations
    prim('max', lambda *xs: max(xs), 1, None)
    prim('min', lambda *xs: min(xs), 1, None)

    # Rounding and conversion
    prim('floor', lambda a: math.floor(a), 1, 1)
    prim('ceil', lambda a: math.ceil(a), 1, 1)
    prim('round', lambda a, n=None: round(a) if n is None else round(a, int(n)), 1, 2)
    prim('int', lambda a: int(a), 1, 1)
    prim('float', lambda a: float(a), 1, 1)

    return env


global_env = _build_global_env()
