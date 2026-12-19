"""Expression tree, values and built-in functions for PyCombinator."""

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


class LambdaFunction(Value):
    """A user-defined function. Captures the environment where it was created."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda {', '.join(self.parameters)}>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function. arity None means variadic (at least one argument)."""

    def __init__(self, name, arity, func):
        self.name = name
        self.arity = arity
        self.func = func

    def apply(self, args):
        if self.arity is None:
            if len(args) < 1:
                raise TypeError(f"Invalid arguments: {self.name} expects at least 1 argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {len(args)}"
            )
        return self.func(args)

    def __str__(self):
        return f"<primitive {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r})"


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
    """A name reference. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression. Evaluates to None if the operator or an operand is undefined."""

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

        if isinstance(func, PrimitiveFunction):
            return func.apply(args)
        if isinstance(func, LambdaFunction):
            if len(args) != len(func.parameters):
                raise TypeError(
                    f"Invalid arguments: {func} expects {len(func.parameters)} "
                    f"argument(s), got {len(args)}"
                )
            # Dynamic scoping: the body sees the caller's bindings first.
            # Names unknown to the caller fall back to the captured closure environment.
            frame = dict(func.env)
            frame.update(env)
            frame.update(zip(func.parameters, args))
            return func.body.eval(frame)
        raise TypeError(f"Invalid arguments: {_type_name(func)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that evaluates to a LambdaFunction."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    return type(value).__name__


def _unwrap(args, name):
    numbers = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, got {_type_name(arg)}"
            )
        numbers.append(arg.value)
    return numbers


def _binary(name, op):
    def impl(args):
        a, b = _unwrap(args, name)
        return Number(op(a, b))
    return impl


def _unary(name, op):
    def impl(args):
        (a,) = _unwrap(args, name)
        return Number(op(a))
    return impl


def _variadic(name, op):
    def impl(args):
        return Number(op(_unwrap(args, name)))
    return impl


def _make_global_env():
    return {
        'add': PrimitiveFunction('add', 2, _binary('add', operator.add)),
        'sub': PrimitiveFunction('sub', 2, _binary('sub', operator.sub)),
        'mul': PrimitiveFunction('mul', 2, _binary('mul', operator.mul)),
        'truediv': PrimitiveFunction('truediv', 2, _binary('truediv', operator.truediv)),
        'floordiv': PrimitiveFunction('floordiv', 2, _binary('floordiv', operator.floordiv)),
        'mod': PrimitiveFunction('mod', 2, _binary('mod', operator.mod)),
        'pow': PrimitiveFunction('pow', 2, _binary('pow', operator.pow)),
        'abs': PrimitiveFunction('abs', 1, _unary('abs', abs)),
        'max': PrimitiveFunction('max', None, _variadic('max', max)),
        'min': PrimitiveFunction('min', None, _variadic('min', min)),
        'int': PrimitiveFunction('int', 1, _unary('int', int)),
        'float': PrimitiveFunction('float', 1, _unary('float', float)),
    }


global_env = _make_global_env()
