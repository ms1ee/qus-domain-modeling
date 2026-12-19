"""Expression tree, values, built-in functions and evaluation logic."""

import builtins as _builtins
import functools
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


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def call(self, args):
        """Apply the primitive to a list of Values."""
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for {self.name}: "
                    f"expected numbers, got {type(arg).__name__}"
                )
        try:
            result = self.fn(*[arg.value for arg in args])
        except (TypeError, ValueError) as err:
            raise TypeError(f"Invalid arguments for {self.name}: {err}") from err
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined anonymous function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env  # closure environment (dict)

    def apply(self, args, caller_env):
        """Apply the function.

        The body is evaluated in a copy of the caller's environment (dynamic
        scoping), updated with the captured closure bindings and then with the
        parameter bindings.
        """
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = dict(caller_env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        if result is None:
            raise NameError(_undefined_message(self.body))
        return result

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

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
    """A variable or built-in function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _undefined_message(expr):
    if isinstance(expr, Name):
        return f"Undefined name '{expr.string}'"
    return "Undefined name"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = self.operator.eval(env)
        if fn is None:
            raise NameError(_undefined_message(self.operator))
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                raise NameError(_undefined_message(operand))
            args.append(value)
        if isinstance(fn, PrimitiveFunction):
            return fn.call(args)
        if isinstance(fn, LambdaFunction):
            return fn.apply(args, env)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_builtins():
    table = {
        "add": lambda *xs: functools.reduce(operator.add, xs),
        "sub": operator.sub,
        "mul": lambda *xs: functools.reduce(operator.mul, xs),
        "truediv": operator.truediv,
        "floordiv": operator.floordiv,
        "mod": operator.mod,
        "pow": _builtins.pow,
        "abs": _builtins.abs,
        "max": lambda *xs: _builtins.max(xs),
        "min": lambda *xs: _builtins.min(xs),
        "int": lambda x: int(x),
        "float": lambda x: float(x),
    }
    return {name: PrimitiveFunction(name, fn) for name, fn in table.items()}


global_env = _make_builtins()
