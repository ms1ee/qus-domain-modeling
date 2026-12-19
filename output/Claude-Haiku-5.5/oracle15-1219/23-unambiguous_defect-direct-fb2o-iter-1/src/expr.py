"""Expression classes, runtime values, and built-in functions for PyCombinator."""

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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class LambdaProcedure(Procedure):
    """A user-defined function created by a lambda expression (a closure)."""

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
        child_env = self.env.copy()
        child_env.update(zip(self.parameters, args))
        return _evaluate_operand(self.body, child_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_description(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return f"exactly {self.min_args}"
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected "
                f"{self._arity_description()} argument(s), got {count}"
            )
        for index, arg in enumerate(args, start=1):
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': argument {index} must be "
                    f"a number, got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class Expr:
    """Base class for expression nodes of the abstract syntax tree."""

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
    """A name (variable or built-in function reference)."""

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
        fn = _evaluate_operand(self.operator, env)
        args = [_evaluate_operand(operand, env) for operand in self.operands]
        if isinstance(fn, Procedure):
            return fn.apply(args)
        raise TypeError(
            f"Invalid arguments: cannot call {_type_name(fn)} {fn} as a function"
        )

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


def _evaluate_operand(expr, env):
    """Evaluate an expression that must produce a value; raise NameError otherwise."""
    value = expr.eval(env)
    if value is None:
        raise NameError(f"name '{expr.string}' is not defined")
    return value


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaProcedure):
        return "lambda function"
    if isinstance(value, PrimitiveProcedure):
        return "primitive function"
    return type(value).__name__


def _power(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


def _make_global_env():
    table = {
        "add": (lambda *xs: sum(xs), 0, None),
        "mul": (lambda *xs: math.prod(xs), 0, None),
        "sub": (lambda a, b: a - b, 2, 2),
        "div": (lambda a, b: a / b, 2, 2),
        "floordiv": (lambda a, b: a // b, 2, 2),
        "mod": (lambda a, b: a % b, 2, 2),
        "pow": (_power, 2, 2),
        "neg": (lambda a: -a, 1, 1),
        "abs": (abs, 1, 1),
        "max": (lambda *xs: max(xs), 1, None),
        "min": (lambda *xs: min(xs), 1, None),
        "int": (int, 1, 1),
        "float": (float, 1, 1),
        "sqrt": (math.sqrt, 1, 1),
    }
    env = {}
    for name, (fn, low, high) in table.items():
        env[name] = PrimitiveProcedure(name, fn, low, high)

    # Alternative names for the same built-in functions
    aliases = {
        "plus": "add",
        "sum": "add",
        "times": "mul",
        "multiply": "mul",
        "product": "mul",
        "minus": "sub",
        "subtract": "sub",
        "divide": "div",
        "truediv": "div",
        "quotient": "floordiv",
        "truncdiv": "floordiv",
        "modulo": "mod",
        "remainder": "mod",
        "power": "pow",
        "exponent": "pow",
        "negate": "neg",
        "negative": "neg",
        "absolute": "abs",
        "maximum": "max",
        "minimum": "min",
        "integer": "int",
        "to_int": "int",
        "to_float": "float",
        "square_root": "sqrt",
    }
    for alias, target in aliases.items():
        env[alias] = env[target]

    # Operator symbols
    env["+"] = env["add"]
    env["-"] = env["sub"]
    env["*"] = env["mul"]
    env["/"] = env["div"]
    env["//"] = env["floordiv"]
    env["%"] = env["mod"]
    env["**"] = env["pow"]
    return env


global_env = _make_global_env()
