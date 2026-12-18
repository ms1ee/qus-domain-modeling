"""Abstract syntax tree nodes, runtime values and the evaluator."""

import math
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


class Procedure(Value):
    """Base class of callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProc(Procedure):
    """A built-in function operating on numbers."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _expected_text(self):
        if self.max_args is None:
            return f"at least {self.min_args}"
        if self.min_args == self.max_args:
            return str(self.min_args)
        return f"{self.min_args} to {self.max_args}"

    def apply(self, args):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            raise TypeError(
                f"Invalid arguments for '{self.name}': "
                f"expected {self._expected_text()} argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments for '{self.name}': "
                    f"expected numbers, got {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProc({self.name!r})"


class LambdaProc(Procedure):
    """A user-defined function: parameters, body and captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaProc({self.parameters!r}, {self.body!r})"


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
        # Returns None when the name is not defined in the environment.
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
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(func, Procedure):
            raise TypeError(f"'{func}' is not callable")
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProc(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_global_env():
    table = [
        ("add", operator.add, 2, 2),
        ("sub", operator.sub, 2, 2),
        ("mul", operator.mul, 2, 2),
        ("div", operator.truediv, 2, 2),
        ("floordiv", operator.floordiv, 2, 2),
        ("mod", operator.mod, 2, 2),
        ("pow", operator.pow, 2, 2),
        ("neg", operator.neg, 1, 1),
        ("abs", abs, 1, 1),
        ("max", max, 1, None),
        ("min", min, 1, None),
        ("sqrt", math.sqrt, 1, 1),
        ("floor", math.floor, 1, 1),
        ("ceil", math.ceil, 1, 1),
        ("round", round, 1, 1),
        ("int", int, 1, 1),
        ("float", float, 1, 1),
    ]
    return {
        name: PrimitiveProc(name, fn, lo, hi)
        for name, fn, lo, hi in table
    }


global_env = _make_global_env()
