from abc import ABC,abstractmethod
from typing import Literal
from app.itr_rules.models import ITRFilingProfile,ITREligibilityResult

class ITRFormRule(ABC):
    form_type:Literal["ITR-1","ITR-2"];assessment_year:str;rule_version:str
    @abstractmethod
    def evaluate(self,profile:ITRFilingProfile)->ITREligibilityResult:...
