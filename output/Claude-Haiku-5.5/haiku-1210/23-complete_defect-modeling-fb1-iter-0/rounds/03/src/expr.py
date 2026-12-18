"""Expression tree, runtime values and built-in environment."""

import sys

# Each user-level call uses several Python frames; raise the limit so that
# recursive lambda calls of reasonable depth succeed.
if sys.getrecursionlimit() < 6000:
    sys.setrecursionlimit(6000)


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


def _describe(v):
    if isinstance(v, Number):
        return "number"
    if isinstance(v, (PrimitiveFunction, LambdaFunction)):
        return "function"
    if v is None:
        return "undefined"
    return type(v).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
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
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects number arguments, "
                    f"got {_describe(a)}"
                )
        return Number(self.fn(*[a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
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
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def apply_procedure(f, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(f, (PrimitiveFunction, LambdaFunction)):
        return f.apply(args)
    raise TypeError(f"Invalid arguments: {_describe(f)} is not a function")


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
        f = self.operator.eval(env)
        if f is None:
            return None
        args = []
        for operand in self.operands:
            v = operand.eval(env)
            if v is None:
                return None
            args.append(v)
        return apply_procedure(f, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _add(*xs):
    total = 0
    for x in xs:
        total += x
    return total


def _mul(*xs):
    product = 1
    for x in xs:
        product *= x
    return product


def _sub(a, b):
    return a - b


def _truediv(a, b):
    return a / b


def _abs(a):
    return abs(a)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", _add, 1, None),
    "sub": PrimitiveFunction("sub", _sub, 2, 2),
    "mul": PrimitiveFunction("mul", _mul, 1, None),
    "truediv": PrimitiveFunction("truediv", _truediv, 2, 2),
    "abs": PrimitiveFunction("abs", _abs, 1, 1),
    "max": PrimitiveFunction("max", _max, 1, None),
    "min": PrimitiveFunction("min", _min, 1, None),
}
