"""Expression tree, runtime values, and evaluation for PyCombinator."""


class Value:
    """Base class for all runtime values."""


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

    arity is the required number of arguments (exact count, or the minimum
    when variadic is True).
    """

    def __init__(self, name, arity, func, variadic=False):
        self.name = name
        self.arity = arity
        self.func = func
        self.variadic = variadic

    def __str__(self):
        return f"<primitive function {self.name}>"

    def __repr__(self):
        return f"PrimitiveFunction({self.name!r}, {self.arity!r}, variadic={self.variadic!r})"


class LambdaFunction(Value):
    """A user-defined function (closure) created by a lambda expression."""

    def __init__(self, parameters, body, env):
        self.parameters = parameters
        self.body = body
        self.env = env

    def __str__(self):
        return f"<lambda function ({', '.join(self.parameters)})>"

    def __repr__(self):
        return f"LambdaFunction({self.parameters!r}, {self.body!r})"


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, PrimitiveFunction):
        return "primitive function"
    if isinstance(value, LambdaFunction):
        return "lambda function"
    return type(value).__name__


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
        return f"Literal({self.value!r})"


class Name(Expr):
    """A variable or built-in function name."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return f"Name({self.string!r})"


def _eval_operand(expr, env):
    """Evaluate an expression that must produce a value."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError(f"name '{expr.string}' is not defined")
        raise NameError("expression has no value")
    return value


def apply_procedure(fn, args):
    """Apply a function value to a list of argument values."""
    if isinstance(fn, PrimitiveFunction):
        count = len(args)
        if fn.variadic:
            ok = count >= fn.arity
            expected = f"at least {fn.arity}"
        else:
            ok = count == fn.arity
            expected = f"{fn.arity}"
        if not ok:
            raise TypeError(
                f"Invalid arguments: {fn.name} expects {expected} argument(s), got {count}"
            )
        return fn.func(*args)

    if isinstance(fn, LambdaFunction):
        if len(args) != len(fn.parameters):
            raise TypeError(
                f"Invalid arguments: lambda expects {len(fn.parameters)} argument(s), "
                f"got {len(args)}"
            )
        new_env = fn.env.copy()
        new_env.update(zip(fn.parameters, args))
        return fn.body.eval(new_env)

    raise TypeError(f"Invalid arguments: {_type_name(fn)} object is not callable")


class CallExpr(Expr):
    """A function call expression."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = operands

    def eval(self, env):
        fn = _eval_operand(self.operator, env)
        args = [_eval_operand(operand, env) for operand in self.operands]
        return apply_procedure(fn, args)

    def __repr__(self):
        return f"CallExpr({self.operator!r}, {self.operands!r})"


class LambdaExpr(Expr):
    """A lambda expression; evaluates to a closure over the current environment."""

    def __init__(self, parameters, body):
        self.parameters = parameters
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, env)

    def __repr__(self):
        return f"LambdaExpr({self.parameters!r}, {self.body!r})"


def _numeric_args(name, args):
    """Check that all arguments are Numbers and return their Python values."""
    values = []
    for arg in args:
        if not isinstance(arg, Number):
            raise TypeError(
                f"Invalid arguments: {name} expects numbers, got {_type_name(arg)}"
            )
        values.append(arg.value)
    return values


def _prim_add(*args):
    return Number(sum(_numeric_args("add", args)))


def _prim_sub(*args):
    values = _numeric_args("sub", args)
    if len(values) == 1:
        return Number(-values[0])
    result = values[0]
    for value in values[1:]:
        result -= value
    return Number(result)


def _prim_mul(*args):
    result = 1
    for value in _numeric_args("mul", args):
        result *= value
    return Number(result)


def _prim_truediv(*args):
    values = _numeric_args("truediv", args)
    result = values[0]
    for value in values[1:]:
        result = result / value
    return Number(result)


def _prim_floordiv(*args):
    values = _numeric_args("floordiv", args)
    result = values[0]
    for value in values[1:]:
        result = result // value
    return Number(result)


def _prim_mod(*args):
    a, b = _numeric_args("mod", args)
    return Number(a % b)


def _prim_pow(*args):
    a, b = _numeric_args("pow", args)
    return Number(a ** b)


def _prim_abs(*args):
    values = _numeric_args("abs", args)
    return Number(abs(values[0]))


def _prim_max(*args):
    return Number(max(_numeric_args("max", args)))


def _prim_min(*args):
    return Number(min(_numeric_args("min", args)))


def _prim_int(*args):
    values = _numeric_args("int", args)
    return Number(int(values[0]))


def _prim_float(*args):
    values = _numeric_args("float", args)
    return Number(float(values[0]))


global_env = {
    'add': PrimitiveFunction('add', 0, _prim_add, variadic=True),
    'sub': PrimitiveFunction('sub', 1, _prim_sub, variadic=True),
    'mul': PrimitiveFunction('mul', 0, _prim_mul, variadic=True),
    'truediv': PrimitiveFunction('truediv', 2, _prim_truediv, variadic=True),
    'floordiv': PrimitiveFunction('floordiv', 2, _prim_floordiv, variadic=True),
    'mod': PrimitiveFunction('mod', 2, _prim_mod),
    'pow': PrimitiveFunction('pow', 2, _prim_pow),
    'abs': PrimitiveFunction('abs', 1, _prim_abs),
    'max': PrimitiveFunction('max', 1, _prim_max, variadic=True),
    'min': PrimitiveFunction('min', 1, _prim_min, variadic=True),
    'int': PrimitiveFunction('int', 1, _prim_int),
    'float': PrimitiveFunction('float', 1, _prim_float),
}
