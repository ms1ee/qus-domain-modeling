"""Expression AST nodes, runtime values, and the evaluator for PyCombinator."""

import operator as _op

# ---------------------------------------------------------------------------
# Error reporting side channel (used to explain a failed evaluation).
# ---------------------------------------------------------------------------

_last_error = None


def set_error(message):
    global _last_error
    _last_error = message


def last_error():
    return _last_error


def clear_error():
    set_error(None)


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


def _type_name(obj):
    if isinstance(obj, Number):
        return "number"
    if isinstance(obj, (PrimitiveFunction, LambdaFunction)):
        return "function"
    return type(obj).__name__


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    `function` receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, function):
        self.name = name
        self.function = function

    def apply(self, args):
        return self.function(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a captured environment (closure)."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<fn({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _numeric_values(name, args, min_count, max_count=None):
    """Validate argument count and types, returning the raw Python numbers."""
    count = len(args)
    if count < min_count or (max_count is not None and count > max_count):
        if max_count is None:
            expected = f"at least {min_count}"
        elif min_count == max_count:
            expected = f"{min_count}"
        else:
            expected = f"{min_count} to {max_count}"
        raise TypeError(
            f"Invalid arguments: {name} expects {expected} argument(s), got {count}"
        )
    values = []
    for index, arg in enumerate(args, 1):
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: argument {index} of {name} must be a number, "
                f"got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _binary(name, op):
    def function(args):
        a, b = _numeric_values(name, args, 2, 2)
        return Number(op(a, b))
    return PrimitiveFunction(name, function)


def _unary(name, op):
    def function(args):
        (a,) = _numeric_values(name, args, 1, 1)
        return Number(op(a))
    return PrimitiveFunction(name, function)


def _variadic(name, op):
    def function(args):
        values = _numeric_values(name, args, 1)
        return Number(op(values))
    return PrimitiveFunction(name, function)


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

global_env = {
    'add': _binary('add', _op.add),
    'sub': _binary('sub', _op.sub),
    'mul': _binary('mul', _op.mul),
    'truediv': _binary('truediv', _op.truediv),
    'floordiv': _binary('floordiv', _op.floordiv),
    'mod': _binary('mod', _op.mod),
    'pow': _binary('pow', _op.pow),
    'abs': _unary('abs', abs),
    'max': _variadic('max', max),
    'min': _variadic('min', min),
    'int': _unary('int', int),
    'float': _unary('float', float),
}


# ---------------------------------------------------------------------------
# Function application (dynamic scoping with closure support)
# ---------------------------------------------------------------------------

def apply_function(fn, args, env):
    """Apply a runtime function to argument values in the caller's environment.

    The body of a lambda is evaluated in a copy of the caller's environment,
    updated with the captured (closure) bindings and then the parameters.
    """
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: {fn} expects {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        call_env = env.copy()
        call_env.update(fn.env)
        call_env.update(zip(fn.parameters, args))
        return fn.body.eval(call_env)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


# ---------------------------------------------------------------------------
# AST nodes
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
    """A name reference. Returns None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        set_error(f"Undefined name: '{self.string}'")
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operands...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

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
    """A lambda expression: fn [parameters]: body. Captures the environment."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"
