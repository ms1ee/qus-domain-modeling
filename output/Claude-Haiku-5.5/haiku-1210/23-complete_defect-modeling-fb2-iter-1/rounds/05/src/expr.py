"""Expression tree, runtime values, and the evaluator for PyCombinator."""

import operator


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric runtime value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        v = self.value
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    `fn` receives plain Python numbers and returns a plain Python number.
    An arity of -1 means the function accepts one or more arguments.
    """

    def __init__(self, name, arity, fn):
        self.name = name
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0 and len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}"
            )
        if self.arity < 0 and len(args) == 0:
            raise TypeError(f"Invalid arguments: {self.name} expects at least one argument")
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {type(arg).__name__}"
                )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


class LambdaFunction(Value):
    """A user-defined function together with the environment it captured."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: function expects {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _apply(procedure, args):
    """Apply a runtime function value to a list of argument values."""
    if isinstance(procedure, (PrimitiveFunction, LambdaFunction)):
        return procedure.apply(args)
    raise TypeError(f"Invalid arguments: {procedure} is not a function")


class Expr:
    """Base class of all expression tree nodes."""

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
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        procedure = self.operator.eval(env)
        if procedure is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return _apply(procedure, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _make_primitive(name, arity, fn):
    return PrimitiveFunction(name, arity, fn)


def _to_int(x):
    return int(x)


def _to_float(x):
    return float(x)


global_env = {
    "add": _make_primitive("add", 2, operator.add),
    "sub": _make_primitive("sub", 2, operator.sub),
    "mul": _make_primitive("mul", 2, operator.mul),
    "truediv": _make_primitive("truediv", 2, operator.truediv),
    "floordiv": _make_primitive("floordiv", 2, operator.floordiv),
    "mod": _make_primitive("mod", 2, operator.mod),
    "pow": _make_primitive("pow", 2, operator.pow),
    "abs": _make_primitive("abs", 1, abs),
    "max": _make_primitive("max", -1, max),
    "min": _make_primitive("min", -1, min),
    "int": _make_primitive("int", 1, _to_int),
    "float": _make_primitive("float", 1, _to_float),
}
