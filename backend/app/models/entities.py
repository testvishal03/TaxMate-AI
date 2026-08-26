import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (JSON, Boolean, DateTime, Enum, ForeignKey, Index, Integer,
                        Numeric, String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

MYSQL_TABLE_ARGS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def new_id() -> str:
    return str(uuid.uuid4())


class EmploymentType(str, enum.Enum):
    SALARIED = "salaried"
    RETIRED = "retired"
    OTHER = "other"


class TaxRegime(str, enum.Enum):
    OLD = "old"
    NEW = "new"
    UNDECIDED = "undecided"


class DocumentType(str, enum.Enum):
    FORM_16 = "FORM_16"
    AIS = "AIS"
    FORM_26AS = "FORM_26AS"
    SALARY_SLIP = "SALARY_SLIP"
    BANK_INTEREST_CERTIFICATE = "BANK_INTEREST_CERTIFICATE"
    HOME_LOAN_CERTIFICATE = "HOME_LOAN_CERTIFICATE"
    LIFE_INSURANCE_PROOF = "LIFE_INSURANCE_PROOF"
    HEALTH_INSURANCE_PROOF = "HEALTH_INSURANCE_PROOF"
    EDUCATION_LOAN_CERTIFICATE = "EDUCATION_LOAN_CERTIFICATE"
    CAPITAL_GAINS_STATEMENT = "CAPITAL_GAINS_STATEMENT"
    INVESTMENT_PROOF = "INVESTMENT_PROOF"
    OTHER = "OTHER"


class ProcessingStatus(str, enum.Enum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"


class Severity(str, enum.Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    full_name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    tax_profile: Mapped["TaxProfile | None"] = relationship(back_populates="user", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    replaced_by_token_id: Mapped[str | None] = mapped_column(ForeignKey("refresh_tokens.id", ondelete="SET NULL"))


class TaxProfile(TimestampMixin, Base):
    __tablename__ = "tax_profiles"
    __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    financial_year: Mapped[str] = mapped_column(String(7))
    assessment_year: Mapped[str] = mapped_column(String(7))
    employment_type: Mapped[EmploymentType] = mapped_column(Enum(EmploymentType))
    number_of_employers: Mapped[int] = mapped_column(Integer, default=1)
    annual_salary: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    has_form16: Mapped[bool] = mapped_column(Boolean, default=False)
    has_ais: Mapped[bool] = mapped_column(Boolean, default=False)
    has_form26as: Mapped[bool] = mapped_column(Boolean, default=False)
    has_bank_interest: Mapped[bool] = mapped_column(Boolean, default=False)
    has_fd_interest: Mapped[bool] = mapped_column(Boolean, default=False)
    has_house_property: Mapped[bool] = mapped_column(Boolean, default=False)
    has_home_loan: Mapped[bool] = mapped_column(Boolean, default=False)
    has_car_loan: Mapped[bool] = mapped_column(Boolean, default=False)
    has_life_insurance: Mapped[bool] = mapped_column(Boolean, default=False)
    has_health_insurance: Mapped[bool] = mapped_column(Boolean, default=False)
    has_nps: Mapped[bool] = mapped_column(Boolean, default=False)
    has_mutual_funds: Mapped[bool] = mapped_column(Boolean, default=False)
    has_stocks: Mapped[bool] = mapped_column(Boolean, default=False)
    has_capital_gains: Mapped[bool] = mapped_column(Boolean, default=False)
    has_education_loan: Mapped[bool] = mapped_column(Boolean, default=False)
    has_other_income: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred_tax_regime: Mapped[TaxRegime] = mapped_column(Enum(TaxRegime), default=TaxRegime.UNDECIDED)
    user: Mapped[User] = relationship(back_populates="tax_profile")


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_user_uploaded", "user_id", "uploaded_at"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    document_type: Mapped[DocumentType] = mapped_column(Enum(DocumentType))
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True)
    file_path: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(Integer)
    processing_status: Mapped[ProcessingStatus] = mapped_column(Enum(ProcessingStatus), default=ProcessingStatus.UPLOADED)
    processing_error_code: Mapped[str | None] = mapped_column(String(100))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(back_populates="documents")
    extraction: Mapped["Form16Extraction | None"] = relationship(back_populates="document", cascade="all, delete-orphan", uselist=False)
    extracted_fields: Mapped[list["DocumentExtractedField"]] = relationship(cascade="all, delete-orphan")
    validation_results: Mapped[list["DocumentValidationResult"]] = relationship(cascade="all, delete-orphan")


MONEY_FIELDS = (
    "gross_salary", "salary_under_section_17_1", "perquisites_17_2", "profits_in_lieu_17_3",
    "standard_deduction", "professional_tax", "income_chargeable_under_salaries",
    "chapter_vi_a_deductions", "section_80c", "section_80ccd_1b", "section_80d",
    "total_taxable_income", "income_tax", "surcharge", "health_education_cess",
    "total_tax_payable", "tds_deducted",
)


class Form16Extraction(TimestampMixin, Base):
    __tablename__ = "form16_extractions"
    __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    employee_name: Mapped[str | None] = mapped_column(String(200))
    employee_pan_protected: Mapped[str | None] = mapped_column(String(255))
    employer_name: Mapped[str | None] = mapped_column(String(255))
    employer_tan: Mapped[str | None] = mapped_column(String(20))
    financial_year: Mapped[str | None] = mapped_column(String(7))
    assessment_year: Mapped[str | None] = mapped_column(String(7))
    gross_salary: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    salary_under_section_17_1: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    perquisites_17_2: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    profits_in_lieu_17_3: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    standard_deduction: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    professional_tax: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    income_chargeable_under_salaries: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    chapter_vi_a_deductions: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    section_80c: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    section_80ccd_1b: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    section_80d: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    total_taxable_income: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    income_tax: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    surcharge: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    health_education_cess: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    total_tax_payable: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    tds_deducted: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0)
    raw_extraction_json: Mapped[dict] = mapped_column(JSON, default=dict)
    raw_text: Mapped[str | None] = mapped_column(Text)
    document: Mapped[Document] = relationship(back_populates="extraction")


class DocumentExtractedField(Base):
    __tablename__ = "document_extracted_fields"
    __table_args__ = (UniqueConstraint("document_id", "field_name", name="uq_document_field"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    field_name: Mapped[str] = mapped_column(String(100))
    field_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    source_text: Mapped[str | None] = mapped_column(Text)
    page_number: Mapped[int | None] = mapped_column(Integer)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentValidationResult(Base):
    __tablename__ = "document_validation_results"
    __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    extraction_id: Mapped[str] = mapped_column(ForeignKey("form16_extractions.id", ondelete="CASCADE"), index=True)
    severity: Mapped[Severity] = mapped_column(Enum(Severity))
    code: Mapped[str] = mapped_column(String(100))
    field_name: Mapped[str | None] = mapped_column(String(100))
    message: Mapped[str] = mapped_column(String(500))
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
