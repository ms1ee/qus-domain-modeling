"""Expression classes, value types, evaluator and built-in environment."""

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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python.

    The implementation receives a list of Python numbers and returns a Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"exactly {self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        return Number(self.fn([arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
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
        return evaluate(self.body, new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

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
    """A variable or function name. Evaluates to None if undefined."""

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
        proc = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        if not isinstance(proc, Procedure):
            raise TypeError(f"'{proc}' is not a function")
        return proc.apply(args)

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


def evaluate(expr, env):
    """Evaluate an expression, raising NameError for undefined names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: '{expr.string}'")
        raise NameError("Undefined value")
    return value


def _reduce(op):
    return lambda xs: functools.reduce(op, xs)


global_env = {
    "add": PrimitiveProcedure("add", _reduce(operator.add), 2),
    "sub": PrimitiveProcedure("sub", lambda xs: xs[0] - xs[1], 2, 2),
    "mul": PrimitiveProcedure("mul", _reduce(operator.mul), 2),
    "truediv": PrimitiveProcedure("truediv", lambda xs: xs[0] / xs[1], 2, 2),
    "floordiv": PrimitiveProcedure("floordiv", lambda xs: xs[0] // xs[1], 2, 2),
    "mod": PrimitiveProcedure("mod", lambda xs: xs[0] % xs[1], 2, 2),
    "pow": PrimitiveProcedure("pow", lambda xs: xs[0] ** xs[1], 2, 2),
    "abs": PrimitiveProcedure("abs", lambda xs: abs(xs[0]), 1, 1),
    "max": PrimitiveProcedure("max", lambda xs: max(xs), 1),
    "min": PrimitiveProcedure("min", lambda xs: min(xs), 1),
    "int": PrimitiveProcedure("int", lambda xs: int(xs[0]), 1, 1),
    "float": PrimitiveProcedure("float", lambda xs: float(xs[0]), 1, 1),
}
