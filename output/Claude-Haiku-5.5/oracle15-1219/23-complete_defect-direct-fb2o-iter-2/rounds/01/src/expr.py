"""Abstract syntax tree nodes, runtime values and the evaluator."""
import functools
import operator


def _checked(expr, value):
    """Raise NameError if an evaluated value is None (undefined name)."""
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"Undefined name: {expr.string}")
        raise NameError("Undefined name")
    return value


class Value:
    """Base class of all runtime values."""

    def type_name(self):
        return type(self).__name__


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


class PrimitiveProcedure(Procedure):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def _check_arity(self, count):
        if count < self.min_args or (
            self.max_args is not None and count > self.max_args
        ):
            if self.max_args is None:
                expected = f"at least {self.min_args}"
            elif self.min_args == self.max_args:
                expected = f"{self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} "
                f"argument(s) but got {count}"
            )

    def apply(self, args):
        self._check_arity(len(args))
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers "
                    f"but got {arg.type_name()}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"


class LambdaProcedure(Procedure):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s) but got {len(args)}"
            )
        frame = self.env.copy()
        frame.update(zip(self.parameters, args))
        result = self.body.eval(frame)
        return _checked(self.body, result)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"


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
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        op = _checked(self.operator, self.operator.eval(env))
        args = []
        for operand in self.operands:
            args.append(_checked(operand, operand.eval(env)))
        if not isinstance(op, Procedure):
            raise TypeError(f"'{op}' is not callable")
        return op.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _build_primitives():
    return [
        PrimitiveProcedure("add", lambda *xs: sum(xs), 1, None),
        PrimitiveProcedure("sub", lambda a, b: a - b, 2, 2),
        PrimitiveProcedure(
            "mul", lambda *xs: functools.reduce(operator.mul, xs, 1), 1, None
        ),
        PrimitiveProcedure("truediv", lambda a, b: a / b, 2, 2),
        PrimitiveProcedure("floordiv", lambda a, b: a // b, 2, 2),
        PrimitiveProcedure("mod", lambda a, b: a % b, 2, 2),
        PrimitiveProcedure("pow", lambda a, b: a ** b, 2, 2),
        PrimitiveProcedure("abs", lambda x: abs(x), 1, 1),
        PrimitiveProcedure("max", lambda *xs: max(xs), 1, None),
        PrimitiveProcedure("min", lambda *xs: min(xs), 1, None),
        PrimitiveProcedure("int", lambda x: int(x), 1, 1),
        PrimitiveProcedure("float", lambda x: float(x), 1, 1),
    ]


global_env = {proc.name: proc for proc in _build_primitives()}
