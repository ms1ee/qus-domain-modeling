"""Expressions, values, evaluation and built-in functions."""

import builtins as _builtins
import operator as _operator


# ---------------------------------------------------------------------------
# Values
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


class PrimitiveProcedure(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def call(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {n}"
            )
        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {_describe(arg)}"
                )
            raw.append(arg.value)
        result = self.fn(*raw)
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _describe(value):
    if isinstance(value, Number):
        return f"number {value}"
    if isinstance(value, LambdaProcedure):
        return "lambda function"
    if isinstance(value, PrimitiveProcedure):
        return f"primitive function '{value.name}'"
    return repr(value)


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"name '{expr.string}' is not defined"
    return "expression evaluated to an undefined name"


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
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(_undefined_message(self.operator))

        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)

        if isinstance(fn, PrimitiveProcedure):
            return fn.call(args)

        if isinstance(fn, LambdaProcedure):
            if len(args) != len(fn.parameters):
                raise TypeError(
                    f"Invalid arguments: lambda expects {len(fn.parameters)} "
                    f"argument(s), got {len(args)}"
                )
            # Dynamic scoping: the body sees the caller's environment.
            # The closure's captured environment provides lexically captured
            # variables, and the parameters are bound last.
            new_env = dict(env)
            new_env.update(fn.env)
            new_env.update(zip(fn.parameters, args))
            result = fn.body.eval(new_env)
            if result is None:
                raise NameError(_undefined_message(fn.body))
            return result

        raise TypeError(f"Invalid arguments: {_describe(fn)} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition."""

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

global_env = {
    'add': PrimitiveProcedure('add', _operator.add, 2, 2),
    'sub': PrimitiveProcedure('sub', _operator.sub, 2, 2),
    'mul': PrimitiveProcedure('mul', _operator.mul, 2, 2),
    'truediv': PrimitiveProcedure('truediv', _operator.truediv, 2, 2),
    'floordiv': PrimitiveProcedure('floordiv', _operator.floordiv, 2, 2),
    'mod': PrimitiveProcedure('mod', _operator.mod, 2, 2),
    'pow': PrimitiveProcedure('pow', _operator.pow, 2, 2),
    'abs': PrimitiveProcedure('abs', _builtins.abs, 1, 1),
    'max': PrimitiveProcedure('max', _builtins.max, 1, None),
    'min': PrimitiveProcedure('min', _builtins.min, 1, None),
    'int': PrimitiveProcedure('int', _builtins.int, 1, 1),
    'float': PrimitiveProcedure('float', _builtins.float, 1, 1),
}
