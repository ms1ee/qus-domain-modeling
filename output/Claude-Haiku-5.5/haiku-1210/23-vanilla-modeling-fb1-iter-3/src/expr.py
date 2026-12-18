"""Expression AST nodes, runtime values, and the built-in environment."""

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


class Closure(Value):
    """A lambda function value that captures its defining environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    @property
    def arity(self):
        return len(self.parameters)

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = dict(self.env)
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __repr__(self):
        return f"Closure({self.parameters!r}, {self.body!r})"


class Primitive(Value):
    """A built-in function operating on numeric values."""

    def __init__(self, name, fn, arity=None, min_args=0):
        self.name = name
        self.fn = fn
        self.arity = arity
        self.min_args = min_args

    def apply(self, args):
        n = len(args)
        if self.arity is not None and n != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), got {n}"
            )
        if n < self.min_args:
            raise TypeError(
                f"Invalid arguments: {self.name} expects at least "
                f"{self.min_args} argument(s), got {n}"
            )
        if not all(isinstance(a, Number) for a in args):
            raise TypeError(f"Invalid arguments: {self.name} expects numeric arguments")
        raw = [a.value for a in args]
        try:
            result = self.fn(*raw)
        except ValueError as e:
            raise TypeError(f"Invalid arguments: {self.name}: {e}") from e
        if isinstance(result, complex):
            raise TypeError(f"Invalid arguments: {self.name} produced a non-real result")
        return Number(result)

    def __repr__(self):
        return f"Primitive({self.name!r})"


class Expr:
    """Base class for expression AST nodes."""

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
    """A variable or built-in function reference."""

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
        if not isinstance(fn, (Closure, Primitive)):
            raise TypeError(f"Invalid arguments: {fn} is not a function")
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression that creates a closure."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return Closure(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _safe_int(x):
    return int(x)


def _safe_float(x):
    return float(x)


global_env = {
    "add": Primitive("add", operator.add, arity=2),
    "sub": Primitive("sub", operator.sub, arity=2),
    "mul": Primitive("mul", operator.mul, arity=2),
    "truediv": Primitive("truediv", operator.truediv, arity=2),
    "floordiv": Primitive("floordiv", operator.floordiv, arity=2),
    "mod": Primitive("mod", operator.mod, arity=2),
    "pow": Primitive("pow", pow, arity=2),
    "abs": Primitive("abs", abs, arity=1),
    "max": Primitive("max", max, min_args=1),
    "min": Primitive("min", min, min_args=1),
    "int": Primitive("int", _safe_int, arity=1),
    "float": Primitive("float", _safe_float, arity=1),
}
