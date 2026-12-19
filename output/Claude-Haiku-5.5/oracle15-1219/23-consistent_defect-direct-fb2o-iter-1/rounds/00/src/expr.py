"""Expression tree, runtime values and evaluation for PyCombinator."""

import math


def evaluate_expr(expr, env):
    """Evaluate an expression and raise NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if hasattr(expr, 'string'):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


class Value:
    """Base class of all runtime values."""

    def apply(self, args, env):
        raise TypeError(f"Invalid arguments: {self} is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _arity_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args, env):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self._arity_text()} "
                f"argument(s), got {count}")
        numbers = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, got {arg}")
            numbers.append(arg.value)
        return Number(self.fn(*numbers))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function (closure).

    The body is evaluated in the caller's environment (dynamic scoping),
    overridden by the variables captured at definition time (closure), and
    finally by the parameter bindings.
    """

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        frame = dict(env)
        frame.update(self.env)
        frame.update(zip(self.parameters, args))
        return evaluate_expr(self.body, frame)

    def __str__(self):
        if self.parameters:
            return f"<lambda {', '.join(self.parameters)}>"
        return "<lambda>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
        self.operands = operands

    def eval(self, env):
        function = evaluate_expr(self.operator, env)
        args = [evaluate_expr(operand, env) for operand in self.operands]
        return function.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(list(self.parameters), self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _sub(first, *rest):
    if not rest:
        return -first
    result = first
    for value in rest:
        result -= value
    return result


global_env = {
    'add': PrimitiveFunction('add', lambda *xs: sum(xs), 0, None),
    'sub': PrimitiveFunction('sub', _sub, 1, None),
    'mul': PrimitiveFunction('mul', lambda *xs: math.prod(xs), 0, None),
    'truediv': PrimitiveFunction('truediv', lambda a, b: a / b, 2, 2),
    'floordiv': PrimitiveFunction('floordiv', lambda a, b: a // b, 2, 2),
    'mod': PrimitiveFunction('mod', lambda a, b: a % b, 2, 2),
    'pow': PrimitiveFunction('pow', lambda a, b: a ** b, 2, 2),
    'abs': PrimitiveFunction('abs', lambda a: abs(a), 1, 1),
    'max': PrimitiveFunction('max', lambda *xs: max(xs), 1, None),
    'min': PrimitiveFunction('min', lambda *xs: min(xs), 1, None),
    'int': PrimitiveFunction('int', lambda a: int(a), 1, 1),
    'float': PrimitiveFunction('float', lambda a: float(a), 1, 1),
}
