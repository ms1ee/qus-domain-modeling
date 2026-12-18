"""Abstract syntax tree nodes, runtime values and built-in functions."""

import functools
import math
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


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, PrimitiveProcedure):
        return "primitive function"
    if isinstance(value, LambdaProcedure):
        return "lambda function"
    return type(value).__name__


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python.

    `fn` receives plain Python numbers and returns a plain Python number.
    """

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"{self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self._expected_text()} "
                f"argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {_type_name(arg)}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def apply_procedure(procedure, args):
    """Apply a procedure value to a list of argument values."""
    if isinstance(procedure, PrimitiveProcedure):
        return procedure.apply(args)
    if isinstance(procedure, LambdaProcedure):
        if len(args) != len(procedure.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(procedure.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = procedure.env.copy()
        frame.update(zip(procedure.parameters, args))
        return procedure.body.eval(frame)
    raise TypeError(f"Invalid arguments: {_type_name(procedure)} value is not callable")


class CallExpr(Expr):
    """A call expression such as f(a, b)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        procedure = self.operator.eval(env)
        if procedure is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_procedure(procedure, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for value in rest:
        result -= value
    return result


def _add(*values):
    return sum(values)


def _mul(*values):
    return functools.reduce(operator.mul, values, 1)


def _div(a, b):
    return a / b


def _mod(a, b):
    return a % b


def _pow(a, b):
    return a ** b


def _abs(a):
    return abs(a)


def _max(*values):
    return max(values)


def _min(*values):
    return min(values)


def _floor(a):
    return math.floor(a)


def _ceil(a):
    return math.ceil(a)


def _round(a):
    return round(a)


def _int(a):
    return int(a)


def _float(a):
    return float(a)


def _sqrt(a):
    return math.sqrt(a)


global_env = {
    'add': PrimitiveProcedure('add', _add, 0, None),
    'sub': PrimitiveProcedure('sub', _sub, 1, None),
    'mul': PrimitiveProcedure('mul', _mul, 0, None),
    'div': PrimitiveProcedure('div', _div, 2, 2),
    'mod': PrimitiveProcedure('mod', _mod, 2, 2),
    'pow': PrimitiveProcedure('pow', _pow, 2, 2),
    'abs': PrimitiveProcedure('abs', _abs, 1, 1),
    'max': PrimitiveProcedure('max', _max, 1, None),
    'min': PrimitiveProcedure('min', _min, 1, None),
    'floor': PrimitiveProcedure('floor', _floor, 1, 1),
    'ceil': PrimitiveProcedure('ceil', _ceil, 1, 1),
    'round': PrimitiveProcedure('round', _round, 1, 1),
    'sqrt': PrimitiveProcedure('sqrt', _sqrt, 1, 1),
    'int': PrimitiveProcedure('int', _int, 1, 1),
    'float': PrimitiveProcedure('float', _float, 1, 1),
}
