"""Abstract syntax tree nodes, runtime values and the evaluator."""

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


def type_name(v):
    """Return a human readable (English) type name of a value."""
    if isinstance(v, Number):
        return "number"
    if isinstance(v, LambdaFunction):
        return "lambda"
    if isinstance(v, PrimitiveFunction):
        return "primitive function"
    return type(v).__name__


class Expr:
    """Base class for all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def checked_eval(expr, env):
    """Evaluate an expression, raising NameError for undefined names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def apply_value(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.call(args)
    raise TypeError(f"'{type_name(fn)}' object is not callable")


class Literal(Expr):
    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        fn = checked_eval(self.operator, env)
        args = [checked_eval(o, env) for o in self.operands]
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        # Capture a copy of the current environment (closure).
        return LambdaFunction(list(self.parameters), self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class LambdaFunction(Value):
    """A user-defined function (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def call(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return checked_eval(self.body, frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def call(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' cannot be called with {n} argument(s)"
            )
        for i, a in enumerate(args):
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects number arguments, "
                    f"got {type_name(a)} at position {i + 1}"
                )
        result = self.fn(*(a.value for a in args))
        if isinstance(result, complex):
            raise ValueError(f"'{self.name}' result is not a real number")
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


_BUILTIN_SPECS = [
    ("add", operator.add, 2, 2),
    ("sub", operator.sub, 2, 2),
    ("mul", operator.mul, 2, 2),
    ("truediv", operator.truediv, 2, 2),
    ("floordiv", operator.floordiv, 2, 2),
    ("mod", operator.mod, 2, 2),
    ("pow", operator.pow, 2, 2),
    ("abs", abs, 1, 1),
    ("max", _max, 1, None),
    ("min", _min, 1, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    _name: PrimitiveFunction(_name, _fn, _lo, _hi)
    for _name, _fn, _lo, _hi in _BUILTIN_SPECS
}
