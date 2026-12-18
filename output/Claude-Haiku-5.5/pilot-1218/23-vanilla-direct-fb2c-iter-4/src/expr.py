"""Abstract syntax tree nodes, runtime values and built-in environment."""

import operator


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, Procedure):
        return "function"
    return type(value).__name__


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


class LambdaProcedure(Procedure):
    """A user-defined lambda closure."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaProcedure({self.parameters!r}, {self.body!r})"


class PrimitiveProcedure(Procedure):
    """A built-in function operating on numeric values."""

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
                f"Invalid arguments: {self.name} expects {expected} argument(s), got {n}"
            )
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} requires numeric arguments, "
                    f"got {_type_name(a)}"
                )
        result = self.fn(*[a.value for a in args])
        if isinstance(result, complex):
            raise ValueError(f"{self.name}: math domain error")
        return Number(result)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveProcedure({self.name!r})"


class Expr:
    """Base class for all expression nodes."""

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
    """A function call expression. Evaluates to None if any part is undefined."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        op = self.operator.eval(env)
        if op is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if not isinstance(op, Procedure):
            raise TypeError(f"Invalid arguments: {_type_name(op)} is not callable")
        return op.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaProcedure(self.parameters, self.body, env.copy())

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _int_convert(x):
    return int(x)


def _float_convert(x):
    return float(x)


global_env = {
    "add": PrimitiveProcedure("add", operator.add, 2, 2),
    "sub": PrimitiveProcedure("sub", operator.sub, 2, 2),
    "mul": PrimitiveProcedure("mul", operator.mul, 2, 2),
    "truediv": PrimitiveProcedure("truediv", operator.truediv, 2, 2),
    "floordiv": PrimitiveProcedure("floordiv", operator.floordiv, 2, 2),
    "mod": PrimitiveProcedure("mod", operator.mod, 2, 2),
    "pow": PrimitiveProcedure("pow", operator.pow, 2, 2),
    "abs": PrimitiveProcedure("abs", abs, 1, 1),
    "max": PrimitiveProcedure("max", max, 2, None),
    "min": PrimitiveProcedure("min", min, 2, None),
    "int": PrimitiveProcedure("int", _int_convert, 1, 1),
    "float": PrimitiveProcedure("float", _float_convert, 1, 1),
}
