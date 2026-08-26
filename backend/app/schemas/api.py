from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.entities import DocumentType, EmploymentType, ProcessingStatus, TaxRegime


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


class ReconciliationResultOut(ORMModel):
    id: str; item_type: str; item_subtype: str | None; primary_document_id: str | None; comparison_document_id: str | None
    primary_amount: Decimal | None; comparison_amount: Decimal | None; difference_amount: Decimal | None
    status: str; severity: str; code: str; message: str; confidence: Decimal; needs_review: bool; metadata_json: dict


class ReconciliationSummaryOut(ORMModel):
    id: str; financial_year: str; assessment_year: str; status: str; result_count: int; warning_count: int; error_count: int
    completed_at: datetime | None; results: list[ReconciliationResultOut]
