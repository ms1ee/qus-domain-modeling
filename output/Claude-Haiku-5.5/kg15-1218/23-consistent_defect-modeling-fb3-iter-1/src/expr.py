"""Expression tree and evaluation for PyCombinator."""

import operator

MAX_RECURSION_DEPTH = 1000
_call_depth = 0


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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args, env):
        raise NotImplementedError


class PrimitiveFunction(Procedure):
    """A built-in function implemented in Python.

    arity is None for variadic functions.
    """

    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args, env=None):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"at least one argument required")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments for '{self.name}': "
                f"expected {self.arity} argument(s), got {len(args)}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"numeric values required, got {_type_name(arg)}")
        try:
            result = self.fn(*[arg.value for arg in args])
        except TypeError as e:
            raise TypeError(f"Invalid arguments for '{self.name}': {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Procedure):
    """A user-defined function.

    The body is evaluated in the environment of the caller (dynamic scoping).
    The captured environment supplies names that the caller does not provide,
    which gives closures access to their defining scope.
    """

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        global _call_depth
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments for lambda: "
                f"expected {len(self.parameters)} argument(s), got {len(args)}")
        local = dict(self.env)
        local.update(env)
        local.update(zip(self.parameters, args))
        if _call_depth >= MAX_RECURSION_DEPTH:
            raise RecursionError("Maximum recursion depth exceeded")
        _call_depth += 1
        try:
            return self.body.eval(local)
        finally:
            _call_depth -= 1

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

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
    """A variable or function name. Evaluates to None if unbound."""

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

    @property
    def argumentCount(self):
        return len(self.operands)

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
        if not isinstance(fn, Procedure):
            raise TypeError(f"Invalid arguments: {_type_name(fn)} is not a function")
        return fn.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition: fn [params]: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    "add": PrimitiveFunction("add", operator.add, 2),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", operator.mul, 2),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", lambda *xs: max(xs), None),
    "min": PrimitiveFunction("min", lambda *xs: min(xs), None),
    "int": PrimitiveFunction("int", int, 1),
    "float": PrimitiveFunction("float", float, 1),
}
