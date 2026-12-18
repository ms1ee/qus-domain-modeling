"""Expression classes, values, and the evaluator for PyCombinator."""

import operator


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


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


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    @property
    def arity(self):
        return len(self.parameters)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    arity is None for variadic functions (at least one argument required).
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least 1 argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), "
                f"got {len(args)}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, "
                    f"got {_type_name(arg)}")
        return Number(self.fn(*[arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


def apply_value(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        return fn.apply(args)
    if isinstance(fn, LambdaFunction):
        if len(args) != fn.arity:
            raise TypeError(
                f"Invalid arguments: lambda expects {fn.arity} argument(s), "
                f"got {len(args)}")
        new_env = fn.env.copy()
        for name, value in zip(fn.parameters, args):
            new_env[name] = value
        return fn.body.eval(new_env)
    raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")


class Expr:
    """Base class for all expressions."""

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


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    'add': PrimitiveFunction('add', operator.add, 2),
    'sub': PrimitiveFunction('sub', operator.sub, 2),
    'mul': PrimitiveFunction('mul', operator.mul, 2),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2),
    'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2),
    'mod': PrimitiveFunction('mod', operator.mod, 2),
    'pow': PrimitiveFunction('pow', operator.pow, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', max, None),
    'min': PrimitiveFunction('min', min, None),
    'int': PrimitiveFunction('int', int, 1),
    'float': PrimitiveFunction('float', float, 1),
}
