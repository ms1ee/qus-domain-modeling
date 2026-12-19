"""Expression trees, runtime values, and the global environment."""

import operator


class Value:
    """Base class of all runtime values."""

    def apply(self, args):
        raise TypeError("Invalid arguments: value is not callable")


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python.

    fn receives the list of argument Values and returns a Value.
    """

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        env = self.env.copy()
        env.update(zip(self.parameters, args))
        return self.body.eval(env)

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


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
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression with zero or more operands."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        fn = self.operator.eval(env)
        args = [operand.eval(env) for operand in self.operands]
        if fn is None or any(arg is None for arg in args):
            # An undefined name was involved; propagate "no value".
            return None
        if not isinstance(fn, Value):
            raise TypeError("Invalid arguments: operator is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current env."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _check_numbers(name, args, min_count, max_count=None):
    if len(args) < min_count or (max_count is not None and len(args) > max_count):
        if max_count is None:
            expected = f"at least {min_count}"
        elif min_count == max_count:
            expected = f"{min_count}"
        else:
            expected = f"{min_count} to {max_count}"
        raise TypeError(
            f"Invalid arguments for {name}: expected {expected} argument(s), "
            f"got {len(args)}")
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments for {name}: expected numbers, "
                f"got {type(arg).__name__}")
        values.append(arg.value)
    return values


def _binary(name, op):
    def fn(args):
        x, y = _check_numbers(name, args, 2, 2)
        return Number(op(x, y))
    return PrimitiveFunction(name, fn)


def _unary(name, op):
    def fn(args):
        (x,) = _check_numbers(name, args, 1, 1)
        return Number(op(x))
    return PrimitiveFunction(name, fn)


def _variadic(name, op):
    def fn(args):
        values = _check_numbers(name, args, 1)
        return Number(op(values))
    return PrimitiveFunction(name, fn)


global_env = {
    "add": _binary("add", operator.add),
    "sub": _binary("sub", operator.sub),
    "mul": _binary("mul", operator.mul),
    "truediv": _binary("truediv", operator.truediv),
    "floordiv": _binary("floordiv", operator.floordiv),
    "mod": _binary("mod", operator.mod),
    "pow": _binary("pow", operator.pow),
    "abs": _unary("abs", abs),
    "int": _unary("int", int),
    "float": _unary("float", float),
    "max": _variadic("max", max),
    "min": _variadic("min", min),
}
