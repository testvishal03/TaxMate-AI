from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.entities import (CanonicalValueStatus, CorrectionReason, DocumentType, EmploymentType,
                                 NormalizedItemType, ProcessingStatus, TaxRegime)
from app.tax_rules.base import CapitalGainInput, DeductionEvaluation, SourceAmount, TaxTraceStep


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain at least one letter and one number")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(ORMModel):
    id: str
    full_name: str
    email: EmailStr
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut


class TaxProfileInput(BaseModel):
    financial_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    assessment_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    employment_type: EmploymentType = EmploymentType.SALARIED
    number_of_employers: int = Field(default=1, ge=1, le=20)
    annual_salary: Decimal | None = Field(default=None, ge=0)
    has_form16: bool = False
    has_ais: bool = False
    has_form26as: bool = False
    has_bank_interest: bool = False
    has_fd_interest: bool = False
    has_house_property: bool = False
    has_home_loan: bool = False
    has_car_loan: bool = False
    has_life_insurance: bool = False
    has_health_insurance: bool = False
    has_nps: bool = False
    has_mutual_funds: bool = False
    has_stocks: bool = False
    has_capital_gains: bool = False
    has_education_loan: bool = False
    has_other_income: bool = False
    preferred_tax_regime: TaxRegime = TaxRegime.UNDECIDED


class TaxProfileOut(TaxProfileInput, ORMModel):
    id: str
    user_id: str
    created_at: datetime
    updated_at: datetime


class DocumentOut(ORMModel):
    id: str
    document_type: DocumentType
    original_filename: str
    mime_type: str
    file_size: int
    processing_status: ProcessingStatus
    processing_error_code: str | None
    uploaded_at: datetime
    processed_at: datetime | None


class ExtractedFieldOut(ORMModel):
    field_name: str
    normalized_value: str | None
    confidence: Decimal
    source_text: str | None
    page_number: int | None
    needs_review: bool


class ValidationOut(ORMModel):
    severity: str
    code: str
    field_name: str | None
    message: str


class ExtractionOut(BaseModel):
    document_id: str
    employee_name: str | None
    employee_pan_masked: str | None
    employer_name: str | None
    employer_tan_masked: str | None
    financial_year: str | None
    assessment_year: str | None
    values: dict[str, Decimal | None]
    confidence_score: Decimal
    fields: list[ExtractedFieldOut]
    validations: list[ValidationOut]
    explanations: dict[str, str]


class ReadinessItem(BaseModel):
    label: str
    complete: bool
    detail: str


class ReadinessOut(BaseModel):
    score: int
    items: list[ReadinessItem]
    disclaimer: str
    filing_status: Literal["not_ready","needs_review","ready_for_draft","draft_ready","export_ready"] = "not_ready"
    form_eligibility: dict | None = None
    draft_status: dict | None = None
    pre_filing_status: dict | None = None
    blocking_items: list[dict | str] = Field(default_factory=list)


class CanonicalTaxValueOut(ORMModel):
    id: str; financial_year: str; assessment_year: str; item_type: NormalizedItemType; item_subtype: str
    canonical_amount: Decimal | None; amount_semantic: str; source_type: str; source_document_id: str | None
    selection_reason: str; status: CanonicalValueStatus; confidence: Decimal; user_confirmed: bool
    metadata_json: dict; updated_at: datetime


class CanonicalConfirmRequest(BaseModel):
    confirmed_amount: Decimal | None = Field(default=None,ge=0)
    source_document_id: str | None = None


class CanonicalCorrectionRequest(BaseModel):
    corrected_amount: Decimal = Field(ge=0)
    correction_reason: CorrectionReason
    explanation: str | None = Field(default=None,max_length=500)
    supporting_document_id: str | None = None


class PreparationSessionOut(ORMModel):
    id: str; financial_year: str; assessment_year: str; status: str; started_at: datetime; completed_at: datetime | None


class PreparationRequirementOut(ORMModel):
    id: str; requirement_type: str; requirement_code: str; title: str; description: str
    priority: str; status: str; related_item_type: str | None; related_document_type: str | None
    reason: str; metadata_json: dict; created_at: datetime; updated_at: datetime


class PreparationSummaryOut(BaseModel):
    session: PreparationSessionOut; requirements: list[PreparationRequirementOut]
    next_action: PreparationRequirementOut | None; blocking_count: int; open_count: int; ready: bool

class PreparationAnswerRequest(BaseModel):
    question_code: str = Field(min_length=3,max_length=100)
    value: str | int | bool


class ReconciliationResultOut(ORMModel):
    id: str; item_type: str; item_subtype: str | None; primary_document_id: str | None; comparison_document_id: str | None
    primary_amount: Decimal | None; comparison_amount: Decimal | None; difference_amount: Decimal | None
    status: str; severity: str; code: str; message: str; confidence: Decimal; needs_review: bool; metadata_json: dict


class ReconciliationSummaryOut(ORMModel):
    id: str; financial_year: str; assessment_year: str; status: str; result_count: int; warning_count: int; error_count: int
    completed_at: datetime | None; results: list[ReconciliationResultOut]


class TaxCalculationRequest(BaseModel):
    regime: Literal["old", "new"]


class TaxCalculationInputOut(BaseModel):
    user_id: str; financial_year: str; assessment_year: str; taxpayer_category: str
    salary: SourceAmount; bank_interest: SourceAmount; deposit_interest: SourceAmount
    dividend: SourceAmount; other_income: SourceAmount; tds_credit: SourceAmount
    capital_gains: list[CapitalGainInput]
    deductions_reported: dict[str, SourceAmount]; review_items: list[dict]
    assumptions: list[str]; source_document_ids: list[str]


class TaxCalculationOut(BaseModel):
    id: str; created_at: datetime; financial_year: str; assessment_year: str
    regime: Literal["old", "new"]; status: str; rule_version: str
    gross_total_income: Decimal; eligible_deductions: Decimal; taxable_income: Decimal
    tax_before_rebate: Decimal; rebate: Decimal; marginal_relief: Decimal
    tax_after_rebate: Decimal; surcharge: Decimal; cess: Decimal; gross_tax_liability: Decimal
    normal_income_tax: Decimal; special_rate_tax: Decimal
    tds_credit: Decimal; estimated_tax_payable: Decimal; estimated_refund: Decimal
    deductions: list[DeductionEvaluation]; trace: list[TaxTraceStep]
    assumptions: list[str]; warnings: list[str]; source_document_ids: list[str]
    disclaimer: str; input: TaxCalculationInputOut; is_stale: bool; canonical_data_fingerprint: str | None


class TaxCalculationListItem(ORMModel):
    id: str; financial_year: str; assessment_year: str; regime: str; status: str
    taxable_income: Decimal; gross_tax_liability: Decimal; tds_credit: Decimal
    estimated_tax_payable: Decimal; estimated_refund: Decimal; rule_version: str; created_at: datetime
    is_stale: bool = False


class TaxComparisonOut(BaseModel):
    id: str; financial_year: str; assessment_year: str; status: str
    lower_tax_regime: str | None; difference_amount: Decimal; created_at: datetime
    old: TaxCalculationOut; new: TaxCalculationOut


class AssistantConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=160)


class AssistantAskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    use_my_tax_data: bool = True


class AssistantCitation(BaseModel):
    source_id: str; title: str; authority: str; url: str; assessment_year: str | None
    section_heading: str | None; page_number: int | None; chunk_id: str


class AssistantAskResponse(BaseModel):
    message_id: str; answer: str; status: str; citations: list[AssistantCitation]
    used_user_context: bool; assessment_year: str | None; warnings: list[str]; links: list[dict]; actions: list[dict] = Field(default_factory=list)


class AssistantMessageOut(ORMModel):
    id: str; role: str; content: str; response_status: str | None
    citations_json: list; context_metadata_json: dict; model_name: str | None
    prompt_version: str | None; created_at: datetime


class AssistantConversationOut(ORMModel):
    id: str; title: str; created_at: datetime; updated_at: datetime


class AssistantConversationDetail(AssistantConversationOut):
    messages: list[AssistantMessageOut]
