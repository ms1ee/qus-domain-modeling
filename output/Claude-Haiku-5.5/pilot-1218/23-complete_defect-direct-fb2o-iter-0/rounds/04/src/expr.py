"""Abstract syntax tree, runtime values, built-in functions and evaluator."""

import functools
import operator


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


class LambdaFunction(Value):
    """A user-defined function with a captured (closure) environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _check_args(name, args, low, high=None):
    """Validate argument count and types; return the raw Python values."""
    count = len(args)
    if count < low or (high is not None and count > high):
        if high is None:
            expected = f"at least {low}"
        elif low == high:
            expected = f"exactly {low}"
        else:
            expected = f"{low} to {high}"
        raise TypeError(
            f"Invalid arguments for {name}: expected {expected} argument(s), got {count}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for {name}: expected numbers, "
                f"got {_type_name(arg)}"
            )
    return [arg.value for arg in args]


def _add(args):
    values = _check_args("add", args, 2)
    return Number(functools.reduce(operator.add, values))


def _sub(args):
    a, b = _check_args("sub", args, 2, 2)
    return Number(a - b)


def _mul(args):
    values = _check_args("mul", args, 2)
    return Number(functools.reduce(operator.mul, values))


def _truediv(args):
    a, b = _check_args("truediv", args, 2, 2)
    return Number(a / b)


def _floordiv(args):
    a, b = _check_args("floordiv", args, 2, 2)
    return Number(a // b)


def _mod(args):
    a, b = _check_args("mod", args, 2, 2)
    return Number(a % b)


def _pow(args):
    a, b = _check_args("pow", args, 2, 2)
    return Number(a ** b)


def _abs(args):
    (a,) = _check_args("abs", args, 1, 1)
    return Number(abs(a))


def _max(args):
    values = _check_args("max", args, 1)
    return Number(max(values))


def _min(args):
    values = _check_args("min", args, 1)
    return Number(min(values))


def _int(args):
    (a,) = _check_args("int", args, 1, 1)
    return Number(int(a))


def _float(args):
    (a,) = _check_args("float", args, 1, 1)
    return Number(float(a))


global_env = {
    "add": PrimitiveFunction("add", _add),
    "sub": PrimitiveFunction("sub", _sub),
    "mul": PrimitiveFunction("mul", _mul),
    "truediv": PrimitiveFunction("truediv", _truediv),
    "floordiv": PrimitiveFunction("floordiv", _floordiv),
    "mod": PrimitiveFunction("mod", _mod),
    "pow": PrimitiveFunction("pow", _pow),
    "abs": PrimitiveFunction("abs", _abs),
    "max": PrimitiveFunction("max", _max),
    "min": PrimitiveFunction("min", _min),
    "int": PrimitiveFunction("int", _int),
    "float": PrimitiveFunction("float", _float),
}


class Expr:
    """Base class for all expression nodes."""

    def eval(self, env):
        raise NotImplementedError

    def __str__(self):
        return repr(self)


def _require(value, expr):
    """Raise NameError if a name lookup produced no value."""
    if value is None:
        raise NameError(f"Undefined name: {expr}")
    return value


def apply_procedure(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.fn(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = fn.env.copy()
        frame.update(zip(fn.parameters, args))
        return _require(fn.body.eval(frame), fn.body)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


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
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"

    def __str__(self):
        return self.string


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = _require(self.operator.eval(env), self.operator)
        args = [_require(op.eval(env), op) for op in self.operands]
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"
