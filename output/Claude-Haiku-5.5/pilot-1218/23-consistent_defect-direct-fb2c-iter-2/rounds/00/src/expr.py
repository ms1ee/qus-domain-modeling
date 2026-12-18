"""Expression tree classes, value types and the evaluator for PyCombinator."""

import functools
import operator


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
        self.operands = list(operands)

    def eval(self, env):
        proc = self.operator.eval(env)
        if proc is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(proc, (PrimitiveProcedure, LambdaProcedure)):
            return proc.apply(args, env)
        raise TypeError(f"'{proc}' is not a function (type: {proc.type_name})")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class Number:
    """A numeric value."""

    type_name = 'number'

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        return isinstance(other, Number) and self.value == other.value

    def __hash__(self):
        return hash(self.value)


class LambdaProcedure:
    """A user-defined function value (closure)."""

    type_name = 'lambda'

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        # Dynamic scoping: the body sees the caller's environment; names not
        # bound by the caller fall back to the environment captured when the
        # lambda was created (closure). Parameters shadow everything.
        frame = dict(self.env)
        frame.update(caller_env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class PrimitiveProcedure:
    """A built-in function value."""

    type_name = 'built-in function'

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args, env=None):
        n = len(args)
        if n < self.min_args or (self.max_args is not None and n > self.max_args):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"exactly {self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {expected} argument(s), got {n}"
            )
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects number arguments, "
                    f"but got {arg.type_name}"
                )
        result = self.fn([arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


_BUILTINS = [
    ("add", lambda v: functools.reduce(operator.add, v), 2, None),
    ("sub", lambda v: operator.sub(v[0], v[1]), 2, 2),
    ("mul", lambda v: functools.reduce(operator.mul, v), 2, None),
    ("truediv", lambda v: operator.truediv(v[0], v[1]), 2, 2),
    ("floordiv", lambda v: operator.floordiv(v[0], v[1]), 2, 2),
    ("mod", lambda v: operator.mod(v[0], v[1]), 2, 2),
    ("pow", lambda v: operator.pow(v[0], v[1]), 2, 2),
    ("abs", lambda v: abs(v[0]), 1, 1),
    ("max", lambda v: max(v), 2, None),
    ("min", lambda v: min(v), 2, None),
    ("int", lambda v: int(v[0]), 1, 1),
    ("float", lambda v: float(v[0]), 1, 1),
]

global_env = {
    name: PrimitiveProcedure(name, fn, min_args, max_args)
    for name, fn, min_args, max_args in _BUILTINS
}
