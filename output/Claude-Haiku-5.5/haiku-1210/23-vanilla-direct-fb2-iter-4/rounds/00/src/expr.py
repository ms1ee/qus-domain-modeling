"""Expression tree, values, built-in functions and evaluation."""

import functools
import operator


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


class Value:
    """Base class for all runtime values."""

    def apply(self, args):
        raise TypeError(
            "Invalid arguments: %s is not a function" % _type_name(self)
        )


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return "Number(%r)" % (self.value,)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, fn, min_args, max_args=None):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args

    def apply(self, args):
        count = len(args)
        if count < self.min_args or (
            self.max_args is not None and count > self.max_args
        ):
            if self.max_args is None:
                expected = "at least %d" % self.min_args
            elif self.min_args == self.max_args:
                expected = "exactly %d" % self.min_args
            else:
                expected = "%d to %d" % (self.min_args, self.max_args)
            raise TypeError(
                "Invalid arguments: %s expects %s argument(s), got %d"
                % (self.name, expected, count)
            )
        values = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    "Invalid arguments: %s requires numeric arguments, got %s"
                    % (self.name, _type_name(arg))
                )
            values.append(arg.value)
        return Number(self.fn(*values))

    def __str__(self):
        return "<primitive %s>" % self.name

    def __repr__(self):
        return "PrimitiveFunction(%r)" % (self.name,)


class LambdaFunction(Value):
    """A user-defined function closing over its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                "Invalid arguments: expected %d argument(s), got %d"
                % (len(self.parameters), len(args))
            )
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return "<lambda(%s)>" % ", ".join(self.parameters)

    def __repr__(self):
        return "LambdaFunction(%r, %r)" % (self.parameters, self.body)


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
        return "Literal(%r)" % (self.value,)


class Name(Expr):
    """A variable or function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return "Name(%r)" % (self.string,)


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = self.operator.eval(env)
        if func is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        return func.apply(args)

    def __repr__(self):
        return "CallExpr(%r, %r)" % (self.operator, self.operands)


class LambdaExpr(Expr):
    """A lambda expression creating a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return "LambdaExpr(%r, %r)" % (self.parameters, self.body)


def _reduce_op(op):
    return lambda *values: functools.reduce(op, values)


def _sub(*values):
    if len(values) == 1:
        return -values[0]
    return functools.reduce(operator.sub, values)


def _make_primitive(name, fn, min_args, max_args=None):
    return PrimitiveFunction(name, fn, min_args, max_args)


global_env = {
    "add": _make_primitive("add", _reduce_op(operator.add), 1),
    "sub": _make_primitive("sub", _sub, 1),
    "mul": _make_primitive("mul", _reduce_op(operator.mul), 1),
    "truediv": _make_primitive("truediv", operator.truediv, 2, 2),
    "floordiv": _make_primitive("floordiv", operator.floordiv, 2, 2),
    "mod": _make_primitive("mod", operator.mod, 2, 2),
    "pow": _make_primitive("pow", operator.pow, 2, 2),
    "abs": _make_primitive("abs", abs, 1, 1),
    "max": _make_primitive("max", lambda *values: max(values), 1),
    "min": _make_primitive("min", lambda *values: min(values), 1),
    "int": _make_primitive("int", int, 1, 1),
    "float": _make_primitive("float", float, 1, 1),
}
