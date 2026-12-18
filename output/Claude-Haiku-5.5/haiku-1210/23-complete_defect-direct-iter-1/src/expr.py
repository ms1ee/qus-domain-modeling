"""Expression AST nodes, runtime values, and built-in functions for PyCombinator."""


class Value:
    """Base class for all runtime values."""

    def __repr__(self):
        return f"{type(self).__name__}()"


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

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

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
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression AST nodes."""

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
    """A variable or function name."""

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
        function = self.operator.eval(env)
        if function is None:
            return None
        arguments = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            arguments.append(value)
        if not isinstance(function, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(f"'{_type_name(function)}' object is not callable")
        return function.apply(arguments)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return "unknown"


def _numbers(name, args, low, high=None):
    """Validate arguments as numbers and return their Python values."""
    count = len(args)
    if count < low or (high is not None and count > high):
        if high is None:
            expected = f"at least {low}"
        elif low == high:
            expected = f"exactly {low}"
        else:
            expected = f"{low} to {high}"
        raise TypeError(
            f"Invalid arguments: '{name}' expects {expected} argument(s), got {count}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: '{name}' expects number arguments, "
                f"got {_type_name(arg)}"
            )
    return [arg.value for arg in args]


def _add(args):
    return Number(sum(_numbers("add", args, 0)))


def _sub(args):
    a, b = _numbers("sub", args, 2, 2)
    return Number(a - b)


def _mul(args):
    result = 1
    for value in _numbers("mul", args, 0):
        result *= value
    return Number(result)


def _truediv(args):
    a, b = _numbers("truediv", args, 2, 2)
    if b == 0:
        raise ZeroDivisionError("division by zero")
    return Number(a / b)


def _abs(args):
    (a,) = _numbers("abs", args, 1, 1)
    return Number(abs(a))


def _max(args):
    return Number(max(_numbers("max", args, 1)))


def _min(args):
    return Number(min(_numbers("min", args, 1)))


global_env = {
    name: PrimitiveFunction(name, fn)
    for name, fn in [
        ("add", _add),
        ("sub", _sub),
        ("mul", _mul),
        ("truediv", _truediv),
        ("abs", _abs),
        ("max", _max),
        ("min", _min),
    ]
}
