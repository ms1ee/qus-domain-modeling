"""Expression trees, runtime values and built-in functions."""

import operator


class Value:
    """Base class for all runtime values."""

    kind = "value"


class Number(Value):
    """A numeric runtime value."""

    kind = "number"

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return "Number(%r)" % (self.value,)


def _type_name(value):
    if isinstance(value, Value):
        return value.kind
    return type(value).__name__


def _check_numbers(name, args):
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                "Invalid arguments: %s expects numeric arguments, got %s"
                % (name, _type_name(arg))
            )


class PrimitiveFunction(Value):
    """A function implemented in Python that operates on numbers."""

    kind = "primitive"

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity  # None means variadic (at least one argument)

    def apply(self, args):
        _check_numbers(self.name, args)
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(
                    "Invalid arguments: %s requires at least one argument" % self.name
                )
        elif len(args) != self.arity:
            raise TypeError(
                "Invalid arguments: %s expects %d argument(s) but got %d"
                % (self.name, self.arity, len(args))
            )
        result = self.fn(*[arg.value for arg in args])
        return Number(result)

    def __str__(self):
        return "<primitive %s>" % self.name

    def __repr__(self):
        return "PrimitiveFunction(%r)" % (self.name,)


class LambdaFunction(Value):
    """A user-defined function with a closure over its defining environment."""

    kind = "lambda"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                "Invalid arguments: lambda expects %d argument(s) but got %d"
                % (len(self.parameters), len(args))
            )
        local_env = dict(self.env)
        local_env.update(zip(self.parameters, args))
        return self.body.eval(local_env)

    def __str__(self):
        return "<lambda(%s)>" % ", ".join(self.parameters)

    def __repr__(self):
        return "LambdaFunction(%r)" % (self.parameters,)


def _apply_value(func, args):
    if isinstance(func, (LambdaFunction, PrimitiveFunction)):
        return func.apply(args)
    raise TypeError("Invalid arguments: '%s' is not callable" % _type_name(func))


class Expr:
    """Base class for expression tree nodes."""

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
    """A variable or built-in function reference."""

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
        return _apply_value(func, args)

    def __repr__(self):
        return "CallExpr(%r, %r)" % (self.operator, self.operands)


class LambdaExpr(Expr):
    """A lambda expression that produces a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return "LambdaExpr(%r, %r)" % (self.parameters, self.body)


def _variadic_max(*values):
    return max(values)


def _variadic_min(*values):
    return min(values)


global_env = {
    "add": PrimitiveFunction("add", operator.add, 2),
    "sub": PrimitiveFunction("sub", operator.sub, 2),
    "mul": PrimitiveFunction("mul", operator.mul, 2),
    "truediv": PrimitiveFunction("truediv", operator.truediv, 2),
    "floordiv": PrimitiveFunction("floordiv", operator.floordiv, 2),
    "mod": PrimitiveFunction("mod", operator.mod, 2),
    "pow": PrimitiveFunction("pow", operator.pow, 2),
    "abs": PrimitiveFunction("abs", abs, 1),
    "max": PrimitiveFunction("max", _variadic_max, None),
    "min": PrimitiveFunction("min", _variadic_min, None),
    "int": PrimitiveFunction("int", int, 1),
    "float": PrimitiveFunction("float", float, 1),
}
