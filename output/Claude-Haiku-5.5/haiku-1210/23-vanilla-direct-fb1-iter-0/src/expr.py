"""Expression trees, runtime values and the evaluator for PyCombinator."""
import operator as _op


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


def _type_name(v):
    if isinstance(v, Number):
        return "number"
    if isinstance(v, (PrimitiveProcedure, LambdaProcedure)):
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
                expected = f"exactly {self.min_args}"
            else:
                expected = f"{self.min_args} to {self.max_args}"
            raise TypeError(
                f"Invalid arguments: {self.name} expects {expected} arguments, got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numbers, got {_type_name(a)}"
                )
        result = self.fn(*[a.value for a in args])
        if isinstance(result, complex):
            raise ValueError(f"{self.name} produced a non-real result")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class LambdaProcedure(Value):
    """A user-defined function closing over the environment it was created in."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} arguments, got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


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
    """A variable reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression. Evaluates to None if any part fails to evaluate."""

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
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    "add": PrimitiveProcedure("add", _op.add, 2, 2),
    "sub": PrimitiveProcedure("sub", _op.sub, 2, 2),
    "mul": PrimitiveProcedure("mul", _op.mul, 2, 2),
    "truediv": PrimitiveProcedure("truediv", _op.truediv, 2, 2),
    "floordiv": PrimitiveProcedure("floordiv", _op.floordiv, 2, 2),
    "mod": PrimitiveProcedure("mod", _op.mod, 2, 2),
    "pow": PrimitiveProcedure("pow", pow, 2, 2),
    "abs": PrimitiveProcedure("abs", abs, 1, 1),
    "max": PrimitiveProcedure("max", max, 1, None),
    "min": PrimitiveProcedure("min", min, 1, None),
    "int": PrimitiveProcedure("int", int, 1, 1),
    "float": PrimitiveProcedure("float", float, 1, 1),
}
