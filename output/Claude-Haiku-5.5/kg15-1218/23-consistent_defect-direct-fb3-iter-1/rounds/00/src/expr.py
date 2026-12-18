"""Expression tree, runtime values and the evaluator for PyCombinator."""

import operator


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""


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

    arity is the required number of arguments, or None for a variadic
    function that accepts one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: {self.name} requires at least 1 argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}")
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(
                f"Invalid arguments: {self.name} only accepts numeric values")
        return Number(self.fn(*(a.value for a in args)))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function together with the environment it was defined in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        """Apply the function.

        The body is evaluated in a frame built from the caller's environment
        (dynamic scoping), overridden by the bindings captured at definition
        time (closure), and finally by the parameter bindings.
        """
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        frame = dict(caller_env)
        frame.update(self.env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def apply_function(fn, args, env):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        return fn.apply(args, env)
    raise TypeError(f"Invalid arguments: {fn} is not callable")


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
    """A variable or function name."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return apply_function(fn, args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is not defined, or None."""
    if isinstance(expr, Name):
        if expr.string not in env and expr.string not in bound:
            return expr.string
        return None
    if isinstance(expr, CallExpr):
        found = find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

_BUILTINS = {
    'add': (operator.add, 2),
    'sub': (operator.sub, 2),
    'mul': (operator.mul, 2),
    'truediv': (operator.truediv, 2),
    'floordiv': (operator.floordiv, 2),
    'mod': (operator.mod, 2),
    'pow': (operator.pow, 2),
    'abs': (abs, 1),
    'max': (max, None),
    'min': (min, None),
    'int': (int, 1),
    'float': (float, 1),
}

global_env = {
    _name: PrimitiveFunction(_name, _fn, _arity)
    for _name, (_fn, _arity) in _BUILTINS.items()
}
