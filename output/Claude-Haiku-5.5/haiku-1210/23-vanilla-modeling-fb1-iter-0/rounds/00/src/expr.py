"""Expression AST nodes, runtime values, and built-in functions."""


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


class Primitive(Value):
    """A built-in function implemented in Python.

    fn receives a list of Value objects and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def __str__(self):
        return f"<primitive function {self.name}>"

    def __repr__(self):
        return f"Primitive({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with its captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A variable or built-in function reference."""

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
        return _apply(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluating it creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Primitive):
        return "primitive function"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    return type(value).__name__


def _apply(fn, args):
    if isinstance(fn, Primitive):
        return fn.fn(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = fn.env.copy()
        frame.update(zip(fn.parameters, args))
        return fn.body.eval(frame)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


def _check_args(name, args, count=None, minimum=None):
    if count is not None and len(args) != count:
        raise TypeError(
            f"Invalid arguments: {name} expects {count} argument(s), got {len(args)}"
        )
    if minimum is not None and len(args) < minimum:
        raise TypeError(
            f"Invalid arguments: {name} expects at least {minimum} argument(s), "
            f"got {len(args)}"
        )
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects number arguments, "
                f"got {_type_name(arg)}"
            )


def _binary(name, op):
    def fn(args):
        _check_args(name, args, count=2)
        return Number(op(args[0].value, args[1].value))
    return Primitive(name, fn)


def _unary(name, op):
    def fn(args):
        _check_args(name, args, count=1)
        return Number(op(args[0].value))
    return Primitive(name, fn)


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error")
    return result


def _variadic(name, op):
    def fn(args):
        _check_args(name, args, minimum=1)
        return Number(op(arg.value for arg in args))
    return Primitive(name, fn)


_BUILTINS = [
    _binary("add", lambda a, b: a + b),
    _binary("sub", lambda a, b: a - b),
    _binary("mul", lambda a, b: a * b),
    _binary("truediv", lambda a, b: a / b),
    _binary("floordiv", lambda a, b: a // b),
    _binary("mod", lambda a, b: a % b),
    _binary("pow", _pow),
    _unary("abs", abs),
    _unary("int", int),
    _unary("float", float),
    _variadic("max", max),
    _variadic("min", min),
]

global_env = {prim.name: prim for prim in _BUILTINS}
