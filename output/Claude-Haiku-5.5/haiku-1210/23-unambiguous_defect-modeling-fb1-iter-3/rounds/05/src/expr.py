"""Abstract syntax tree node classes, runtime values and built-in functions."""

import math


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


def _type_name(v):
    if isinstance(v, Number):
        return "number"
    if isinstance(v, LambdaFunction):
        return "lambda function"
    if isinstance(v, PrimitiveFunction):
        return "primitive function"
    return type(v).__name__


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments for lambda: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        frame = dict(self.env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity: required number of arguments, or None for variadic (at least one argument).
    fn: Python callable receiving plain Python numbers.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments for '{self.name}': at least one argument is required"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for '{self.name}': expected {self.arity} "
                f"argument(s), got {len(args)}"
            )
        nums = []
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': expected number, "
                    f"got {_type_name(a)}"
                )
            nums.append(a.value)
        return Number(self.fn(*nums))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, arity={self.arity!r})"


class Expr:
    """Base class of expression nodes. eval returns a Value, or None for undefined names."""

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
    """A name reference. Evaluates to None if the name is not bound in env."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator applied to a list of operand expressions."""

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
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: '{fn}' is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(*xs):
    if len(xs) == 1:
        return -xs[0]
    if len(xs) == 2:
        return xs[0] - xs[1]
    raise TypeError(f"Invalid arguments for 'sub': expected 1 or 2 arguments, got {len(xs)}")


def _pow(a, b):
    result = a ** b
    if isinstance(result, complex):
        raise ValueError("math domain error: result is not a real number")
    return result


def _build_global_env():
    table = [
        (("add", "+"), 2, lambda a, b: a + b),
        (("sub", "-"), None, _sub),
        (("mul", "*"), 2, lambda a, b: a * b),
        (("div", "/"), 2, lambda a, b: a / b),
        (("mod", "%"), 2, lambda a, b: a % b),
        (("pow",), 2, _pow),
        (("neg",), 1, lambda a: -a),
        (("abs",), 1, abs),
        (("max",), None, max),
        (("min",), None, min),
        (("floor",), 1, math.floor),
        (("ceil",), 1, math.ceil),
        (("round",), 1, round),
        (("sqrt",), 1, math.sqrt),
        (("int",), 1, int),
        (("float",), 1, float),
    ]
    env = {}
    for names, arity, fn in table:
        for name in names:
            env[name] = PrimitiveFunction(name, fn, arity)
    return env


global_env = _build_global_env()
