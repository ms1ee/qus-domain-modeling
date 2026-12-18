"""Expression tree, runtime values and built-in environment for PyCombinator."""

import operator


class Value:
    """Base class for runtime values."""

    type_name = "value"

    def apply(self, args):
        raise TypeError("Invalid arguments: value is not callable")


class Number(Value):
    """A numeric value."""

    type_name = "number"

    def __init__(self, value):
        self.value = value

    def apply(self, args):
        raise TypeError("Invalid arguments: a number is not callable")

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return f"Number({self.value!r})"


class PrimitiveFunction(Value):
    """A built-in function operating on numeric values.

    arity is None for variadic functions (at least one argument required).
    """

    type_name = "builtin function"

    def __init__(self, name, fn, arity=None):
        self.name = name
        self.fn = fn
        self.arity = arity

    def apply(self, args):
        if self.arity is None:
            if len(args) == 0:
                raise TypeError(f"Invalid arguments: {self.name} requires at least 1 argument")
        elif len(args) != self.arity:
            raise TypeError(
                f"Invalid arguments: {self.name} expects {self.arity} argument(s), "
                f"got {len(args)}")
        raw = []
        for arg in args:
            if not isinstance(arg, Number):
                raise TypeError(
                    f"Invalid arguments: {self.name} expects numeric arguments, "
                    f"got {arg.type_name}")
            raw.append(arg.value)
        result = self.fn(*raw)
        if isinstance(result, complex):
            raise ValueError("math domain error")
        return Number(result)

    def __str__(self):
        return f"<built-in function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r})"


class LambdaFunction(Value):
    """A user-defined function with a closure environment."""

    type_name = "function"

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args):
        if len(args) != len(self.parameters):
            raise TypeError(
                f"Invalid arguments: expected {len(self.parameters)} argument(s), "
                f"got {len(args)}")
        new_env = self.env.copy()
        new_env.update(zip(self.parameters, args))
        return self.body.eval(new_env)

    def __str__(self):
        return f"<lambda({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


class Expr:
    """Base class for expression nodes."""

    def eval(self, env):
        """Evaluate in env (dict[str, Value]).

        Returns a Value, or None when an undefined name is encountered.
        """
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
    """A variable or function name reference."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


class CallExpr(Expr):
    """A function call such as f(a, b)."""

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
        return fn.apply(args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression: lambda p1, p2: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


global_env = {
    'add': PrimitiveFunction('add', operator.add, 2),
    'sub': PrimitiveFunction('sub', operator.sub, 2),
    'mul': PrimitiveFunction('mul', operator.mul, 2),
    'truediv': PrimitiveFunction('truediv', operator.truediv, 2),
    'floordiv': PrimitiveFunction('floordiv', operator.floordiv, 2),
    'mod': PrimitiveFunction('mod', operator.mod, 2),
    'pow': PrimitiveFunction('pow', operator.pow, 2),
    'abs': PrimitiveFunction('abs', abs, 1),
    'max': PrimitiveFunction('max', max, None),
    'min': PrimitiveFunction('min', min, None),
    'int': PrimitiveFunction('int', int, 1),
    'float': PrimitiveFunction('float', float, 1),
}
