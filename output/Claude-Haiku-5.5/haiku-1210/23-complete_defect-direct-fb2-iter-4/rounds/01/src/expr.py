"""Expression tree, values, built-in functions and evaluation logic."""

import math


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaProcedure):
        return "lambda"
    if isinstance(value, PrimitiveProcedure):
        return "primitive"
    return type(value).__name__


def _require_defined(expr, value):
    """Raise NameError if an expression evaluated to None (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression refers to an undefined name")


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Number:
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveProcedure:
    """A built-in function implemented in Python."""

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
                    f"got {_type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure:
    """A user-defined function (closure over the defining environment)."""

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
        result = self.body.eval(new_env)
        _require_defined(self.body, result)
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

class Expr:
    """Base class of all expression nodes."""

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
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        _require_defined(self.operator, fn)
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            _require_defined(operand, value)
            args.append(value)
        if isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-ins
# ---------------------------------------------------------------------------

global_env = {
    "add": PrimitiveProcedure("add", lambda *xs: sum(xs), 0),
    "sub": PrimitiveProcedure("sub", lambda a, b: a - b, 2, 2),
    "mul": PrimitiveProcedure("mul", lambda *xs: math.prod(xs), 0),
    "truediv": PrimitiveProcedure("truediv", lambda a, b: a / b, 2, 2),
    "floordiv": PrimitiveProcedure("floordiv", lambda a, b: a // b, 2, 2),
    "mod": PrimitiveProcedure("mod", lambda a, b: a % b, 2, 2),
    "pow": PrimitiveProcedure("pow", lambda a, b: a ** b, 2, 2),
    "abs": PrimitiveProcedure("abs", lambda a: abs(a), 1, 1),
    "max": PrimitiveProcedure("max", lambda *xs: max(xs), 1),
    "min": PrimitiveProcedure("min", lambda *xs: min(xs), 1),
    "int": PrimitiveProcedure("int", lambda a: int(a), 1, 1),
    "float": PrimitiveProcedure("float", lambda a: float(a), 1, 1),
}
