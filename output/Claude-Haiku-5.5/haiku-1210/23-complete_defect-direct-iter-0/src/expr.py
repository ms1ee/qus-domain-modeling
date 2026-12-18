"""Expression tree nodes, runtime values, and the evaluator."""

import functools
import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class for all runtime values."""


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (PrimitiveProcedure, LambdaProcedure)):
        return "function"
    return type(value).__name__


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"between {self.min_args} and {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._arity_text()} "
                f"argument(s), got {n}"
            )
        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"got {_type_name(arg)}"
                )
            raw.append(arg.value)
        return Number(self.fn(*raw))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function: parameters, body, and the captured environment."""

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
        if not self.parameters:
            return "<lambda>"
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for expression nodes.

    eval(env) returns a Value, or None when evaluation fails because a name
    is undefined (the failure propagates upward through the expression).
    """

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
    """A reference to a variable or built-in function."""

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
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(proc, (PrimitiveProcedure, LambdaProcedure)):
            raise TypeError(f"Invalid arguments: {_type_name(proc)} is not callable")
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


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

def _truediv(a, b):
    return a / b


_BUILTINS = [
    PrimitiveProcedure("add", lambda *xs: functools.reduce(operator.add, xs), 1, None),
    PrimitiveProcedure("sub", lambda a, b: a - b, 2, 2),
    PrimitiveProcedure("mul", lambda *xs: functools.reduce(operator.mul, xs), 1, None),
    PrimitiveProcedure("truediv", _truediv, 2, 2),
    PrimitiveProcedure("abs", lambda a: abs(a), 1, 1),
    PrimitiveProcedure("max", lambda *xs: max(xs), 1, None),
    PrimitiveProcedure("min", lambda *xs: min(xs), 1, None),
]

global_env = {proc.name: proc for proc in _BUILTINS}
