"""Expression tree, runtime values, evaluation and built-in functions."""

import operator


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


class PrimitiveFunction(Value):
    """A function implemented in Python."""

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def apply(self, args):
        return self.fn(*args)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined anonymous function together with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        """Evaluate the body in the caller's environment, overlaid with the
        captured (closure) environment and the bound parameters."""
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} "
                f"argument(s), got {len(args)}")
        new_env = caller_env.copy()
        new_env.update(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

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
        fn = self.operator.eval(env)
        if fn is None:
            return None
        args = []
        for operand in self.operands:
            value = operand.eval(env)
            if value is None:
                return None
            args.append(value)
        if isinstance(fn, PrimitiveFunction):
            return fn.apply(args)
        if isinstance(fn, LambdaFunction):
            return fn.apply(args, env)
        raise TypeError(f"Invalid arguments: {fn} is not a function")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """An anonymous function definition."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _describe(value):
    if isinstance(value, Number):
        return f"number {value}"
    if isinstance(value, Value):
        return "function"
    return repr(value)


def _check_args(name, args, arity):
    """Validate arity and types; return the raw Python numbers."""
    if arity is None:
        if not args:
            raise TypeError(f"Invalid arguments: {name} requires at least one argument")
    elif len(args) != arity:
        raise TypeError(
            f"Invalid arguments: {name} expects {arity} argument(s), got {len(args)}")
    numbers = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects number arguments, got {_describe(arg)}")
        numbers.append(arg.value)
    return numbers


def _binary(name, op):
    def fn(*args):
        a, b = _check_args(name, args, 2)
        return Number(op(a, b))
    return PrimitiveFunction(name, fn)


def _unary(name, op):
    def fn(*args):
        (a,) = _check_args(name, args, 1)
        return Number(op(a))
    return PrimitiveFunction(name, fn)


def _variadic(name, op):
    def fn(*args):
        nums = _check_args(name, args, None)
        return Number(op(nums))
    return PrimitiveFunction(name, fn)


global_env = {
    'add': _binary('add', operator.add),
    'sub': _binary('sub', operator.sub),
    'mul': _binary('mul', operator.mul),
    'truediv': _binary('truediv', operator.truediv),
    'floordiv': _binary('floordiv', operator.floordiv),
    'mod': _binary('mod', operator.mod),
    'pow': _binary('pow', operator.pow),
    'abs': _unary('abs', abs),
    'max': _variadic('max', max),
    'min': _variadic('min', min),
    'int': _unary('int', int),
    'float': _unary('float', float),
}
