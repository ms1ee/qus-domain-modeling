"""Expressions, values, and the built-in environment for PyCombinator."""

import math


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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    implementation takes a list of Values and returns a Value.
    """

    def __init__(self, name, implementation):
        self.name = name
        self.implementation = implementation

    def apply(self, args):
        return self.implementation(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function together with its closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
    """A variable or built-in function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _require_defined(expr, value):
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined value")
    return value


def apply_procedure(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = fn.env.copy()
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {fn} is not a function")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = _require_defined(self.operator, self.operator.eval(env))
        args = [_require_defined(op, op.eval(env)) for op in self.operands]
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _describe(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _numeric_primitive(name, func, min_args, max_args):
    """Create a primitive that applies func to numeric arguments."""

    if max_args is None:
        expected = f"at least {min_args}"
    elif min_args == max_args:
        expected = f"{min_args}"
    else:
        expected = f"{min_args} to {max_args}"

    def implementation(args):
        if len(args) < min_args or (max_args is not None and len(args) > max_args):
            raise TypeError(
                f"Invalid arguments: {name} expects {expected} argument(s), "
                f"got {len(args)}"
            )
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {name} expects numeric arguments, "
                    f"got {_describe(arg)}"
                )
            numbers.append(arg.value)
        return Number(func(*numbers))

    return PrimitiveFunction(name, implementation)


global_env = {
    "add": _numeric_primitive("add", lambda *xs: sum(xs), 1, None),
    "sub": _numeric_primitive("sub", lambda a, b: a - b, 2, 2),
    "mul": _numeric_primitive("mul", lambda *xs: math.prod(xs), 1, None),
    "truediv": _numeric_primitive("truediv", lambda a, b: a / b, 2, 2),
    "floordiv": _numeric_primitive("floordiv", lambda a, b: a // b, 2, 2),
    "mod": _numeric_primitive("mod", lambda a, b: a % b, 2, 2),
    "pow": _numeric_primitive("pow", lambda a, b: a ** b, 2, 2),
    "abs": _numeric_primitive("abs", lambda a: abs(a), 1, 1),
    "max": _numeric_primitive("max", lambda *xs: max(xs), 1, None),
    "min": _numeric_primitive("min", lambda *xs: min(xs), 1, None),
    "int": _numeric_primitive("int", lambda a: int(a), 1, 1),
    "float": _numeric_primitive("float", lambda a: float(a), 1, 1),
}
