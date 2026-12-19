"""Expression tree (AST) nodes, runtime values, and built-in functions."""

import operator


class Value:
    """Base class for runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"

    def __eq__(self, other):
        if not isinstance(other, Number):
            return NotImplemented
        return self.value == other.value


def _type_name(v):
    if isinstance(v, Number):
        return "number"
    if isinstance(v, LambdaFunction):
        return "lambda function"
    if isinstance(v, PrimitiveFunction):
        return "primitive function"
    return type(v).__name__


class LambdaFunction(Value):
    """A user-defined function with its captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    @property
    def parameter_count(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        local = self.env.copy()
        local.update(zip(self.parameters, args))
        result = self.body.eval(local)
        if result is None:
            name = self.body.string if isinstance(self.body, Name) else "?"
            raise NameError(f"Undefined name: '{name}'")
        return result

    def __str__(self):
        return f"<lambda ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, function_name, arity, fn):
        self.function_name = function_name
        self.arity = arity  # None means variadic (at least one argument)
        self.fn = fn

    def apply(self, args):
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.function_name} expects numeric "
                    f"arguments, got {_type_name(arg)}")
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: {self.function_name} expects at least "
                    f"1 argument, got 0")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.function_name} expects {self.arity} "
                f"argument(s), got {len(args)}")
        values = [a.value for a in args]
        return Number(self.fn(*values))

    def __str__(self):
        return f"<primitive {self.function_name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.function_name!r}, {self.arity!r})"


class Expr:
    """Base class for expression tree nodes."""

    def eval(self, env):
        raise NotImplementedError


def _checked_eval(expr, env):
    value = expr.eval(env)
    if value is None:
        name = expr.string if isinstance(expr, Name) else "?"
        raise NameError(f"Undefined name: '{name}'")
    return value


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __eq__(self, other):
        if not isinstance(other, Literal):
            return NotImplemented
        return self.value == other.value

    def __repr__(self):
        return f"Literal({self.value!r})"


class Name(Expr):
    """A name reference. eval returns None if the name is not bound in env."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __eq__(self, other):
        if not isinstance(other, Name):
            return NotImplemented
        return self.string == other.string

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        fn = _checked_eval(self.operator, env)
        args = [_checked_eval(op, env) for op in self.operands]
        if isinstance(fn, (LambdaFunction, PrimitiveFunction)):
            return fn.apply(args)
        raise TypeError(f"Invalid arguments: {_type_name(fn)} value is not callable")

    def __eq__(self, other):
        if not isinstance(other, CallExpr):
            return NotImplemented
        return self.operator == other.operator and self.operands == other.operands

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a LambdaFunction closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __eq__(self, other):
        if not isinstance(other, LambdaExpr):
            return NotImplemented
        return self.parameters == other.parameters and self.body == other.body

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _max(*values):
    return max(values)


def _min(*values):
    return min(values)


global_env = {
    'add': PrimitiveFunction('add', 2, operator.add),
    'sub': PrimitiveFunction('sub', 2, operator.sub),
    'mul': PrimitiveFunction('mul', 2, operator.mul),
    'truediv': PrimitiveFunction('truediv', 2, operator.truediv),
    'floordiv': PrimitiveFunction('floordiv', 2, operator.floordiv),
    'mod': PrimitiveFunction('mod', 2, operator.mod),
    'pow': PrimitiveFunction('pow', 2, operator.pow),
    'abs': PrimitiveFunction('abs', 1, abs),
    'max': PrimitiveFunction('max', None, _max),
    'min': PrimitiveFunction('min', None, _min),
    'int': PrimitiveFunction('int', 1, int),
    'float': PrimitiveFunction('float', 1, float),
}
