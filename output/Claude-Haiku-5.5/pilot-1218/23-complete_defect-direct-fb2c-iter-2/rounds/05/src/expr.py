"""Expression AST nodes, runtime values, and the global environment."""

import math


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"name '{expr.string}' is not defined"
    return "expression has no value"


def _type_name(value):
    if isinstance(value, Number):
        return "Number"
    if isinstance(value, LambdaFunction):
        return "LambdaFunction"
    if isinstance(value, PrimitiveFunction):
        return "PrimitiveFunction"
    return type(value).__name__


class Expr:
    """Base class for all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Number:
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class LambdaFunction:
    """A user-defined function with a captured (closure) environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: argument count mismatch (参数个数不匹配): "
                f"expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise NameError(_undefined_message(self.body))
        return result

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction:
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: argument count mismatch (参数个数不匹配): "
                f"{self.name} expects {expected} argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: type mismatch (类型不匹配): "
                    f"{self.name} expects Number, got {_type_name(arg)}"
                )
        return Number(self.fn([arg.value for arg in args]))

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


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
        func = self.operator.eval(env)
        if func is None:
            raise NameError(_undefined_message(self.operator))
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)
        if not isinstance(func, (LambdaFunction, PrimitiveFunction)):
            raise TypeError(
                f"Invalid arguments: type mismatch (类型不匹配): "
                f"{_type_name(func)} is not a function"
            )
        return func.apply(args)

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


def _builtin_add(xs):
    return sum(xs)


def _builtin_mul(xs):
    return math.prod(xs)


def _builtin_sub(xs):
    return xs[0] - xs[1]


def _builtin_truediv(xs):
    return xs[0] / xs[1]


def _builtin_floordiv(xs):
    return xs[0] // xs[1]


def _builtin_mod(xs):
    return xs[0] % xs[1]


def _builtin_pow(xs):
    return xs[0] ** xs[1]


def _builtin_abs(xs):
    return abs(xs[0])


def _builtin_max(xs):
    return max(xs)


def _builtin_min(xs):
    return min(xs)


def _builtin_int(xs):
    return int(xs[0])


def _builtin_float(xs):
    return float(xs[0])


global_env = {
    "add": PrimitiveFunction("add", _builtin_add, 0, None),
    "sub": PrimitiveFunction("sub", _builtin_sub, 2, 2),
    "mul": PrimitiveFunction("mul", _builtin_mul, 0, None),
    "truediv": PrimitiveFunction("truediv", _builtin_truediv, 2, 2),
    "floordiv": PrimitiveFunction("floordiv", _builtin_floordiv, 2, 2),
    "mod": PrimitiveFunction("mod", _builtin_mod, 2, 2),
    "pow": PrimitiveFunction("pow", _builtin_pow, 2, 2),
    "abs": PrimitiveFunction("abs", _builtin_abs, 1, 1),
    "max": PrimitiveFunction("max", _builtin_max, 1, None),
    "min": PrimitiveFunction("min", _builtin_min, 1, None),
    "int": PrimitiveFunction("int", _builtin_int, 1, 1),
    "float": PrimitiveFunction("float", _builtin_float, 1, 1),
}
