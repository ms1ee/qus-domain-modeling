"""Expressions, values, built-in functions and the evaluator for PyCombinator."""

import operator


def type_name(value):
    """Return a human-readable type name for error messages."""
    if isinstance(value, Number):
        return 'number'
    if isinstance(value, Procedure):
        return 'function'
    return type(value).__name__


def _check_value(value, expr):
    """Raise NameError if an expression evaluated to None (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("name is not defined")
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
        op = _check_value(self.operator.eval(env), self.operator)
        args = [_check_value(e.eval(env), e) for e in self.operands]
        if not isinstance(op, Procedure):
            raise TypeError(f"Invalid arguments: {type_name(op)} is not callable")
        return op.apply(args, env)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(list(self.parameters), self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class Value:
    """Base class of all runtime values."""
    pass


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

    def apply(self, args, env):
        raise NotImplementedError


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}")
        values = []
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type_name(a)}")
            values.append(a.value)
        return Number(self.fn(*values))

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Procedure):
    """A user-defined function.

    Evaluation uses dynamic scoping: the body runs in a copy of the caller's
    environment. The environment captured at creation time is layered on top
    so that closures still see the variables they captured.
    """

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args, env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        new_env = dict(env)
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        result = self.body.eval(new_env)
        return _check_value(result, self.body)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    'add': PrimitiveProcedure('add', operator.add, 2, 2),
    'sub': PrimitiveProcedure('sub', operator.sub, 2, 2),
    'mul': PrimitiveProcedure('mul', operator.mul, 2, 2),
    'truediv': PrimitiveProcedure('truediv', operator.truediv, 2, 2),
    'floordiv': PrimitiveProcedure('floordiv', operator.floordiv, 2, 2),
    'mod': PrimitiveProcedure('mod', operator.mod, 2, 2),
    'pow': PrimitiveProcedure('pow', operator.pow, 2, 2),
    'abs': PrimitiveProcedure('abs', abs, 1, 1),
    'max': PrimitiveProcedure('max', _max, 1, None),
    'min': PrimitiveProcedure('min', _min, 1, None),
    'int': PrimitiveProcedure('int', int, 1, 1),
    'float': PrimitiveProcedure('float', float, 1, 1),
}
