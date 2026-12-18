"""Expression classes, runtime values, and built-in functions."""

import math
import operator


def _describe(value):
    if value is None:
        return "undefined"
    return str(value)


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

    def apply(self, args, env):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {count}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {_describe(arg)}")
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function created by a lambda expression.

    Dynamic scoping: the body is evaluated in a copy of the caller's
    environment updated with the parameter bindings. Variables captured
    at definition time are used as a fallback (closure) when the caller
    does not define them.
    """

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        new_env = env.copy()
        for name, value in self.env.items():
            new_env.setdefault(name, value)
        new_env.update(zip(self.parameters, args))
        return _eval_value(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _eval_value(expr, env):
    """Evaluate expr and make sure it produced a defined value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: '{expr.string}'")
        raise NameError("Undefined name in expression")
    return value


class Expr:
    """Base class for all expressions."""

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
        self.operands = operands

    def eval(self, env):
        procedure = _eval_value(self.operator, env)
        args = [_eval_value(operand, env) for operand in self.operands]
        if not isinstance(procedure, Procedure):
            raise TypeError(
                f"Invalid arguments: {_describe(procedure)} is not a function")
        return procedure.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(a, *rest):
    if not rest:
        return -a
    result = a
    for b in rest:
        result -= b
    return result


global_env = {
    'add': PrimitiveProcedure('add', lambda *xs: sum(xs), 0),
    'sub': PrimitiveProcedure('sub', _sub, 1),
    'mul': PrimitiveProcedure('mul', lambda *xs: math.prod(xs), 0),
    'truediv': PrimitiveProcedure('truediv', operator.truediv, 2, 2),
    'floordiv': PrimitiveProcedure('floordiv', operator.floordiv, 2, 2),
    'mod': PrimitiveProcedure('mod', operator.mod, 2, 2),
    'pow': PrimitiveProcedure('pow', pow, 2, 2),
    'abs': PrimitiveProcedure('abs', abs, 1, 1),
    'max': PrimitiveProcedure('max', max, 1),
    'min': PrimitiveProcedure('min', min, 1),
    'int': PrimitiveProcedure('int', int, 1, 1),
    'float': PrimitiveProcedure('float', float, 1, 1),
}
