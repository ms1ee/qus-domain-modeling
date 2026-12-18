"""Expression AST nodes, runtime values, and built-in functions for PyCombinator."""

import functools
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

    def __eq__(self, other):
        if isinstance(other, Number):
            return self.value == other.value
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self):
        return hash(self.value)


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    @property
    def arity(self):
        return len(self.parameters)

    def call(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is an exact argument count, or None for variadic (at least one argument).
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def call(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} "
                f"argument(s), got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_value(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
        return fn.call(args)
    raise TypeError(f"Invalid arguments: {fn} is not a function")


class Expr:
    """Base class for expression AST nodes."""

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

    def __eq__(self, other):
        return isinstance(other, Literal) and self.value == other.value

    def __hash__(self):
        return hash(("Literal", self.value))


class Name(Expr):
    """A name reference. eval returns None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"

    def __eq__(self, other):
        return isinstance(other, Name) and self.string == other.string

    def __hash__(self):
        return hash(("Name", self.string))


class CallExpr(Expr):
    """A function call expression."""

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
        return apply_value(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"

    def __eq__(self, other):
        return (isinstance(other, CallExpr)
                and self.operator == other.operator
                and self.operands == other.operands)

    def __hash__(self):
        return hash(("CallExpr", id(self)))


class LambdaExpr(Expr):
    """A lambda expression that creates a closure over the live enclosing environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"

    def __eq__(self, other):
        return (isinstance(other, LambdaExpr)
                and self.parameters == other.parameters
                and self.body == other.body)

    def __hash__(self):
        return hash(("LambdaExpr", tuple(self.parameters)))


def _variadic_mul(*xs):
    return functools.reduce(operator.mul, xs, 1)


global_env = {
    'add': PrimitiveFunction('add', lambda *xs: sum(xs), None),
    'sub': PrimitiveFunction('sub', lambda a, b: a - b, 2),
    'mul': PrimitiveFunction('mul', _variadic_mul, None),
    'truediv': PrimitiveFunction('truediv', lambda a, b: a / b, 2),
    'abs': PrimitiveFunction('abs', lambda a: abs(a), 1),
    'max': PrimitiveFunction('max', lambda *xs: max(xs), None),
    'min': PrimitiveFunction('min', lambda *xs: min(xs), None),
}
