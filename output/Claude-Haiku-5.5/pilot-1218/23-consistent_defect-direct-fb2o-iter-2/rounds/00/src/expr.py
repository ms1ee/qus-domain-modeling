"""Expressions (AST nodes), values, and the evaluator."""

import functools
import operator


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"Undefined name: {expr.string}"
    return "Undefined name"


class Value:
    """Base class of all runtime values."""

    def apply(self, args, env):
        raise TypeError("Invalid arguments: value is not callable")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def apply(self, args, env):
        raise TypeError(f"Invalid arguments: {self} is not callable")

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args=0, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env):
        n = len(args)
        if self.max_args is None:
            expected = f"at least {self.min_args}"
        elif self.min_args == self.max_args:
            expected = f"{self.min_args}"
        else:
            expected = f"{self.min_args} to {self.max_args}"
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments: {self.name} got {n} argument(s), expected {expected}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires number arguments, "
                    f"got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Dynamic scoping: start from the caller's environment; closure bindings
        # and parameters take precedence.
        frame = env.copy()
        frame.update(self.env)
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        if result is None:
            raise NameError(_undefined_message(self.body))
        return result

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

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
    """A name reference; evaluates to None if the name is not defined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        if self.string in env:
            return env[self.string]
        return None

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            raise NameError(_undefined_message(self.operator))
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)
        return op.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    'add': PrimitiveFunction('add', lambda *v: sum(v), 0, None),
    'mul': PrimitiveFunction(
        'mul', lambda *v: functools.reduce(operator.mul, v, 1), 0, None
    ),
    'sub': PrimitiveFunction('sub', operator.sub, 2, 2),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2, 2),
    'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2, 2),
    'mod': PrimitiveFunction('mod', operator.mod, 2, 2),
    'pow': PrimitiveFunction('pow', operator.pow, 2, 2),
    'abs': PrimitiveFunction('abs', abs, 1, 1),
    'max': PrimitiveFunction('max', max, 1, None),
    'min': PrimitiveFunction('min', min, 1, None),
    'int': PrimitiveFunction('int', int, 1, 1),
    'float': PrimitiveFunction('float', float, 1, 1),
}
