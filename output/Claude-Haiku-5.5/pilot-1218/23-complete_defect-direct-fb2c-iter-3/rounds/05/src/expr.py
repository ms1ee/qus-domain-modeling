"""Expression classes, value types, and the built-in environment."""

import math


class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure:
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"#[primitive {self.name}]"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure:
    """A user-defined function with a closure environment."""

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
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            if isinstance(self.body, Name):
                raise NameError(f"name '{self.body.string}' is not defined")
            raise NameError("name is not defined")
        return result

    def __str__(self):
        return f"#[lambda ({', '.join(self.parameters)})]"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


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
    """A variable or function name. Evaluates to None if not bound in env."""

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
        self.operands = operands

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(f"name '{_describe(self.operator)}' is not defined")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"name '{_describe(operand)}' is not defined")
            args.append(value)
        if isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _describe(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


def _check(name, args, low, high=None):
    """Validate argument count and types; return raw Python numbers."""
    count = len(args)
    if count < low or (high is not None and count > high):
        if high is None:
            expected = f"at least {low}"
        elif low == high:
            expected = f"{low}"
        else:
            expected = f"{low} to {high}"
        raise TypeError(
            f"Invalid arguments: {name} expects {expected} argument(s), got {count}"
        )
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, "
                f"got {type(arg).__name__}"
            )
        values.append(arg.value)
    return values


def _add(args):
    return Number(sum(_check("add", args, 0)))


def _sub(args):
    values = _check("sub", args, 1, 2)
    if len(values) == 1:
        return Number(-values[0])
    return Number(values[0] - values[1])


def _mul(args):
    return Number(math.prod(_check("mul", args, 0)))


def _truediv(args):
    a, b = _check("truediv", args, 2, 2)
    return Number(a / b)


def _floordiv(args):
    a, b = _check("floordiv", args, 2, 2)
    return Number(a // b)


def _mod(args):
    a, b = _check("mod", args, 2, 2)
    return Number(a % b)


def _pow(args):
    a, b = _check("pow", args, 2, 2)
    return Number(a ** b)


def _abs(args):
    (value,) = _check("abs", args, 1, 1)
    return Number(abs(value))


def _max(args):
    return Number(max(_check("max", args, 1)))


def _min(args):
    return Number(min(_check("min", args, 1)))


def _int(args):
    (value,) = _check("int", args, 1, 1)
    return Number(int(value))


def _float(args):
    (value,) = _check("float", args, 1, 1)
    return Number(float(value))


_PRIMITIVES = {
    "add": _add,
    "sub": _sub,
    "mul": _mul,
    "truediv": _truediv,
    "floordiv": _floordiv,
    "mod": _mod,
    "pow": _pow,
    "abs": _abs,
    "max": _max,
    "min": _min,
    "int": _int,
    "float": _float,
}

global_env = {
    name: PrimitiveProcedure(name, fn) for name, fn in _PRIMITIVES.items()
}
