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


class AISCategory(str, enum.Enum):
    SALARY = "salary"; BANK_INTEREST = "bank_interest"; DEPOSIT_INTEREST = "deposit_interest"
    DIVIDEND = "dividend"; SECURITIES_TRANSACTION = "securities_transaction"
    MUTUAL_FUND_TRANSACTION = "mutual_fund_transaction"; CAPITAL_GAINS_RELATED = "capital_gains_related"
    RENT = "rent"; FOREIGN_REMITTANCE = "foreign_remittance"; TDS_RELATED = "tds_related"
    OTHER_INCOME = "other_income"; OTHER_TRANSACTION = "other_transaction"; UNKNOWN = "unknown"


class AmountSemantic(str, enum.Enum):
    INCOME = "income"; GROSS_TRANSACTION_VALUE = "gross_transaction_value"; TAX_DEDUCTED = "tax_deducted"
    TAX_DEPOSITED = "tax_deposited"; INTEREST = "interest"; DIVIDEND = "dividend"; SALARY = "salary"
    TAXABLE_GAIN = "taxable_gain"; CAPITAL_LOSS = "capital_loss"; UNKNOWN = "unknown"


class NormalizedItemType(str, enum.Enum):
    SALARY = "salary"; TDS = "tds"; BANK_INTEREST = "bank_interest"; DEPOSIT_INTEREST = "deposit_interest"
    DIVIDEND = "dividend"; SECURITIES_TRANSACTION = "securities_transaction"; MUTUAL_FUND_TRANSACTION = "mutual_fund_transaction"
    HOUSE_PROPERTY_RELATED = "house_property_related"; CAPITAL_GAIN_RELATED = "capital_gain_related"
    CAPITAL_GAIN = "capital_gain"; CAPITAL_LOSS = "capital_loss"; OTHER_INCOME = "other_income"; TAX_PAYMENT = "tax_payment"; UNKNOWN = "unknown"


class ReconciliationStatus(str, enum.Enum):
    MATCHED = "matched"; MATCHED_WITH_TOLERANCE = "matched_with_tolerance"; DIFFERENT = "different"
    MISSING_FROM_FORM16 = "missing_from_form16"; MISSING_FROM_AIS = "missing_from_ais"
    MISSING_FROM_26AS = "missing_from_26as"; ADDITIONAL_INFORMATION = "additional_information"
    NEEDS_REVIEW = "needs_review"; NOT_COMPARABLE = "not_comparable"


class CalculationRegime(str, enum.Enum):
    OLD = "old"
    NEW = "new"


class CalculationStatus(str, enum.Enum):
    COMPLETE = "complete"
    PROVISIONAL = "provisional"
    NEEDS_REVIEW = "needs_review"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class KnowledgeSourceType(str, enum.Enum):
    OFFICIAL_WEBPAGE = "official_webpage"
    OFFICIAL_PDF = "official_pdf"
    NOTIFICATION = "notification"
    CIRCULAR = "circular"
    FAQ = "faq"
    ITR_INSTRUCTION = "itr_instruction"
    RULE_REFERENCE = "rule_reference"
    MANUAL = "manual"


class KnowledgeProcessingStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"
    SUPERSEDED = "superseded"


class KnowledgeTopic(str, enum.Enum):
    FORM16 = "form16"; AIS = "ais"; FORM26AS = "form26as"; TDS = "tds"; SALARY = "salary"
    STANDARD_DEDUCTION = "standard_deduction"; SECTION_80C = "section_80c"; SECTION_80D = "section_80d"
    SECTION_80CCD = "section_80ccd"; SECTION_80E = "section_80e"; HOME_LOAN = "home_loan"
    LIFE_INSURANCE = "life_insurance"; HEALTH_INSURANCE = "health_insurance"; EDUCATION_LOAN = "education_loan"
    NPS = "nps"; OLD_REGIME = "old_regime"; NEW_REGIME = "new_regime"; REBATE = "rebate"
    CESS = "cess"; SURCHARGE = "surcharge"; ITR_FILING = "itr_filing"; CAPITAL_GAINS = "capital_gains"
    REFUND = "refund"; TAX_PAYABLE = "tax_payable"; RECONCILIATION = "reconciliation"; OTHER = "other"


class KnowledgeTaxRegime(str, enum.Enum):
    OLD = "old"; NEW = "new"; BOTH = "both"; NOT_APPLICABLE = "not_applicable"


class AssistantRole(str, enum.Enum):
    USER = "user"; ASSISTANT = "assistant"


class AssistantResponseStatus(str, enum.Enum):
    GROUNDED = "grounded"; PARTIAL = "partial"; KNOWLEDGE_GAP = "knowledge_gap"
    UNSUPPORTED = "unsupported"; PROVIDER_ERROR = "provider_error"


class CanonicalValueStatus(str, enum.Enum):
    SYSTEM_SELECTED="system_selected"; USER_CONFIRMED="user_confirmed"; USER_CORRECTED="user_corrected"
    NEEDS_REVIEW="needs_review"; CONFLICTED="conflicted"; UNSUPPORTED="unsupported"


class CorrectionStatus(str, enum.Enum):
    SUBMITTED="submitted"; ACCEPTED="accepted"; REJECTED="rejected"; SUPERSEDED="superseded"


class CorrectionReason(str, enum.Enum):
    PARSER_ERROR="parser_error"; WRONG_SOURCE_SELECTED="wrong_source_selected"; UPDATED_DOCUMENT="updated_document"
    USER_VERIFIED_DOCUMENT="user_verified_document"; DUPLICATE_INFORMATION="duplicate_information"
    INCORRECT_CATEGORY="incorrect_category"; OTHER="other"


class RequirementType(str, enum.Enum):
    MISSING_DOCUMENT="missing_document"; MISSING_VALUE="missing_value"; CONFIRMATION_REQUIRED="confirmation_required"
    CORRECTION_REQUIRED="correction_required"; UNSUPPORTED_INCOME="unsupported_income"; CAPITAL_GAINS_INFORMATION="capital_gains_information"
    RECONCILIATION_ISSUE="reconciliation_issue"; CALCULATION_ISSUE="calculation_issue"; PROFILE_QUESTION="profile_question"; OTHER="other"


class RequirementStatus(str, enum.Enum):
    OPEN="open"; RESOLVED="resolved"; DISMISSED="dismissed"; NOT_APPLICABLE="not_applicable"


class RequirementPriority(str, enum.Enum):
    LOW="low"; MEDIUM="medium"; HIGH="high"; BLOCKING="blocking"


class PreparationStatus(str, enum.Enum):
    IN_PROGRESS="in_progress"; NEEDS_REVIEW="needs_review"; READY_FOR_NEXT_STAGE="ready_for_next_stage"; COMPLETED="completed"


class CapitalAssetCategory(str, enum.Enum):
    LISTED_EQUITY="listed_equity"; EQUITY_MUTUAL_FUND="equity_mutual_fund"; DEBT_MUTUAL_FUND="debt_mutual_fund"
    OTHER_MUTUAL_FUND="other_mutual_fund"; OTHER_SECURITY="other_security"; UNKNOWN="unknown"


class CapitalGainType(str, enum.Enum):
    SHORT_TERM="short_term"; LONG_TERM="long_term"; UNKNOWN="unknown"


class ITRFormType(str, enum.Enum):
    ITR1="ITR-1"; ITR2="ITR-2"


class ITRRecommendationStatus(str, enum.Enum):
    RECOMMENDED="recommended"; NEEDS_REVIEW="needs_review"; UNSUPPORTED="unsupported"; BLOCKED="blocked"; STALE="stale"


class ITRDraftStatus(str, enum.Enum):
    INTERNAL_DRAFT="internal_draft"; NEEDS_REVIEW="needs_review"; UNSUPPORTED="unsupported"; STALE="stale"


class ITRValidationSeverity(str, enum.Enum):
    INFO="info"; WARNING="warning"; ERROR="error"; BLOCKING="blocking"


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


class AISExtraction(TimestampMixin, Base):
    __tablename__ = "ais_extractions"; __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str | None] = mapped_column(String(7), index=True)
    assessment_year: Mapped[str | None] = mapped_column(String(7), index=True)
    taxpayer_name: Mapped[str | None] = mapped_column(String(200))
    taxpayer_pan_protected: Mapped[str | None] = mapped_column(String(255))
    overall_confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0)
    raw_extraction_json: Mapped[dict] = mapped_column(JSON, default=dict)
    raw_text: Mapped[str | None] = mapped_column(Text)
    transactions: Mapped[list["AISTransaction"]] = relationship(cascade="all, delete-orphan")


class AISTransaction(TimestampMixin, Base):
    __tablename__ = "ais_transactions"
    __table_args__ = (Index("ix_ais_tx_user_year", "user_id", "financial_year"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ais_extraction_id: Mapped[str] = mapped_column(ForeignKey("ais_extractions.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[AISCategory] = mapped_column(Enum(AISCategory)); subcategory: Mapped[str | None] = mapped_column(String(100))
    information_source: Mapped[str | None] = mapped_column(String(255)); source_identifier: Mapped[str | None] = mapped_column(String(50), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    reported_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); accepted_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); modified_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    amount_semantic: Mapped[AmountSemantic] = mapped_column(Enum(AmountSemantic), default=AmountSemantic.UNKNOWN)
    transaction_date: Mapped[datetime | None] = mapped_column(DateTime); financial_year: Mapped[str | None] = mapped_column(String(7), index=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4)); needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    source_text: Mapped[str | None] = mapped_column(Text); page_number: Mapped[int | None] = mapped_column(Integer); metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class Form26ASExtraction(TimestampMixin, Base):
    __tablename__ = "form26as_extractions"; __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str | None] = mapped_column(String(7), index=True); assessment_year: Mapped[str | None] = mapped_column(String(7), index=True)
    taxpayer_name: Mapped[str | None] = mapped_column(String(200)); taxpayer_pan_protected: Mapped[str | None] = mapped_column(String(255))
    overall_confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0); raw_extraction_json: Mapped[dict] = mapped_column(JSON, default=dict); raw_text: Mapped[str | None] = mapped_column(Text)
    tds_entries: Mapped[list["Form26ASTDSEntry"]] = relationship(cascade="all, delete-orphan")


class Form26ASTDSEntry(TimestampMixin, Base):
    __tablename__ = "form26as_tds_entries"
    __table_args__ = (Index("ix_26as_user_year", "user_id", "financial_year"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    form26as_extraction_id: Mapped[str] = mapped_column(ForeignKey("form26as_extractions.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True); user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    deductor_name: Mapped[str | None] = mapped_column(String(255)); deductor_tan: Mapped[str | None] = mapped_column(String(20), index=True); section_code: Mapped[str | None] = mapped_column(String(20))
    transaction_date: Mapped[datetime | None] = mapped_column(DateTime); financial_year: Mapped[str | None] = mapped_column(String(7), index=True)
    amount_paid_or_credited: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); tax_deducted: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); tax_deposited: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    status: Mapped[str | None] = mapped_column(String(50)); confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4)); needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    source_text: Mapped[str | None] = mapped_column(Text); page_number: Mapped[int | None] = mapped_column(Integer); metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class NormalizedTaxItem(TimestampMixin, Base):
    __tablename__ = "normalized_tax_items"
    __table_args__ = (Index("ix_normalized_user_period_type", "user_id", "financial_year", "item_type"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id); user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str | None] = mapped_column(String(7), index=True); assessment_year: Mapped[str | None] = mapped_column(String(7), index=True)
    source_document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True); source_document_type: Mapped[DocumentType] = mapped_column(Enum(DocumentType))
    source_extraction_id: Mapped[str | None] = mapped_column(String(36)); source_record_id: Mapped[str | None] = mapped_column(String(36))
    item_type: Mapped[NormalizedItemType] = mapped_column(Enum(NormalizedItemType), index=True); item_subtype: Mapped[str | None] = mapped_column(String(100))
    source_name: Mapped[str | None] = mapped_column(String(255)); source_identifier: Mapped[str | None] = mapped_column(String(50), index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); amount_semantic: Mapped[AmountSemantic] = mapped_column(Enum(AmountSemantic)); transaction_date: Mapped[datetime | None] = mapped_column(DateTime)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4)); needs_review: Mapped[bool] = mapped_column(Boolean, default=False); metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"; __table_args__ = (Index("ix_rec_run_user_period", "user_id", "financial_year"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id); user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    canonical_data_fingerprint: Mapped[str | None] = mapped_column(String(64), index=True); is_stale: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    financial_year: Mapped[str] = mapped_column(String(7)); assessment_year: Mapped[str] = mapped_column(String(7)); started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now()); completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True)); status: Mapped[str] = mapped_column(String(30)); result_count: Mapped[int] = mapped_column(Integer, default=0); warning_count: Mapped[int] = mapped_column(Integer, default=0); error_count: Mapped[int] = mapped_column(Integer, default=0); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    results: Mapped[list["ReconciliationResult"]] = relationship(cascade="all, delete-orphan")


class ReconciliationResult(TimestampMixin, Base):
    __tablename__ = "reconciliation_results"; __table_args__ = (Index("ix_rec_result_user_status", "user_id", "status"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id); run_id: Mapped[str] = mapped_column(ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), index=True); user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str] = mapped_column(String(7)); assessment_year: Mapped[str] = mapped_column(String(7)); item_type: Mapped[NormalizedItemType] = mapped_column(Enum(NormalizedItemType), index=True); item_subtype: Mapped[str | None] = mapped_column(String(100))
    primary_item_id: Mapped[str | None] = mapped_column(ForeignKey("normalized_tax_items.id", ondelete="SET NULL")); comparison_item_id: Mapped[str | None] = mapped_column(ForeignKey("normalized_tax_items.id", ondelete="SET NULL")); primary_document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL")); comparison_document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    primary_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); comparison_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2)); difference_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    status: Mapped[ReconciliationStatus] = mapped_column(Enum(ReconciliationStatus), index=True); severity: Mapped[Severity] = mapped_column(Enum(Severity)); code: Mapped[str] = mapped_column(String(100)); message: Mapped[str] = mapped_column(Text); confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4)); needs_review: Mapped[bool] = mapped_column(Boolean, default=False); metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class TaxCalculationRun(Base):
    __tablename__ = "tax_calculation_runs"
    __table_args__ = (
        UniqueConstraint("user_id", "input_hash", "regime", "rule_version", name="uq_tax_run_input_regime_rule"),
        Index("ix_tax_run_user_period", "user_id", "financial_year", "assessment_year"),
        MYSQL_TABLE_ARGS,
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str] = mapped_column(String(7), index=True)
    assessment_year: Mapped[str] = mapped_column(String(7), index=True)
    regime: Mapped[CalculationRegime] = mapped_column(Enum(CalculationRegime), index=True)
    status: Mapped[CalculationStatus] = mapped_column(Enum(CalculationStatus), index=True)
    input_hash: Mapped[str] = mapped_column(String(64))
    input_snapshot_json: Mapped[dict] = mapped_column(JSON)
    result_snapshot_json: Mapped[dict] = mapped_column(JSON)
    gross_total_income: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    eligible_deductions: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    taxable_income: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    gross_tax_liability: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    tds_credit: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    estimated_tax_payable: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    estimated_refund: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    rule_version: Mapped[str] = mapped_column(String(50), index=True)
    canonical_data_fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TaxRegimeComparison(Base):
    __tablename__ = "tax_regime_comparisons"
    __table_args__ = (
        UniqueConstraint("old_regime_run_id", "new_regime_run_id", name="uq_tax_comparison_runs"),
        Index("ix_tax_comparison_user_period", "user_id", "financial_year", "assessment_year"),
        MYSQL_TABLE_ARGS,
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str] = mapped_column(String(7))
    assessment_year: Mapped[str] = mapped_column(String(7))
    old_regime_run_id: Mapped[str] = mapped_column(ForeignKey("tax_calculation_runs.id", ondelete="CASCADE"), index=True)
    new_regime_run_id: Mapped[str] = mapped_column(ForeignKey("tax_calculation_runs.id", ondelete="CASCADE"), index=True)
    old_regime_tax: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    new_regime_tax: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    difference_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    lower_tax_regime: Mapped[CalculationRegime | None] = mapped_column(Enum(CalculationRegime))
    status: Mapped[CalculationStatus] = mapped_column(Enum(CalculationStatus))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KnowledgeSource(TimestampMixin, Base):
    __tablename__ = "knowledge_sources"
    __table_args__ = (UniqueConstraint("url_hash", "assessment_year", name="uq_knowledge_source_url_hash_ay"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(300)); authority: Mapped[str] = mapped_column(String(200), index=True)
    source_type: Mapped[KnowledgeSourceType] = mapped_column(Enum(KnowledgeSourceType)); url: Mapped[str] = mapped_column(String(1000))
    url_hash: Mapped[str] = mapped_column(String(64), index=True)
    assessment_year: Mapped[str | None] = mapped_column(String(7), index=True); financial_year: Mapped[str | None] = mapped_column(String(7), index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True)); verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64), index=True); is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_authoritative: Mapped[bool] = mapped_column(Boolean, default=True, index=True); metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    documents: Mapped[list["KnowledgeDocument"]] = relationship(cascade="all, delete-orphan")


class KnowledgeDocument(TimestampMixin, Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (UniqueConstraint("source_id", "document_version", name="uq_knowledge_document_version"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300)); raw_text: Mapped[str] = mapped_column(Text); normalized_text: Mapped[str] = mapped_column(Text)
    document_version: Mapped[int] = mapped_column(Integer); content_hash: Mapped[str] = mapped_column(String(64), index=True)
    processing_status: Mapped[KnowledgeProcessingStatus] = mapped_column(Enum(KnowledgeProcessingStatus), index=True)
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(cascade="all, delete-orphan")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (UniqueConstraint("knowledge_document_id", "chunk_index", name="uq_knowledge_chunk_index"),
                      Index("ix_knowledge_chunk_filters", "assessment_year", "tax_regime", "topic"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    knowledge_document_id: Mapped[str] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer); content: Mapped[str] = mapped_column(Text); token_count: Mapped[int] = mapped_column(Integer)
    assessment_year: Mapped[str | None] = mapped_column(String(7), index=True); tax_regime: Mapped[KnowledgeTaxRegime] = mapped_column(Enum(KnowledgeTaxRegime), index=True)
    topic: Mapped[KnowledgeTopic] = mapped_column(Enum(KnowledgeTopic), index=True); section_heading: Mapped[str | None] = mapped_column(String(300))
    page_number: Mapped[int | None] = mapped_column(Integer); content_hash: Mapped[str] = mapped_column(String(64), index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    embedding: Mapped["KnowledgeEmbedding | None"] = relationship(cascade="all, delete-orphan", uselist=False)


class KnowledgeEmbedding(Base):
    __tablename__ = "knowledge_embeddings"; __table_args__ = MYSQL_TABLE_ARGS
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("knowledge_chunks.id", ondelete="CASCADE"), unique=True)
    provider: Mapped[str] = mapped_column(String(50)); model_name: Mapped[str] = mapped_column(String(100)); dimensions: Mapped[int] = mapped_column(Integer)
    vector_json: Mapped[list] = mapped_column(JSON); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AssistantConversation(TimestampMixin, Base):
    __tablename__ = "assistant_conversations"; __table_args__ = (Index("ix_assistant_conversation_user_updated", "user_id", "updated_at"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True); title: Mapped[str] = mapped_column(String(160))
    messages: Mapped[list["AssistantMessage"]] = relationship(cascade="all, delete-orphan", order_by="AssistantMessage.created_at")


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"; __table_args__ = (Index("ix_assistant_message_conversation_created", "conversation_id", "created_at"), MYSQL_TABLE_ARGS)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("assistant_conversations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[AssistantRole] = mapped_column(Enum(AssistantRole)); content: Mapped[str] = mapped_column(Text)
    response_status: Mapped[AssistantResponseStatus | None] = mapped_column(Enum(AssistantResponseStatus))
    citations_json: Mapped[list] = mapped_column(JSON, default=list); context_metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    provider: Mapped[str | None] = mapped_column(String(50)); model_name: Mapped[str | None] = mapped_column(String(100)); prompt_version: Mapped[str | None] = mapped_column(String(50))
    input_tokens: Mapped[int | None] = mapped_column(Integer); output_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CanonicalTaxValue(TimestampMixin, Base):
    __tablename__="canonical_tax_values"
    __table_args__=(UniqueConstraint("user_id","financial_year","item_type","item_subtype",name="uq_canonical_user_period_item"),
                    Index("ix_canonical_user_period_status","user_id","financial_year","status"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    financial_year: Mapped[str]=mapped_column(String(7));assessment_year: Mapped[str]=mapped_column(String(7));item_type: Mapped[NormalizedItemType]=mapped_column(Enum(NormalizedItemType),index=True)
    item_subtype: Mapped[str]=mapped_column(String(100),default="aggregate");canonical_amount: Mapped[Decimal | None]=mapped_column(Numeric(15,2));amount_semantic: Mapped[AmountSemantic]=mapped_column(Enum(AmountSemantic))
    canonical_text_value: Mapped[str | None]=mapped_column(Text);source_type: Mapped[str]=mapped_column(String(50));source_document_id: Mapped[str | None]=mapped_column(ForeignKey("documents.id",ondelete="SET NULL"),index=True)
    source_extraction_id: Mapped[str | None]=mapped_column(String(36));source_record_id: Mapped[str | None]=mapped_column(String(36));selection_reason: Mapped[str]=mapped_column(String(500))
    status: Mapped[CanonicalValueStatus]=mapped_column(Enum(CanonicalValueStatus),index=True);confidence: Mapped[Decimal]=mapped_column(Numeric(5,4),default=0)
    user_confirmed: Mapped[bool]=mapped_column(Boolean,default=False);metadata_json: Mapped[dict]=mapped_column(JSON,default=dict)
    corrections: Mapped[list["TaxValueCorrection"]]=relationship(cascade="all, delete-orphan")


class TaxValueCorrection(TimestampMixin, Base):
    __tablename__="tax_value_corrections";__table_args__=(Index("ix_correction_user_status","user_id","status"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    canonical_tax_value_id: Mapped[str]=mapped_column(ForeignKey("canonical_tax_values.id",ondelete="CASCADE"),index=True);original_value: Mapped[Decimal | None]=mapped_column(Numeric(15,2));corrected_value: Mapped[Decimal | None]=mapped_column(Numeric(15,2))
    original_text_value: Mapped[str | None]=mapped_column(Text);corrected_text_value: Mapped[str | None]=mapped_column(Text);correction_reason: Mapped[CorrectionReason]=mapped_column(Enum(CorrectionReason))
    explanation: Mapped[str | None]=mapped_column(String(500));supporting_document_id: Mapped[str | None]=mapped_column(ForeignKey("documents.id",ondelete="SET NULL"),index=True)
    status: Mapped[CorrectionStatus]=mapped_column(Enum(CorrectionStatus),index=True)


class PreparationSession(TimestampMixin, Base):
    __tablename__="preparation_sessions";__table_args__=(Index("ix_preparation_user_period","user_id","financial_year","status"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    financial_year: Mapped[str]=mapped_column(String(7));assessment_year: Mapped[str]=mapped_column(String(7));status: Mapped[PreparationStatus]=mapped_column(Enum(PreparationStatus),index=True)
    started_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now());completed_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True));metadata_json: Mapped[dict]=mapped_column(JSON,default=dict)


class PreparationRequirement(TimestampMixin, Base):
    __tablename__="preparation_requirements";__table_args__=(UniqueConstraint("user_id","financial_year","requirement_code",name="uq_requirement_user_period_code"),Index("ix_requirement_user_priority","user_id","status","priority"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    financial_year: Mapped[str]=mapped_column(String(7));assessment_year: Mapped[str]=mapped_column(String(7));requirement_type: Mapped[RequirementType]=mapped_column(Enum(RequirementType));requirement_code: Mapped[str]=mapped_column(String(100))
    title: Mapped[str]=mapped_column(String(200));description: Mapped[str]=mapped_column(Text);priority: Mapped[RequirementPriority]=mapped_column(Enum(RequirementPriority),index=True);status: Mapped[RequirementStatus]=mapped_column(Enum(RequirementStatus),index=True)
    related_item_type: Mapped[NormalizedItemType | None]=mapped_column(Enum(NormalizedItemType));related_document_type: Mapped[DocumentType | None]=mapped_column(Enum(DocumentType));reason: Mapped[str]=mapped_column(String(500));metadata_json: Mapped[dict]=mapped_column(JSON,default=dict);resolved_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))


class PreparationAnswer(TimestampMixin, Base):
    __tablename__="preparation_answers";__table_args__=(UniqueConstraint("preparation_session_id","question_code",name="uq_preparation_answer_question"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);preparation_session_id: Mapped[str]=mapped_column(ForeignKey("preparation_sessions.id",ondelete="CASCADE"),index=True);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    question_code: Mapped[str]=mapped_column(String(100));answer_type: Mapped[str]=mapped_column(String(30));answer_value_json: Mapped[dict]=mapped_column(JSON);status: Mapped[str]=mapped_column(String(30))


class CapitalGainsExtraction(TimestampMixin, Base):
    __tablename__="capital_gains_extractions";__table_args__=MYSQL_TABLE_ARGS
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);document_id: Mapped[str]=mapped_column(ForeignKey("documents.id",ondelete="CASCADE"),unique=True);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    broker_name: Mapped[str | None]=mapped_column(String(200));financial_year: Mapped[str | None]=mapped_column(String(7),index=True);assessment_year: Mapped[str | None]=mapped_column(String(7),index=True)
    short_term_gain: Mapped[Decimal | None]=mapped_column(Numeric(15,2));long_term_gain: Mapped[Decimal | None]=mapped_column(Numeric(15,2));short_term_loss: Mapped[Decimal | None]=mapped_column(Numeric(15,2));long_term_loss: Mapped[Decimal | None]=mapped_column(Numeric(15,2))
    overall_confidence: Mapped[Decimal]=mapped_column(Numeric(5,4),default=0);raw_extraction_json: Mapped[dict]=mapped_column(JSON,default=dict);raw_text: Mapped[str | None]=mapped_column(Text)
    items: Mapped[list["CapitalGainsItem"]]=relationship(cascade="all, delete-orphan")


class CapitalGainsItem(TimestampMixin, Base):
    __tablename__="capital_gains_items";__table_args__=(Index("ix_capital_item_user_year","user_id","financial_year","asset_category"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);capital_gains_extraction_id: Mapped[str]=mapped_column(ForeignKey("capital_gains_extractions.id",ondelete="CASCADE"),index=True);document_id: Mapped[str]=mapped_column(ForeignKey("documents.id",ondelete="CASCADE"),index=True);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    financial_year: Mapped[str | None]=mapped_column(String(7));asset_category: Mapped[CapitalAssetCategory]=mapped_column(Enum(CapitalAssetCategory));gain_type: Mapped[CapitalGainType]=mapped_column(Enum(CapitalGainType));gross_sale_value: Mapped[Decimal | None]=mapped_column(Numeric(15,2));cost_basis: Mapped[Decimal | None]=mapped_column(Numeric(15,2));gain_amount: Mapped[Decimal | None]=mapped_column(Numeric(15,2));loss_amount: Mapped[Decimal | None]=mapped_column(Numeric(15,2));tax_treatment_code: Mapped[str]=mapped_column(String(50));confidence: Mapped[Decimal]=mapped_column(Numeric(5,4));needs_review: Mapped[bool]=mapped_column(Boolean,default=False);source_text: Mapped[str | None]=mapped_column(Text);page_number: Mapped[int | None]=mapped_column(Integer);metadata_json: Mapped[dict]=mapped_column(JSON,default=dict)


class TaxDataAuditEvent(Base):
    __tablename__="tax_data_audit_events";__table_args__=(Index("ix_tax_audit_user_created","user_id","created_at"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True);event_type: Mapped[str]=mapped_column(String(100),index=True);entity_type: Mapped[str]=mapped_column(String(100));entity_id: Mapped[str]=mapped_column(String(36),index=True);before_json: Mapped[dict]=mapped_column(JSON,default=dict);after_json: Mapped[dict]=mapped_column(JSON,default=dict);reason: Mapped[str | None]=mapped_column(String(500));created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())


class ITRFormRecommendation(TimestampMixin, Base):
    __tablename__="itr_form_recommendations";__table_args__=(Index("ix_itr_recommendation_user_period","user_id","assessment_year","created_at"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True);financial_year: Mapped[str]=mapped_column(String(7));assessment_year: Mapped[str]=mapped_column(String(7),index=True)
    recommended_form: Mapped[ITRFormType | None]=mapped_column(Enum(ITRFormType),index=True);status: Mapped[ITRRecommendationStatus]=mapped_column(Enum(ITRRecommendationStatus),index=True);eligibility_json: Mapped[dict]=mapped_column(JSON);profile_snapshot_json: Mapped[dict]=mapped_column(JSON)
    primary_reason: Mapped[str]=mapped_column(String(500));reasons_json: Mapped[list]=mapped_column(JSON,default=list);blocking_reasons_json: Mapped[list]=mapped_column(JSON,default=list);warnings_json: Mapped[list]=mapped_column(JSON,default=list);rule_version: Mapped[str]=mapped_column(String(50),index=True);canonical_data_version: Mapped[str]=mapped_column(String(64),index=True);calculation_run_id: Mapped[str | None]=mapped_column(ForeignKey("tax_calculation_runs.id",ondelete="SET NULL"),index=True);is_stale: Mapped[bool]=mapped_column(Boolean,default=False,index=True)
    drafts: Mapped[list["ITRDraft"]]=relationship(cascade="all, delete-orphan")


class ITRDraft(TimestampMixin, Base):
    __tablename__="itr_drafts";__table_args__=(Index("ix_itr_draft_user_period","user_id","assessment_year","created_at"),Index("ix_itr_draft_user_status","user_id","status","is_stale"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True);financial_year: Mapped[str]=mapped_column(String(7));assessment_year: Mapped[str]=mapped_column(String(7),index=True);form_type: Mapped[ITRFormType]=mapped_column(Enum(ITRFormType),index=True);status: Mapped[ITRDraftStatus]=mapped_column(Enum(ITRDraftStatus),index=True)
    draft_json: Mapped[dict]=mapped_column(JSON);schema_version: Mapped[str]=mapped_column(String(100));schema_reference: Mapped[str | None]=mapped_column(String(1000));validation_status: Mapped[str]=mapped_column(String(30),index=True);canonical_data_version: Mapped[str]=mapped_column(String(64),index=True);source_fingerprint: Mapped[str]=mapped_column(String(64),index=True);calculation_run_id: Mapped[str]=mapped_column(ForeignKey("tax_calculation_runs.id",ondelete="RESTRICT"),index=True);recommendation_id: Mapped[str]=mapped_column(ForeignKey("itr_form_recommendations.id",ondelete="CASCADE"),index=True);rule_version: Mapped[str]=mapped_column(String(50));is_stale: Mapped[bool]=mapped_column(Boolean,default=False,index=True)
    validations: Mapped[list["ITRDraftValidationResult"]]=relationship(cascade="all, delete-orphan")


class ITRDraftValidationResult(Base):
    __tablename__="itr_draft_validation_results";__table_args__=(Index("ix_itr_validation_draft_severity","draft_id","severity"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);draft_id: Mapped[str]=mapped_column(ForeignKey("itr_drafts.id",ondelete="CASCADE"),index=True);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True);severity: Mapped[ITRValidationSeverity]=mapped_column(Enum(ITRValidationSeverity),index=True);code: Mapped[str]=mapped_column(String(100),index=True);field_path: Mapped[str | None]=mapped_column(String(300));message: Mapped[str]=mapped_column(String(500));metadata_json: Mapped[dict]=mapped_column(JSON,default=dict);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())


class ITRSchemaSource(TimestampMixin, Base):
    __tablename__="itr_schema_sources";__table_args__=(UniqueConstraint("assessment_year","form_type","content_hash",name="uq_itr_schema_source_version"),Index("ix_itr_schema_source_active","assessment_year","form_type","is_active"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);assessment_year: Mapped[str]=mapped_column(String(7),index=True);form_type: Mapped[ITRFormType]=mapped_column(Enum(ITRFormType),index=True)
    title: Mapped[str]=mapped_column(String(300));authority: Mapped[str]=mapped_column(String(200));source_url: Mapped[str]=mapped_column(String(1000));schema_version: Mapped[str]=mapped_column(String(50),index=True)
    retrieved_at: Mapped[datetime]=mapped_column(DateTime(timezone=True));verified_at: Mapped[datetime]=mapped_column(DateTime(timezone=True));content_hash: Mapped[str]=mapped_column(String(64),index=True);is_active: Mapped[bool]=mapped_column(Boolean,default=True,index=True);metadata_json: Mapped[dict]=mapped_column(JSON,default=dict)
    artifacts: Mapped[list["ITRSchemaArtifact"]]=relationship(cascade="all, delete-orphan")


class ITRSchemaArtifact(TimestampMixin, Base):
    __tablename__="itr_schema_artifacts";__table_args__=(UniqueConstraint("schema_source_id","artifact_name","content_hash",name="uq_itr_schema_artifact_hash"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);schema_source_id: Mapped[str]=mapped_column(ForeignKey("itr_schema_sources.id",ondelete="CASCADE"),index=True);artifact_type: Mapped[str]=mapped_column(String(40),index=True);artifact_name: Mapped[str]=mapped_column(String(255));raw_schema_json: Mapped[dict]=mapped_column(JSON);normalized_schema_json: Mapped[dict]=mapped_column(JSON);content_hash: Mapped[str]=mapped_column(String(64),index=True);processing_status: Mapped[str]=mapped_column(String(30),index=True)


class ITRSchemaMappedDraft(TimestampMixin, Base):
    __tablename__="itr_schema_mapped_drafts";__table_args__=(UniqueConstraint("user_id","source_fingerprint",name="uq_itr_schema_draft_fingerprint"),Index("ix_itr_schema_draft_user_status","user_id","status","is_stale"),Index("ix_itr_schema_draft_period_form","assessment_year","form_type","created_at"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True);itr_draft_id: Mapped[str]=mapped_column(ForeignKey("itr_drafts.id",ondelete="CASCADE"),index=True);assessment_year: Mapped[str]=mapped_column(String(7),index=True);form_type: Mapped[ITRFormType]=mapped_column(Enum(ITRFormType),index=True);schema_source_id: Mapped[str]=mapped_column(ForeignKey("itr_schema_sources.id",ondelete="RESTRICT"),index=True);schema_version: Mapped[str]=mapped_column(String(50),index=True);adapter_version: Mapped[str]=mapped_column(String(60));status: Mapped[str]=mapped_column(String(30),index=True);mapped_payload_json: Mapped[dict]=mapped_column(JSON);source_fingerprint: Mapped[str]=mapped_column(String(64),index=True);validation_status: Mapped[str]=mapped_column(String(30),index=True);cross_field_status: Mapped[str]=mapped_column(String(30),index=True);compatibility_status: Mapped[str]=mapped_column(String(40),index=True);import_compatibility: Mapped[str]=mapped_column(String(50));coverage_json: Mapped[dict]=mapped_column(JSON,default=dict);is_stale: Mapped[bool]=mapped_column(Boolean,default=False,index=True)
    field_mappings: Mapped[list["ITRFieldMapping"]]=relationship(cascade="all, delete-orphan");validations: Mapped[list["ITRSchemaValidationResult"]]=relationship(cascade="all, delete-orphan");mapping_issues: Mapped[list["ITRSchemaMappingIssue"]]=relationship(cascade="all, delete-orphan")


class ITRFieldMapping(Base):
    __tablename__="itr_field_mappings";__table_args__=(Index("ix_itr_field_mapping_draft_path","schema_mapped_draft_id","schema_path"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);schema_mapped_draft_id: Mapped[str]=mapped_column(ForeignKey("itr_schema_mapped_drafts.id",ondelete="CASCADE"),index=True);schema_path: Mapped[str]=mapped_column(String(500));source_type: Mapped[str]=mapped_column(String(50));source_id: Mapped[str | None]=mapped_column(String(36));canonical_tax_value_id: Mapped[str | None]=mapped_column(ForeignKey("canonical_tax_values.id",ondelete="SET NULL"),index=True);calculation_run_id: Mapped[str | None]=mapped_column(ForeignKey("tax_calculation_runs.id",ondelete="SET NULL"),index=True);recommendation_id: Mapped[str | None]=mapped_column(ForeignKey("itr_form_recommendations.id",ondelete="SET NULL"),index=True);mapping_rule_code: Mapped[str]=mapped_column(String(100),index=True);value_hash: Mapped[str]=mapped_column(String(64));created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())


class ITRSchemaValidationResult(Base):
    __tablename__="itr_schema_validation_results";__table_args__=(Index("ix_itr_schema_validation_draft_severity","schema_mapped_draft_id","severity"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);schema_mapped_draft_id: Mapped[str]=mapped_column(ForeignKey("itr_schema_mapped_drafts.id",ondelete="CASCADE"),index=True);user_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True);severity: Mapped[str]=mapped_column(String(20),index=True);code: Mapped[str]=mapped_column(String(100),index=True);schema_path: Mapped[str | None]=mapped_column(String(500));message: Mapped[str]=mapped_column(String(800));metadata_json: Mapped[dict]=mapped_column(JSON,default=dict);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())


class ITRSchemaMappingIssue(Base):
    __tablename__="itr_schema_mapping_issues";__table_args__=(Index("ix_itr_schema_issue_draft_blocking","schema_mapped_draft_id","blocking"),MYSQL_TABLE_ARGS)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id);schema_mapped_draft_id: Mapped[str]=mapped_column(ForeignKey("itr_schema_mapped_drafts.id",ondelete="CASCADE"),index=True);issue_type: Mapped[str]=mapped_column(String(50),index=True);schema_path: Mapped[str | None]=mapped_column(String(500));code: Mapped[str]=mapped_column(String(100),index=True);message: Mapped[str]=mapped_column(String(800));blocking: Mapped[bool]=mapped_column(Boolean,default=False,index=True);created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
