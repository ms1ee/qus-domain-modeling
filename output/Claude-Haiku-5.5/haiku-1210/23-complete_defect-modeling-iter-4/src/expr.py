"""Expression syntax tree, values, and evaluation for PyCombinator."""

import operator


class Value:
    """Base class for runtime values."""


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

    arity is the required number of arguments, or -1 for a variadic
    function accepting one or more arguments.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects {self.arity} "
                    f"argument(s), got {len(args)}")
        elif len(args) == 0:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least one argument")
        for a in args:
            if not isinstance(a, Number) or isinstance(a.value, bool):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments")
        return Number(self.fn(*[a.value for a in args]))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    @property
    def parameterCount(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise NameError("<unknown>")
        return result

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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _describe(expr):
    if isinstance(expr, Name):
        return expr.string
    return "<expression>"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(_describe(self.operator))
        args = []
        for operand in self.operands:
            v = operand.eval(env)
            if v is None:
                raise NameError(_describe(operand))
            args.append(v)
        if isinstance(fn, (PrimitiveFunction, LambdaFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {fn} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    'add': PrimitiveFunction('add', operator.add, 2),
    'sub': PrimitiveFunction('sub', operator.sub, 2),
    'mul': PrimitiveFunction('mul', operator.mul, 2),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', _max, -1),
    'min': PrimitiveFunction('min', _min, -1),
}
