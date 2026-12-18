"""Expression tree, values, and evaluator for PyCombinator."""

import sys

# Each PyCombinator call uses several Python frames, so recursive programs
# (for example via the Y combinator) need a higher limit than the default.
if sys.getrecursionlimit() < 10000:
    sys.setrecursionlimit(10000)


class Value:
    """Base class for runtime values."""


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

    fn receives a list of Value objects and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closed over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        call_env = self.env.copy()
        call_env.update(zip(self.parameters, args))
        return self.body.eval(call_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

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
    """A variable reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression.

    Returns None (evaluation failure) if the operator or any operand is unbound.
    Raises TypeError("Invalid arguments ...") for wrong-type or wrong-arity calls.
    """

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(func, (PrimitiveProcedure, LambdaProcedure)):
            raise TypeError(f"Invalid arguments: '{func}' is not a function")
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _numbers(name, args, min_count, max_count=None):
    """Validate argument count and types, returning the raw Python numbers."""
    if len(args) < min_count or (max_count is not None and len(args) > max_count):
        if max_count is None:
            expected = f"at least {min_count}"
        elif min_count == max_count:
            expected = f"{min_count}"
        else:
            expected = f"{min_count} to {max_count}"
        raise TypeError(
            f"Invalid arguments for '{name}': expected {expected} argument(s) "
            f"but got {len(args)}"
        )
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for '{name}': expected a number "
                f"but got {type(arg).__name__}"
            )
        values.append(arg.value)
    return values


def _add(args):
    return Number(sum(_numbers("add", args, 0)))


def _sub(args):
    values = _numbers("sub", args, 1)
    if len(values) == 1:
        return Number(-values[0])
    result = values[0]
    for v in values[1:]:
        result -= v
    return Number(result)


def _mul(args):
    result = 1
    for v in _numbers("mul", args, 0):
        result *= v
    return Number(result)


def _truediv(args):
    values = _numbers("truediv", args, 1)
    if len(values) == 1:
        return Number(1 / values[0])
    result = values[0]
    for v in values[1:]:
        result /= v
    return Number(result)


def _abs(args):
    values = _numbers("abs", args, 1, 1)
    return Number(abs(values[0]))


def _max(args):
    return Number(max(_numbers("max", args, 1)))


def _min(args):
    return Number(min(_numbers("min", args, 1)))


global_env = {
    "add": PrimitiveProcedure("add", _add),
    "sub": PrimitiveProcedure("sub", _sub),
    "mul": PrimitiveProcedure("mul", _mul),
    "truediv": PrimitiveProcedure("truediv", _truediv),
    "abs": PrimitiveProcedure("abs", _abs),
    "max": PrimitiveProcedure("max", _max),
    "min": PrimitiveProcedure("min", _min),
}
