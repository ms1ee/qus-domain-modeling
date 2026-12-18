"""Expression classes, value types, and built-in functions."""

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


def _type_name(v) -> str:
    if isinstance(v, Number):
        return "number"
    if isinstance(v, Value):
        return "function"
    return type(v).__name__


class PrimitiveProcedure(Value):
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
                f"Invalid arguments: '{self.name}' expects {expected} arguments, got {n}"
            )
        values = []
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numbers, "
                    f"got {_type_name(a)}"
                )
            values.append(a.value)
        try:
            result = self.fn(*values)
        except (TypeError, ValueError) as e:
            raise TypeError(f"Invalid arguments: {e}") from e
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return self.__str__()


class LambdaProcedure(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} arguments, "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return self.__str__()


class Expr:
    """Base class for abstract syntax tree nodes."""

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
    """A variable reference. Evaluates to None if the name is undefined."""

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            v = operand.eval(env)
            if v is None:
                return None
            args.append(v)
        if not isinstance(fn, (PrimitiveProcedure, LambdaProcedure)):
            raise TypeError(f"'{fn}' is not callable")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


_PRIMITIVE_SPECS = [
    ("add", operator.add, 2, 2),
    ("sub", operator.sub, 2, 2),
    ("mul", operator.mul, 2, 2),
    ("truediv", operator.truediv, 2, 2),
    ("floordiv", operator.floordiv, 2, 2),
    ("mod", operator.mod, 2, 2),
    ("pow", operator.pow, 2, 2),
    ("abs", abs, 1, 1),
    ("max", max, 2, None),
    ("min", min, 2, None),
    ("int", int, 1, 1),
    ("float", float, 1, 1),
]

global_env = {
    name: PrimitiveProcedure(name, fn, lo, hi)
    for name, fn, lo, hi in _PRIMITIVE_SPECS
}
