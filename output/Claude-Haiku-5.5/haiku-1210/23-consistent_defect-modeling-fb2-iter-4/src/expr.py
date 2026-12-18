"""Expression tree, runtime values and evaluation for PyCombinator."""

import operator


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value (int or float)."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction(Value):
    """A user-defined anonymous function with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity >= 0 means a fixed number of arguments; arity == -1 means one or more
    arguments (variadic).
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


def checked_eval(expr, env):
    """Evaluate expr and raise NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def apply_function(func, args, env):
    """Apply a function value to a list of argument values.

    Dynamic scoping: a lambda body is evaluated in a copy of the caller's
    environment, overlaid with the function's captured environment and then
    with the parameter bindings.
    """
    if isinstance(func, PrimitiveFunction):
        if func.arity >= 0 and len(args) != func.arity:
            raise TypeError(
                f"Invalid arguments: '{func.name}' expects {func.arity} "
                f"argument(s), got {len(args)}"
            )
        if func.arity < 0 and len(args) == 0:
            raise TypeError(
                f"Invalid arguments: '{func.name}' expects at least 1 argument"
            )
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments: '{func.name}' requires numeric arguments"
            )
        return func.fn(*args)

    if isinstance(func, LambdaFunction):
        if len(args) != len(func.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(func.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = env.copy()
        new_env.update(func.env)
        new_env.update(zip(func.parameters, args))
        return checked_eval(func.body, new_env)

    raise TypeError(f"Invalid arguments: {func} is not callable")


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name."""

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
        func = checked_eval(self.operator, env)
        args = [checked_eval(operand, env) for operand in self.operands]
        return apply_function(func, args, env)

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


def _make_binary(op):
    def fn(a, b):
        return Number(op(a.value, b.value))
    return fn


def _make_unary(op):
    def fn(a):
        return Number(op(a.value))
    return fn


def _make_variadic(op):
    def fn(*args):
        return Number(op(a.value for a in args))
    return fn


_BINARY_OPS = {
    "add": operator.add,
    "sub": operator.sub,
    "mul": operator.mul,
    "truediv": operator.truediv,
    "floordiv": operator.floordiv,
    "mod": operator.mod,
    "pow": operator.pow,
}

global_env = {}

for _name, _op in _BINARY_OPS.items():
    global_env[_name] = PrimitiveFunction(_name, _make_binary(_op), 2)

global_env["abs"] = PrimitiveFunction("abs", _make_unary(abs), 1)
global_env["int"] = PrimitiveFunction("int", _make_unary(int), 1)
global_env["float"] = PrimitiveFunction("float", _make_unary(float), 1)
global_env["max"] = PrimitiveFunction("max", _make_variadic(max), -1)
global_env["min"] = PrimitiveFunction("min", _make_variadic(min), -1)
