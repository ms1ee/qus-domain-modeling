"""Abstract syntax tree expressions, runtime values and built-in functions."""

import operator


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


def _arity_error(name, expected, got):
    if expected is None:
        expectation = "at least 1 argument"
    else:
        expectation = f"{expected} argument(s)"
    return TypeError(
        f"Invalid arguments for '{name}': expected {expectation}, got {got}"
    )


class PrimitiveFunction(Value):
    """A built-in function operating on numbers.

    arity is the required number of arguments, or None for a variadic
    function that requires at least one argument.
    """

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"

    def apply(self, args):
        n = len(args)
        if self.arity is None:
            if n < 1:
                raise _arity_error(self.name, None, n)
        elif n != self.arity:
            raise _arity_error(self.name, self.arity, n)
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError("Undefined name in lambda body")
        return result


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

def _describe(expr):
    if isinstance(expr, Name):
        return expr.string
    return repr(expr)


class Expr:
    """Base class for expressions."""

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
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(f"Undefined name: {_describe(self.operator)}")
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(f"Undefined name: {_describe(operand)}")
            args.append(value)
        if not isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            raise TypeError(f"Value {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

global_env = {
    'add': PrimitiveFunction('add', operator.add, 2),
    'sub': PrimitiveFunction('sub', operator.sub, 2),
    'mul': PrimitiveFunction('mul', operator.mul, 2),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2),
    'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2),
    'mod': PrimitiveFunction('mod', operator.mod, 2),
    'pow': PrimitiveFunction('pow', operator.pow, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', lambda *xs: max(xs), None),
    'min': PrimitiveFunction('min', lambda *xs: min(xs), None),
    'int': PrimitiveFunction('int', int, 1),
    'float': PrimitiveFunction('float', float, 1),
}
