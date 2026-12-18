"""Expression tree, values and built-in functions for PyCombinator."""

import builtins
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
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(("Number", self.value))


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    `arity` is the required number of arguments, or None for a variadic
    function that accepts one or more arguments.
    """

    def __init__(self, name: str, arity, func):
        self.name = name
        self.arity = arity
        self.func = func

    def apply(self, args: list) -> Value:
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    f"Invalid arguments: {self.name} expects at least 1 argument, got 0"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} arguments, "
                f"got {len(args)}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        return Number(self.func(*[arg.value for arg in args]))

    def __str__(self):
        return f"<primitive function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function created by a lambda expression.

    It stores the parameter names, the body expression and the environment
    captured at definition time (used as a fallback for free names).
    """

    def __init__(self, parameters: list, body, env: dict):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args: list, caller_env: dict):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(self.parameters)} arguments, "
                f"got {len(args)}"
            )
        # Dynamic scoping: the body runs in the caller's environment.
        # Captured bindings are used only for names the caller does not bind.
        new_env = dict(caller_env)
        for name, value in self.env.items():
            new_env.setdefault(name, value)
        for name, value in zip(self.parameters, args):
            new_env[name] = value
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

    def eval(self, env: dict):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env: dict):
        return Number(self.value)

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or function name. Evaluates to None if it is unbound."""

    def __init__(self, string: str):
        self.string = string

    def eval(self, env: dict):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands: list):
        self.operator = operator
        self.operands = operands

    def eval(self, env: dict):
        function = self.operator.eval(env)
        if function is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(function, LambdaFunction):
            return function.apply(args, env)
        if isinstance(function, PrimitiveFunction):
            return function.apply(args)
        raise TypeError(f"Invalid arguments: {function} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a LambdaFunction closure."""

    def __init__(self, parameters: list, body: Expr):
        self.parameters = parameters
        self.body = body

    def eval(self, env: dict):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _int_convert(x):
    return int(x)


def _float_convert(x):
    return float(x)


global_env = {
    "add": PrimitiveFunction("add", 2, operator.add),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", 2, operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, operator.mod),
    "pow": PrimitiveFunction("pow", 2, operator.pow),
    "abs": PrimitiveFunction("abs", 1, builtins.abs),
    "max": PrimitiveFunction("max", None, builtins.max),
    "min": PrimitiveFunction("min", None, builtins.min),
    "int": PrimitiveFunction("int", 1, _int_convert),
    "float": PrimitiveFunction("float", 1, _float_convert),
}
