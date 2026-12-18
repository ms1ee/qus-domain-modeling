"""Expression AST nodes, runtime values, and built-in functions."""

import operator as _op


class Value:
    """Base class of all runtime values."""

    def __str__(self):
        return repr(self)


def _type_name(v) -> str:
    if isinstance(v, Number):
        return "number"
    if isinstance(v, LambdaFunction):
        return "lambda function"
    if isinstance(v, PrimitiveFunction):
        return "primitive function"
    return type(v).__name__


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

    arity is the required number of arguments, or None for variadic
    functions that accept one or more arguments.
    """

    def __init__(self, name, arity, func):
        self.name = name
        self.arity = arity
        self.func = func

    def apply(self, args):
        if self.arity is None:
            if not args:
                raise TypeError(
                    f"Invalid arguments: '{self.name}' requires at least one argument"
                )
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: '{self.name}' expects {self.arity} argument(s), got {len(args)}"
            )
        raw = []
        for a in args:
            if not isinstance(a, Number):
                raise TypeError(
                    f"Invalid arguments: '{self.name}' expects numeric arguments, got {_type_name(a)}"
                )
            raw.append(a.value)
        result = self.func(*raw)
        if isinstance(result, complex):
            raise ValueError(f"'{self.name}' produced a complex result")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function.

    Dynamic scoping: the body is evaluated in the caller's environment.
    The defining environment is kept as a closure fallback for names that the
    caller does not provide.
    """

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), got {len(args)}"
            )
        frame = dict(self.env)
        frame.update(caller_env)
        frame.update(zip(self.parameters, args))
        return self.body.eval(frame)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r})"


def _max(*xs):
    return max(xs)


def _min(*xs):
    return min(xs)


global_env = {
    "add": PrimitiveFunction("add", 2, _op.add),
    "sub": PrimitiveFunction("sub", 2, _op.sub),
    "mul": PrimitiveFunction("mul", 2, _op.mul),
    "truediv": PrimitiveFunction("truediv", 2, _op.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, _op.floordiv),
    "mod": PrimitiveFunction("mod", 2, _op.mod),
    "pow": PrimitiveFunction("pow", 2, _op.pow),
    "abs": PrimitiveFunction("abs", 1, abs),
    "max": PrimitiveFunction("max", None, _max),
    "min": PrimitiveFunction("min", None, _min),
    "int": PrimitiveFunction("int", 1, int),
    "float": PrimitiveFunction("float", 1, float),
}


class Expr:
    """Base class of all expression AST nodes."""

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
    """A reference to a name. Evaluates to None if the name is not bound."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A call expression: operator(operands...)."""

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
        raise TypeError(f"Invalid arguments: {_type_name(fn)} is not callable")

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


class Number_Expr_Placeholder:
    """Not used; kept out of the public interface."""


# Public numeric Value re-exported under the interface name Number (defined above).
