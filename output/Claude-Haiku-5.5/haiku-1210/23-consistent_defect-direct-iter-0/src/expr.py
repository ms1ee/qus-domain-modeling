"""Expression classes, runtime values, evaluation and built-in functions."""

import operator
from functools import reduce


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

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


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Value):
        return "function"
    return type(value).__name__


class PrimitiveProcedure(Value):
    """A built-in function operating on numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args} argument(s)"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args} argument(s)"
        return f"{self.min_args} to {self.max_args} arguments"

    def call(self, args):
        """Check the arguments and apply the underlying Python function."""
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self._arity_text()}, got {count}"
            )
        raw = []
        for i, arg in enumerate(args):
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': argument {i + 1} must be a number, "
                    f"got {_type_name(arg)}"
                )
            raw.append(arg.value)
        return Number(self.fn(*raw))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined anonymous function together with its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def apply_procedure(procedure, args, env):
    """Apply a procedure to a list of argument values.

    Lambda bodies are evaluated in a new frame that starts as a copy of the
    caller's environment (dynamic scoping). Names that the caller does not
    define are looked up in the environment captured by the lambda (closure).
    Parameters are bound last so they shadow everything else.
    """
    if isinstance(procedure, PrimitiveProcedure):
        return procedure.call(args)
    if isinstance(procedure, LambdaProcedure):
        if len(args) != len(procedure.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(procedure.parameters)} argument(s), "
                f"got {len(args)}"
            )
        frame = dict(env)
        for name, value in procedure.env.items():
            frame.setdefault(name, value)
        frame.update(zip(procedure.parameters, args))
        return procedure.body.eval(frame)
    raise TypeError(f"'{procedure}' is not a function")


def _require(value, expr):
    """Raise NameError if an evaluation produced None (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("name is not defined")
    return value


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class for all expression nodes."""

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
    """A name (variable or function identifier)."""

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
        procedure = _require(self.operator.eval(env), self.operator)
        args = [_require(op.eval(env), op) for op in self.operands]
        result = apply_procedure(procedure, args, env)
        return _require(result, None)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function: fn parameters: body."""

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

def _builtin(name, fn, min_args, max_args=None):
    return PrimitiveProcedure(name, fn, min_args, max_args)


global_env = {
    "add": _builtin("add", lambda *xs: reduce(operator.add, xs), 1, None),
    "sub": _builtin("sub", operator.sub, 2, 2),
    "mul": _builtin("mul", lambda *xs: reduce(operator.mul, xs), 1, None),
    "truediv": _builtin("truediv", operator.truediv, 2, 2),
    "floordiv": _builtin("floordiv", operator.floordiv, 2, 2),
    "mod": _builtin("mod", operator.mod, 2, 2),
    "pow": _builtin("pow", operator.pow, 2, 2),
    "abs": _builtin("abs", abs, 1, 1),
    "max": _builtin("max", lambda *xs: max(xs), 1, None),
    "min": _builtin("min", lambda *xs: min(xs), 1, None),
    "int": _builtin("int", int, 1, 1),
    "float": _builtin("float", float, 1, 1),
}
