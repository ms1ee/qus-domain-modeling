"""Expression trees and runtime values for PyCombinator."""

import operator as _operator


class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError(f"Invalid arguments: {self} is not callable")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python. arity < 0 means variadic (at least one argument)."""

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {len(args)}"
            )
        if self.arity < 0 and len(args) == 0:
            raise TypeError(f"Invalid arguments: {self.name} expects at least 1 argument")
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, got {_type_name(a)}"
                )
        result = self.fn(*[a.value for a in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return eval_expr(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


def eval_expr(expr, env):
    """Evaluate expr in env; raise NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name '{expr.string}'")
        raise NameError("Undefined name")
    return value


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
    """A variable or built-in function name."""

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
        fn = eval_expr(self.operator, env)
        args = [eval_expr(op, env) for op in self.operands]
        return fn.apply(args)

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


def _max(*xs):
    return max(xs) if len(xs) > 1 else xs[0]


def _min(*xs):
    return min(xs) if len(xs) > 1 else xs[0]


global_env = {
    "add": PrimitiveFunction("add", 2, _operator.add),
    "sub": PrimitiveFunction("sub", 2, _operator.sub),
    "mul": PrimitiveFunction("mul", 2, _operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, _operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, _operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, _operator.mod),
    "pow": PrimitiveFunction("pow", 2, _operator.pow),
    "abs": PrimitiveFunction("abs", 1, abs),
    "max": PrimitiveFunction("max", -1, _max),
    "min": PrimitiveFunction("min", -1, _min),
    "int": PrimitiveFunction("int", 1, int),
    "float": PrimitiveFunction("float", 1, float),
}
