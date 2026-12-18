"""Expression AST nodes, runtime values, and built-in functions."""

import sys

try:
    if sys.getrecursionlimit() < 10000:
        sys.setrecursionlimit(10000)
except (ValueError, RecursionError):
    pass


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

    ``fn`` receives a list of argument Values and returns a Value.
    """

    def __init__(self, function_name, fn):
        self.functionName = function_name
        self.fn = fn

    @property
    def function_name(self):
        return self.functionName

    def __repr__(self):
        return f"PrimitiveFunction({self.functionName!r})"


class LambdaFunction(Value):
    """A user-defined function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expression AST
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __repr__(self):
        return f"{type(self).__name__}()"


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name.

    Evaluates to None when the name is not bound in ``env``.
    """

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)

        if isinstance(fn, PrimitiveFunction):
            return fn.fn(args)
        if isinstance(fn, LambdaFunction):
            if len(args) != len(fn.parameters):
                raise TypeError(
                    f"Invalid arguments: expected {len(fn.parameters)} "
                    f"argument(s) but got {len(args)}"
                )
            local_env = fn.env.copy()
            local_env.update(zip(fn.parameters, args))
            return fn.body.eval(local_env)
        raise TypeError(
            f"Invalid arguments: '{type(fn).__name__}' object is not callable"
        )

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in primitive functions
# ---------------------------------------------------------------------------

def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _require_numbers(name, args):
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for {name}: expected numbers, "
                f"got {_describe(arg)}"
            )


def _require_count(name, args, minimum, maximum=None):
    count = len(args)
    if count < minimum or (maximum is not None and count > maximum):
        if maximum is None:
            expected = f"at least {minimum}"
        elif minimum == maximum:
            expected = f"exactly {minimum}"
        else:
            expected = f"between {minimum} and {maximum}"
        raise TypeError(
            f"Invalid arguments for {name}: expected {expected} "
            f"argument(s), got {count}"
        )


def _add(args):
    _require_numbers("add", args)
    return Number(sum(arg.value for arg in args))


def _sub(args):
    _require_count("sub", args, 1)
    _require_numbers("sub", args)
    if len(args) == 1:
        return Number(-args[0].value)
    result = args[0].value
    for arg in args[1:]:
        result -= arg.value
    return Number(result)


def _mul(args):
    _require_numbers("mul", args)
    result = 1
    for arg in args:
        result *= arg.value
    return Number(result)


def _truediv(args):
    _require_count("truediv", args, 2)
    _require_numbers("truediv", args)
    result = args[0].value
    for arg in args[1:]:
        result = result / arg.value
    return Number(result)


def _abs(args):
    _require_count("abs", args, 1, 1)
    _require_numbers("abs", args)
    return Number(abs(args[0].value))


def _max(args):
    _require_count("max", args, 1)
    _require_numbers("max", args)
    return Number(max(arg.value for arg in args))


def _min(args):
    _require_count("min", args, 1)
    _require_numbers("min", args)
    return Number(min(arg.value for arg in args))


global_env = {
    "add": PrimitiveFunction("add", _add),
    "sub": PrimitiveFunction("sub", _sub),
    "mul": PrimitiveFunction("mul", _mul),
    "truediv": PrimitiveFunction("truediv", _truediv),
    "abs": PrimitiveFunction("abs", _abs),
    "max": PrimitiveFunction("max", _max),
    "min": PrimitiveFunction("min", _min),
}
