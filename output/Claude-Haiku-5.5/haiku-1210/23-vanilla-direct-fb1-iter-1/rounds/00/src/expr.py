"""Expression tree, runtime values, evaluation and built-in functions."""

import functools
import operator

# Stores the reason of the most recent evaluation failure (e.g. undefined name).
_last_error = None


def report_error(message):
    """Record the reason of an evaluation failure."""
    global _last_error
    _last_error = message


def pop_error():
    """Return the recorded failure reason (or None) and clear it."""
    global _last_error
    message = _last_error
    _last_error = None
    return message


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaProcedure):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "built-in function"
    return type(value).__name__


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


class LambdaProcedure(Value):
    """A user-defined function created by a lambda expression (a closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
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
        return "<lambda>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function operating on numeric values."""

    def __init__(self, name, function, min_args, max_args=None):
        self.name = name
        self.function = function
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = str(self.min_args)
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {_type_name(arg)}"
                )
        return Number(self.function(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class Expr:
    """Base class for expression tree nodes."""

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
        if self.string in env:
            return env[self.string]
        report_error(f"Undefined name: '{self.string}'")
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        operator_value = self.operator.eval(env)
        if operator_value is None:
            return None
        arguments = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            arguments.append(value)
        if not isinstance(operator_value, (LambdaProcedure, PrimitiveFunction)):
            raise TypeError(f"'{operator_value}' is not callable")
        return operator_value.apply(arguments)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _pow(base, exponent):
    result = base ** exponent
    if isinstance(result, complex):
        raise ValueError("pow() result is not a real number")
    return result


def _add(*xs):
    return functools.reduce(operator.add, xs)


def _mul(*xs):
    return functools.reduce(operator.mul, xs)


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", _add, 1),
    "sub": PrimitiveFunction("sub", operator.sub, 2, 2),
    "mul": PrimitiveFunction("mul", _mul, 1),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2, 2),
    "pow": PrimitiveFunction("pow", _pow, 2, 2),
    "abs": PrimitiveFunction("abs", abs, 1, 1),
    "max": PrimitiveFunction("max", _max, 1),
    "min": PrimitiveFunction("min", _min, 1),
    "int": PrimitiveFunction("int", int, 1, 1),
    "float": PrimitiveFunction("float", float, 1, 1),
}
