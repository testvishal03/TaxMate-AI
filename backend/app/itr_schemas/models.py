from dataclasses import dataclass,field
from typing import Any

@dataclass
class SchemaMappingContext:
    taxmate_draft:dict
    calculation:dict
    recommendation:dict
    canonical:dict

@dataclass
class SchemaMappedResult:
    assessment_year:str
    form_type:str
    schema_version:str
    adapter_version:str
    payload:dict
    provenance:list[dict]=field(default_factory=list)
    issues:list[dict]=field(default_factory=list)
    mapped_sections:list[str]=field(default_factory=list)
    semantic_values:dict[str,int]=field(default_factory=dict)
