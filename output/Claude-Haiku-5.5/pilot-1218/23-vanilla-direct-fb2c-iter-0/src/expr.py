"""Expression tree classes, value types, and the evaluator."""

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


class Procedure(Value):
    """Base class for callable values."""

    def apply(self, args):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} arguments, got {count}")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {arg}")
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} arguments, "
                f"got {len(args)}")
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        return evaluate(self.body, frame)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def evaluate(expr, env):
    """Evaluate `expr` in `env`, raising NameError if the result is undefined."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("undefined expression")
    return value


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
        self.operands = operands

    def eval(self, env):
        func = evaluate(self.operator, env)
        if not isinstance(func, Procedure):
            raise TypeError(f"{func} is not a function")
        args = [evaluate(operand, env) for operand in self.operands]
        return func.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression producing a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_primitives():
    specs = [
        ("add", operator.add, 2, 2),
        ("sub", operator.sub, 2, 2),
        ("mul", operator.mul, 2, 2),
        ("truediv", operator.truediv, 2, 2),
        ("floordiv", operator.floordiv, 2, 2),
        ("mod", operator.mod, 2, 2),
        ("pow", operator.pow, 2, 2),
        ("abs", abs, 1, 1),
        ("max", lambda *xs: max(xs), 2, None),
        ("min", lambda *xs: min(xs), 2, None),
        ("int", int, 1, 1),
        ("float", float, 1, 1),
    ]
    return {name: PrimitiveProcedure(name, fn, lo, hi) for name, fn, lo, hi in specs}


global_env = _make_primitives()
