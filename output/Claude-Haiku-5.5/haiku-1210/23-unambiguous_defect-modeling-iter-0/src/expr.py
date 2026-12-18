"""Expression trees, runtime values, and the built-in environment."""

import math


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
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return _checked(self.body, new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric "
                    f"arguments, got {type(arg).__name__}"
                )
        return self.fn(*args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def _checked(expr, env):
    """Evaluate expr, raising NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        raise NameError(f"name '{expr.string}' is not defined")
    return value


class Expr:
    """Base class for expression tree nodes."""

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
    """A reference to a named value."""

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
        func = _checked(self.operator, env)
        args = [_checked(op, env) for op in self.operands]
        if not isinstance(func, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(
                f"Invalid arguments: {func} is not a function"
            )
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _register(name, arity, fn):
    global_env[name] = PrimitiveFunction(name, arity, fn)


global_env = {}

# Arithmetic
_register("add", 2, lambda a, b: Number(a.value + b.value))
_register("sub", 2, lambda a, b: Number(a.value - b.value))
_register("mul", 2, lambda a, b: Number(a.value * b.value))
_register("div", 2, lambda a, b: Number(a.value / b.value))
_register("floordiv", 2, lambda a, b: Number(a.value // b.value))
_register("mod", 2, lambda a, b: Number(a.value % b.value))
_register("pow", 2, lambda a, b: Number(a.value ** b.value))
_register("neg", 1, lambda a: Number(-a.value))
_register("abs", 1, lambda a: Number(abs(a.value)))
_register("sqrt", 1, lambda a: Number(math.sqrt(a.value)))

# Extremum
_register("max", 2, lambda a, b: Number(max(a.value, b.value)))
_register("min", 2, lambda a, b: Number(min(a.value, b.value)))

# Rounding and conversion
_register("floor", 1, lambda a: Number(math.floor(a.value)))
_register("ceil", 1, lambda a: Number(math.ceil(a.value)))
_register("round", 1, lambda a: Number(round(a.value)))
_register("int", 1, lambda a: Number(int(a.value)))
_register("float", 1, lambda a: Number(float(a.value)))
