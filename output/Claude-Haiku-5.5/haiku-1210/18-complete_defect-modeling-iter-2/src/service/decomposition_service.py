from service.algorithms import (
    DecompositionAlgorithm,
    DecompositionResult,
    LUAlgorithm,
    QRAlgorithm,
    HRAlgorithm,
    GRAlgorithm,
    URVAlgorithm,
)


class DecompositionService:
    """Registry and dispatcher for decomposition algorithms."""

    def __init__(self):
        self.registeredAlgorithms = {}

    def register(self, algorithm: DecompositionAlgorithm):
        key = algorithm.name.upper()
        self.registeredAlgorithms[key] = algorithm

    def available_algorithms(self):
        return list(self.registeredAlgorithms.keys())

    def get_algorithm(self, name):
        key = str(name).upper()
        if key not in self.registeredAlgorithms:
            raise ValueError(
                f"unknown algorithm '{name}'; available: "
                f"{', '.join(self.available_algorithms())}"
            )
        return self.registeredAlgorithms[key]

    def decompose(self, name, A) -> DecompositionResult:
        return self.get_algorithm(name).run(A)


def create_default_service():
    service = DecompositionService()
    for algorithm in (
        LUAlgorithm(),
        QRAlgorithm(),
        HRAlgorithm(),
        GRAlgorithm(),
        URVAlgorithm(),
    ):
        service.register(algorithm)
    return service
