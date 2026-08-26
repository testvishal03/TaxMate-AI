from abc import ABC, abstractmethod


class TaxRuleSet(ABC):
    assessment_year: str

    @abstractmethod
    def validate_context(self, context: dict) -> list[str]: ...

