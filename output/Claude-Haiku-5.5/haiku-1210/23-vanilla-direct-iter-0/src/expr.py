"""Expression tree, runtime values, evaluation and built-in functions."""

import operator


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

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = dict(env)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return _eval_checked(self.body, new_env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return self.__str__()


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
            if len(args) == 0:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least one argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s) "
                f"but got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments "
                    f"but got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, complex):
            raise ValueError(f"'{self.name}' produced a non-real result")
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return self.__str__()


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
        fn = _eval_checked(self.operator, env)
        args = [_eval_checked(operand, env) for operand in self.operands]
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if value is None:
        return "undefined value"
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


def _eval_checked(expr, env):
    """Evaluate expr and make sure it produced a value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def _variadic(fn):
    return lambda *xs: fn(xs)


global_env = {
    "add": PrimitiveFunction("add", operator.add, 2),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", operator.mul, 2),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", _variadic(max), None),
    "min": PrimitiveFunction("min", _variadic(min), None),
    "int": PrimitiveFunction("int", int, 1),
    "float": PrimitiveFunction("float", float, 1),
}
