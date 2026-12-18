"""Expression trees, runtime values, and the evaluator for PyCombinator."""

import functools
import operator


def _type_name(value):
    if value is None:
        return "undefined"
    return type(value).__name__


def _require(value, expr):
    """Ensure an evaluation result is defined; raise NameError otherwise."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(
                f"undefined variable: name '{expr.string}' is not defined"
            )
        raise NameError("undefined variable: expression refers to an undefined value")
    return value


def evaluate(expr, env):
    """Evaluate expr in env, raising a descriptive error on failure."""
    return _require(expr.eval(env), expr)


class Value:
    """Base class for all runtime values."""

    def apply(self, args):
        raise TypeError(
            f"Invalid arguments: type mismatch, {self} is not a function "
            f"(got {_type_name(self)})"
        )


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def apply(self, args):
        raise TypeError(
            f"Invalid arguments: type mismatch, number {self.value} is not a function"
        )


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, min_args, max_args, fn):
        self.name = name
        self.min_args = min_args
        self.max_args = max_args
        self.fn = fn

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = str(self.min_args)
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: type mismatch, {self.name} expects numeric "
                    f"arguments, got {_type_name(arg)}"
                )
        return Number(self.fn([arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: wrong number of arguments, expected "
                f"{len(self.parameters)}, got {len(args)}"
            )
        local_env = self.env.copy()
        local_env.update(zip(self.parameters, args))
        return evaluate(self.body, local_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"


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
        func = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _floordiv(xs):
    return xs[0] // xs[1]


def _mod(xs):
    return xs[0] % xs[1]


def _pow(xs):
    return xs[0] ** xs[1]


def _to_int(xs):
    return int(xs[0])


def _to_float(xs):
    return float(xs[0])


global_env = {
    primitive.name: primitive
    for primitive in [
        PrimitiveFunction("add", 1, None, lambda xs: sum(xs)),
        PrimitiveFunction("sub", 2, 2, lambda xs: xs[0] - xs[1]),
        PrimitiveFunction("mul", 1, None, lambda xs: functools.reduce(operator.mul, xs, 1)),
        PrimitiveFunction("truediv", 2, 2, lambda xs: xs[0] / xs[1]),
        PrimitiveFunction("floordiv", 2, 2, _floordiv),
        PrimitiveFunction("mod", 2, 2, _mod),
        PrimitiveFunction("pow", 2, 2, _pow),
        PrimitiveFunction("neg", 1, 1, lambda xs: -xs[0]),
        PrimitiveFunction("abs", 1, 1, lambda xs: abs(xs[0])),
        PrimitiveFunction("max", 1, None, lambda xs: max(xs)),
        PrimitiveFunction("min", 1, None, lambda xs: min(xs)),
        PrimitiveFunction("int", 1, 1, _to_int),
        PrimitiveFunction("float", 1, 1, _to_float),
    ]
}
