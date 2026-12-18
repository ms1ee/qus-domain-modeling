"""Abstract syntax tree, values, evaluation, and built-in functions."""

import operator


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

class Value:
    """Base class of all runtime values."""

    def apply(self, args, env):
        raise TypeError(f"'{self}' is not a function")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


class LambdaFunction(Value):
    """A user-defined function with a captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s) "
                f"but got {len(args)}"
            )
        # Dynamic scoping: the body sees the caller's environment; the captured
        # environment provides closure variables; parameters are bound last.
        new_env = self.env.copy()
        new_env.update(env)
        new_env.update(zip(self.parameters, args))
        return evaluate(self.body, new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env):
        count = len(args)
        if self.max_args is None:
            expected = f"at least {self.min_args}"
        elif self.min_args == self.max_args:
            expected = f"{self.min_args}"
        else:
            expected = f"{self.min_args} to {self.max_args}"
        if count < self.min_args or (self.max_args is not None and count > self.max_args):
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s) "
                f"but got {count}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires numeric arguments "
                    f"but got {_type_name(arg)}"
                )
        result = self.fn(*[arg.value for arg in args])
        if isinstance(result, complex):
            raise ValueError(f"'{self.name}' produced a non-real result")
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------

def evaluate(expr, env):
    """Evaluate `expr` in `env`, raising NameError for undefined names."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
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
    """A variable or function name. Evaluates to None if not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call: operator(operands...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        func = evaluate(self.operator, env)
        args = [evaluate(operand, env) for operand in self.operands]
        return func.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function: lambda parameters: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


# ---------------------------------------------------------------------------
# Built-in environment
# ---------------------------------------------------------------------------

global_env = {
    'add': PrimitiveFunction('add', operator.add, 2, 2),
    'sub': PrimitiveFunction('sub', operator.sub, 2, 2),
    'mul': PrimitiveFunction('mul', operator.mul, 2, 2),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2, 2),
    'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2, 2),
    'mod': PrimitiveFunction('mod', operator.mod, 2, 2),
    'pow': PrimitiveFunction('pow', operator.pow, 2, 2),
    'abs': PrimitiveFunction('abs', abs, 1, 1),
    'max': PrimitiveFunction('max', lambda *xs: max(xs), 1, None),
    'min': PrimitiveFunction('min', lambda *xs: min(xs), 1, None),
    'int': PrimitiveFunction('int', int, 1, 1),
    'float': PrimitiveFunction('float', float, 1, 1),
}
