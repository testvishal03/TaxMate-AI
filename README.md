# TaxMate AI

TaxMate AI is an educational tax-preparation assistant for salaried employees in India. Milestones 1–7 cover reviewed tax data, deterministic AY 2026–27 calculations, ITR-1/ITR-2 recommendation, internal drafts, official-schema mapping, provenance, validation, pre-filing review, and safe JSON exports.

It does **not** submit an ITR, guarantee correctness, or replace a Chartered Accountant. A lower-tax comparison is an estimate, not personalised tax advice.

## Milestones 1–7

- Registration, login, protected APIs, short-lived access JWTs, hashed/rotating refresh-token sessions, logout and revocation
- Tax questionnaire and one tax profile per user
- Secure Form 16 PDF upload with size, MIME, extension and magic-byte checks
- Storage abstraction with a local-filesystem implementation
- PyMuPDF text extraction, confidence-based Form 16 detection and rule-based field parsing
- Nullable financial values using `DECIMAL(15,2)`—missing values are never converted to zero
- Field evidence, confidence, review flags and deterministic validations
- Masked PAN/TAN in dashboard APIs and no financial contents in application logs
- Deterministic explanations and preparation-readiness score
- Responsive React dashboard, document workflow, extraction review, empty/error/loading states
- Transaction-level AIS and Form 26AS extraction with protected PAN and source evidence
- Document-independent normalized tax items with explicit amount semantics
- Deterministic, run-tracked salary/TDS/additional-information reconciliation
- Dedicated Tax Data Check UI and upgraded seven-part readiness score
- Canonical calculation input built from only the latest processed documents, with source provenance and no income double counting
- Versioned AY 2026–27 deterministic rules for resident salaried individuals below 60
- Old/new slabs, standard deduction, supported Chapter VI-A caps, section 87A rebate, new-regime marginal relief, 4% cess, TDS and statutory rounding
- Immutable, idempotent calculation snapshots and persisted regime comparisons
- Calculation trail, deduction review, assumptions, warnings, payable/refund and comparison UI
- Controlled, versioned ingestion of approved Income Tax Department sources
- Assessment-year/regime/topic-filtered hybrid retrieval with locally reproducible embeddings
- Grounded assistant conversations with validated citations and explicit user-context consent
- Privacy-minimized prompts, prompt-injection boundaries, knowledge-gap behavior and numerical consistency checks
- Optional OpenAI Responses provider plus a no-key extractive provider for local development and tests
- Canonical tax values with conflict review, confirmation/correction audit events, and stale-result tracking
- Prioritized preparation sessions and a dedicated ITR Preparation UI
- Broker capital-gains summary parsing and deliberately limited sections 111A/112A listed-equity calculations
- Assistant correction proposals that require explicit user confirmation before any authoritative change
- Three-state filing-profile facts and deterministic AY-specific ITR-1/ITR-2 eligibility reasons
- Canonical filing summaries, mapper-registry based TaxMate drafts, layered validation, staleness tracking, review, and export
- A dedicated ITR Filing page; no portal submission, authentication, OTP, EVC, or e-verification
- Controlled official AY 2026–27 ITR-1 V1.1 and ITR-2 V1.2 schema artifacts with SHA-256 verification and versioned MySQL ingestion
- Isolated official-schema adapters, field-level provenance, Draft-04 validation, deterministic cross-field checks, compatibility assessment, and Pre-Filing Review UI

## Architecture

```text
React + TypeScript
        │ JWT API
        ▼
FastAPI routes → services → repositories → SQLAlchemy → MySQL 8
                       │
                       ├→ DocumentStorage → local uploads
                       └→ PyMuPDF → Form16Parser → validators → relational extraction

Document → extraction → normalized data → reconciliation → canonical input
                                                       → versioned tax rules
                                                       → persisted estimate + trace

Verified manifest → versioned knowledge document → semantic chunks → embeddings
                                                           ↓ filtered retrieval
TaxMate result summary → sanitizer ────────────────────────→ assistant provider
                                                           ↓
                                              answer + validated citations
```

Reconciliation and tax calculation always use the latest successfully processed document of each supported type. Older uploads remain auditable but are excluded from the current estimate. Securities and mutual-fund transaction values are review signals and are never counted as capital gains.

The parser and authoritative arithmetic never call an LLM. Versioned rules live in `backend/app/tax_rules/`, isolated from routes, React, and parsing code.

Milestone 4 does not make retrieval text part of the calculation engine. Knowledge explains configured rules; changing an ingested page cannot change a tax result.

## Repository

```text
backend/app/
  api/ core/ models/ schemas/ repositories/ services/
  ai/ knowledge/ parsers/ validators/ storage/ explanations/ tax_rules/ utils/
backend/alembic/versions/     # initial MySQL migration
backend/tests/                # synthetic unit and integration tests
frontend/src/
  api/ components/ context/ layouts/ pages/ types/
docker-compose.yml            # MySQL 8.4 with health check and persistent volume
```

## Prerequisites

- Python 3.12+
- Node.js 20+
- Docker Desktop (or an existing MySQL 8+ server)

## Database and backend setup

From the repository root on PowerShell:

```powershell
Copy-Item backend/.env.example backend/.env
docker compose up -d mysql
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload
```

The Docker MySQL service is exposed on host port `3307` by default because many Windows installations already use `3306`. Override the mapping with `MYSQL_HOST_PORT`; keep backend `MYSQL_PORT` set to the same host port.

From Command Prompt, activate with `.venv\Scripts\activate.bat`. Change all development passwords and `JWT_SECRET` before any shared or deployed use. The database name defaults to `taxmate`. SQLAlchemy builds a `mysql+pymysql://` URL from the `MYSQL_*` variables and requests `utf8mb4`.

Swagger UI is at <http://localhost:8000/docs>, ReDoc at <http://localhost:8000/redoc>, and the health endpoint at <http://localhost:8000/health>.

## Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

The frontend defaults to `http://localhost:8000/api`. Override it with `VITE_API_URL`. Build with:

```powershell
npm run build
```

## Run backend and frontend together

After MySQL is healthy and `backend/.env` is configured, install the root development helper once and start both applications:

```powershell
npm install
npm run dev
```

This starts FastAPI on `http://localhost:8000` and Vite on `http://localhost:5173`. Press `Ctrl+C` once to stop both. MySQL remains managed separately with `docker compose up -d mysql`.

## Environment variables

See `backend/.env.example`. Important settings include JWT expiry, all MySQL connection fields, upload directory, maximum upload size, and the allowed frontend origin. `.env` and uploaded files are ignored by Git.

Milestone 4 settings include `AI_ENABLED`, `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, retrieval/history/token limits, rate limit, and provider timeout. The default `mock` LLM and `deterministic` embedding provider require no API key. To use OpenAI, set `LLM_PROVIDER=openai`, set an API key only in `backend/.env`, and choose a model available to your account. Never put provider keys in `VITE_*` variables or React code.

After applying migrations, ingest the small approved source manifest:

```powershell
cd backend
python -m app.cli.ingest_tax_knowledge
python -m app.cli.check_tax_knowledge
python -m app.cli.ingest_itr_schemas
```

The manifest is `backend/app/knowledge/sources/verified_sources.json`. Re-ingesting unchanged content is idempotent; changed content creates a new document version and supersedes the older version. Use `--force` only to rebuild chunks/embeddings after changing the ingestion algorithm. Runtime chat uses stored content and does not depend on government websites being available.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register |
| POST | `/api/auth/login` | Issue access/refresh pair |
| POST | `/api/auth/refresh` | Rotate refresh token and issue a new pair |
| POST | `/api/auth/logout` | Revoke refresh session |
| GET | `/api/auth/me` | Current user |
| GET, PUT | `/api/tax-profile` | Read/update tax profile |
| POST | `/api/documents/upload` | Upload Form 16, AIS, Form 26AS, or capital-gains PDF |
| GET | `/api/documents` | List owned documents |
| GET, DELETE | `/api/documents/{id}` | Read/delete owned document |
| POST | `/api/documents/{id}/process` | Idempotently parse and validate |
| GET | `/api/documents/{id}/extraction` | Masked extraction and explanations |
| GET | `/api/dashboard/readiness` | Deterministic preparation indicator |
| GET, POST | `/api/itr-preparation`, `/api/itr-preparation/start` | Current/start preparation workflow |
| GET | `/api/itr-preparation/requirements` | Prioritized preparation requirements |
| GET | `/api/canonical-tax-data` | Canonical values, provenance and conflicts |
| POST | `/api/canonical-tax-data/{id}/confirm` | Explicitly confirm a value/source |
| POST | `/api/canonical-tax-data/{id}/correct` | Save an auditable correction |
| GET, POST | `/api/itr/recommendation`, `/api/itr/recommendation/evaluate` | Deterministic current ITR-form recommendation |
| GET | `/api/itr/filing-summary` | Current canonical filing summary |
| POST | `/api/itr-drafts/generate` | Generate/reuse a TaxMate internal draft |
| GET | `/api/itr-drafts`, `/api/itr-drafts/{id}` | List/review owned drafts |
| GET | `/api/itr-drafts/{id}/validation` | Deterministic draft validation results |
| GET | `/api/itr-drafts/{id}/export` | Export a current, passing TaxMate Draft JSON |
| POST | `/api/itr-schema-drafts/generate` | Map the current internal draft through the active official schema adapter |
| GET | `/api/itr-schema-drafts`, `/api/itr-schema-drafts/{id}` | List/review owned schema-mapped drafts |
| GET | `/api/itr-schema-drafts/{id}/validation` | Official-schema and deterministic cross-field validation results |
| GET | `/api/itr-schema-drafts/{id}/provenance` | Field-to-canonical/calculation source traceability |
| GET | `/api/itr-schema-drafts/{id}/compatibility` | Separate schema and import-compatibility assessment |
| GET | `/api/itr-schema-drafts/{id}/export` | Export passing schema-mapped JSON—not an official import file |
| GET | `/api/itr-schema-drafts/{id}/review-package` | Export a safe TaxMate review package even when manual work remains |
| GET | `/api/pre-filing-review` | Aggregated deterministic pre-filing review and checklist |
| GET | `/api/itr-schemas/{assessment_year}/{form_type}` | Safe active official-schema metadata |
| POST | `/api/reconciliation/run` | Rebuild normalized cross-document checks idempotently |
| GET | `/api/reconciliation`, `/api/reconciliation/summary` | Latest reconciliation run |
| GET | `/api/reconciliation/{result_id}` | One owned result |
| GET | `/api/tax-calculations/input` | Preview canonical sourced input |
| POST | `/api/tax-calculations/run` | Persist/reuse an old or new regime calculation |
| GET | `/api/tax-calculations` | Calculation history |
| GET | `/api/tax-calculations/{id}` | Calculation input, result and audit trail |
| POST | `/api/tax-calculations/compare` | Run both regimes and persist comparison |
| GET | `/api/tax-calculations/comparison/latest` | Latest comparison |
| GET | `/api/tax-rules/{assessment_year}` | Rule scope, version and official sources |
| GET | `/api/assistant/status` | Assistant availability and provider mode |
| POST, GET | `/api/assistant/conversations` | Create/list owned conversations |
| GET | `/api/assistant/conversations/{id}` | Owned conversation with messages |
| POST | `/api/assistant/conversations/{id}/messages` | Ask with optional TaxMate context |
| POST | `/api/assistant/ask` | Create a conversation and ask in one request |

All tax-profile, document and dashboard endpoints require `Authorization: Bearer <access-token>`.

## MySQL schema

The eight migrations create thirty-nine InnoDB-compatible relational tables, including:

- `users`
- `refresh_tokens`
- `tax_profiles`
- `documents`
- `form16_extractions`
- `document_extracted_fields`
- `document_validation_results`
- `ais_extractions`, `ais_transactions`
- `form26as_extractions`, `form26as_tds_entries`
- `normalized_tax_items`
- `reconciliation_runs`, `reconciliation_results`
- `tax_calculation_runs`, `tax_regime_comparisons`
- `knowledge_sources`, `knowledge_documents`, `knowledge_chunks`, `knowledge_embeddings`
- `assistant_conversations`, `assistant_messages`
- `canonical_tax_values`, `tax_value_corrections`, `tax_data_audit_events`
- `preparation_sessions`, `preparation_requirements`, `preparation_answers`
- `capital_gains_extractions`, `capital_gains_items`
- `itr_form_recommendations`, `itr_drafts`, `itr_draft_validation_results`
- `itr_schema_sources`, `itr_schema_artifacts`, `itr_schema_mapped_drafts`
- `itr_field_mappings`, `itr_schema_validation_results`, `itr_schema_mapping_issues`

UUID strings are primary keys. Foreign keys use meaningful cascade behavior. Email, token hash, one-profile-per-user, one-extraction-per-document and one-field-name-per-document are unique. User/document, expiry, upload-time and validation lookup columns are indexed. Monetary columns are `DECIMAL(15,2)`; parser and validation metadata use MySQL JSON.

## Form 16 processing

The processor extracts text per page with PyMuPDF, scores multiple Form 16 markers, finds identity/year/money values near known labels, safely normalizes Indian-formatted currency, validates formats and year relationships, and saves evidence plus confidence. A second processing request replaces fields and validations within the same extraction instead of creating duplicates. Low-confidence values and validation warnings produce `needs_review`.

Supported fields include employee/employer identity, PAN/TAN, FY/AY, salary under section 17 components, gross salary, standard deduction, professional tax, income chargeable under salaries, Chapter VI-A/80C/80CCD(1B)/80D, taxable income, income tax, surcharge, cess, total tax and TDS. Layout variation means fields can remain unknown.

## AIS, Form 26AS and reconciliation

`AISParser` detects common AIS markers and produces multiple classified records for salary, bank/deposit interest, dividends, securities, mutual funds, rent, TDS-related and other/unknown information. Every amount carries a semantic such as `salary`, `interest`, or `gross_transaction_value`; securities sale values are never treated as gains.

`Form26ASParser` produces one TDS row per deductor/quarter-like source row, retaining TAN, section, paid amount, deducted amount, deposited amount, confidence and evidence. Reconciliation aggregates these rows before comparing them with aggregate Form 16 TDS.

The deterministic engine compares salary between Form 16 and AIS, compares aggregate TDS between Form 16 and 26AS, detects AIS-only interest/dividends, and flags securities/mutual-fund transactions for review. It uses exact TAN as the strongest identity key, conservative organization-name normalization as secondary evidence, a centralized ₹0.50 rounding tolerance, and a strict filing-period guard. Results use stable codes and never declare which conflicting source is legally correct.

## Deterministic tax calculation

Milestone 3 supports AY 2026–27 normal-rate income for a resident salaried individual below 60. It includes salary, AIS bank/deposit interest, dividends and other normal income; uses Form 26AS for deposited TDS credit when available; and evaluates structured Form 16 values for 80C, 80CCD(1B), 80D and professional tax. Profile booleans never become monetary claims.

Inputs and outputs are JSON snapshots keyed by a SHA-256 input hash plus regime and rule version. Supported broker-reported listed-equity STCG under section 111A is taxed at 20%, and supported section 112A LTCG at 12.5% above ₹1,25,000. Losses, unknown/mutual-fund classifications, basic-exemption adjustments and special-rate marginal-relief interactions are routed to review rather than approximated. Income above ₹50 lakh remains `unsupported` because surcharge is outside this milestone.

## Verified knowledge and grounded assistant

The initial knowledge policy permits authoritative Income Tax Department/CBDT webpages, FAQs, notifications, circulars, official PDFs and ITR instructions. The checked-in manifest contains only three narrowly scoped official sources: the AY 2026–27 salaried-individual page, AIS FAQs and Tax Credit Mismatch/Form 26AS FAQs. This is useful starter coverage, not a comprehensive tax-law corpus.

Controlled ingestion normalizes content, splits by headings and paragraphs, records content hashes and metadata, and stores embeddings separately from chunks. The default vector implementation remains inside MySQL and scans the small filtered corpus with cosine similarity plus exact section-keyword, authority, topic and year bonuses. Explicit knowledge for another assessment year is excluded; year-neutral definitions may supplement an exact-year query.

The assistant classifies questions deterministically, retrieves verified chunks, optionally adds a minimal owned-user summary, sanitizes it, and calls a replaceable provider. The backend—not the model—maps returned chunk IDs to source records and URLs. Missing retrieval produces `knowledge_gap`; unsupported topics and override attempts produce `unsupported`; provider failure affects only explanations.

The optional OpenAI integration uses the Responses API with structured JSON output and `store: false`. The built-in no-key provider is deliberately extractive: it summarizes only retrieved chunks and deterministic context. Neither provider can write tax-profile, reconciliation, or calculation records.

## ITR recommendation, filing summary, and draft export

Milestone 6 builds an ORM-independent `ITRFilingProfile` from canonical values, profile facts, preparation answers, current capital-gains classifications, open blockers, and the latest deterministic calculation. Required eligibility facts use `yes`, `no`, or `unknown`; unknown is never treated as false.

AY 2026–27 rule version `AY2026-27.ITR.v1.0.0` evaluates ITR-1 and ITR-2 separately. ITR-1 covers supported resident salary/other-source cases, up to two house properties when the underlying calculation is supported, and section 112A LTCG up to ₹1,25,000; STCG and the documented disqualifying conditions make it ineligible. ITR-2 supports TaxMate's salaried plus verified listed-equity capital-gains scope, but is not used as a catch-all: business/professional income, non-resident calculation, foreign mapping, losses, and complex capital gains remain unsupported or require review. Rules were verified on 30 August 2026 against the official Income Tax Department [AY 2026–27 salaried guidance](https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1), [ITR-1 FAQs](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/ITR1-FAQ?mobile-app=1), and [ITR-2 FAQs](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/file-itr-2-online).

The filing summary maps salary, supported other sources, separate section 111A/112A capital-gains categories, reported/eligible/claimed deductions, tax computation, TDS, payable/refund, blockers, and provenance. `TaxMateITRDraft` is an intermediate representation selected through an `ITR-1`/`ITR-2` mapper registry. It is deliberately not bound to the official portal schema and is labeled `internal_draft` and `portal_submission_ready: false`.

Validation layers cover completeness, current form eligibility, canonical/calculation freshness, field consistency, total-income arithmetic against the authoritative calculation, and TDS consistency. No independent tax calculation occurs in draft validation. A canonical correction or changed eligibility answer makes existing recommendations and drafts stale; stale or blocking drafts cannot be exported. Exports omit PAN/name from filenames and include a clear non-submission, non-portal-compatibility disclaimer.

## Official schema mapping and pre-filing review

Milestone 7 preserves the internal boundary: canonical data and the deterministic calculation still produce `TaxMateITRDraft`; official field names exist only in `backend/app/itr_schemas/` adapters. Controlled ingestion reads checked-in artifacts whose hashes must match `schema_manifest.json`, rejects non-local `$ref` values, stores immutable source/artifact versions, and selects only one active source per assessment year and form. Runtime mapping never depends on live network access.

The verified artifacts are the Income Tax Department's [ITR-1 AY 2026–27 JSON Schema V1.1](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-06/ITR-1_2026_Main_V1.1.json), SHA-256 `6a0ef9f64065431879dcc724869d8455a640bcf11279d1818eb19f11448ce763`, verified 31 August 2026, and [ITR-2 AY 2026–27 JSON Schema V1.2](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-08/ITR-2_2026_Main_V1.2.json), SHA-256 `4e34389cb1cb1a0d9261fc6db8594d9bdfaf761f13d4af6b84c1862510e2aeeb`, verified 31 August 2026. Adapter versions are `AY2026_27_ITR1_ADAPTER_V1` and `AY2026_27_ITR2_ADAPTER_V1`.

Adapters map only supported authoritative values: canonical salary and other sources, claimed—not merely reported—deductions, reconciled TDS, separate section 111A STCG and section 112A LTCG, and totals from the current calculation. They never use AIS turnover as capital gain or recalculate tax. Every mapped value receives a stable mapping-rule code, a value hash, and canonical/calculation/recommendation references.

`schema_valid` means the payload passes the controlled official Draft-04 JSON Schema. `cross_field_valid` means mapped amounts match current TaxMate authorities. `import_compatibility_unverified` means no official offline-utility import was performed. These statuses are intentionally independent. Missing PAN/address/DOB, filing section, verification declaration, bank details, or detailed capital-gain schedules are surfaced as blocking mapping issues rather than invented. Consequently, the review package can be useful while the schema-mapped JSON export remains blocked.

The Pre-Filing Review page aggregates recommendation/draft/schema freshness, schema and cross-field validations, coverage, missing/unsupported items, provenance, compatibility and export status. It never displays “filed” or “ready to submit,” and no portal authentication or submission functionality exists.

## Security and privacy

- Argon2 password hashes; raw passwords and JWTs are never logged
- SHA-256 hashes—not raw refresh tokens—stored in MySQL, with rotation/revocation links
- Strict owner filters on document access and processing
- Generated UUID storage names and canonical-path checks
- Full PAN retained behind a specifically named protected field for future encryption-at-rest integration; only masked PAN leaves general APIs
- Raw document text is stored for parsing/audit but never returned by dashboard APIs or written to normal logs
- External providers receive no full name, email, PAN/TAN, JWT, password, raw tax-document text, extraction JSON, local file paths or refresh tokens
- User context is opt-in per message and limited to the facts needed for the classified question
- Retrieved content is explicitly treated as untrusted reference text and cannot override the system boundary
- ORM-bound SQL parameters, restricted CORS, standardized safe errors and request identifiers

External AI providers may receive sanitized contextual data when the user enables TaxMate context. TaxMate must not send PAN, passwords, JWTs, raw tax documents, or unnecessary personal data to a model provider. Production deployments should additionally use a secrets manager, encrypted storage/volumes, malware scanning, HTTPS-only transport, appropriate retention/deletion policies, backups, provider data-processing review and access auditing.

## Tests

Tests use SQLite as an isolated persistence substitute and only synthetic data/PDFs; runtime production configuration remains MySQL.

```powershell
cd backend
python -m pytest -q
```

Coverage includes earlier parsing/reconciliation/calculation behavior plus HTML/PDF normalization, semantic chunking, metadata propagation, idempotent versioning, exact-year/regime/topic retrieval, inactive-source exclusion, context privacy, ownership, validated/unknown citations, retrieval/provider failures, prompt injection, retrieved instruction isolation and numerical integrity.

## Known limitations

- Scanned PDFs require future OCR and are marked `needs_review`.
- Form 16 layouts vary; more parser strategies and fixtures will be needed.
- PAN storage is isolated but application-level encryption-at-rest is not implemented yet.
- AIS and Form 26AS layouts vary; the current rule parsers target machine-readable label/row formats and will need more production fixtures.
- AIS values do not automatically represent taxable income, and securities transaction values do not represent capital gains.
- Multiple employers are stored and aggregation-safe, but advanced employer-record matching is limited to exact TAN and conservative normalized names.
- Only AY 2026–27 and resident salaried individuals below 60 are supported by the tax engine.
- Capital losses, unknown or mutual-fund gain classifications, house-property computation, surcharge, senior-citizen rules, business income and advanced deductions are explicitly not calculated.
- The lower estimated regime is a numeric comparison, not personalised advice. ITR generation and submission are not implemented.
- Knowledge coverage depends on ingested approved sources; the initial three-source set is intentionally narrow.
- AI explanations are not authoritative calculations and cannot override deterministic results.
- Complex capital gains, crypto, foreign income, business income, notices, audits and litigation remain unsupported and may require professional review.
- Provider availability affects only assistant explanations; AI-disabled mode leaves every earlier feature available.
- Tax-rule changes still require versioned deterministic code changes, regardless of retrieved knowledge.
- Only ITR-1 and ITR-2 are within the current form-selection scope; business/professional income is not forced into ITR-2.
- Foreign asset/income mapping, loss carry-forward, non-resident calculations, and complex capital gains require review or remain unsupported.
- TaxMate Draft JSON remains internal. A separate schema-mapped draft may pass official JSON Schema validation, but that does not guarantee Income Tax utility or portal import acceptance.
- Current profiles do not collect every official personal, filing, verification, bank, or transaction-level Schedule CG field; those gaps block validated schema export and require manual completion outside TaxMate.
- Official utility import compatibility is unverified; Milestone 7 does not run the offline utility.
- No Income Tax portal login, credentials, OTP, EVC, Aadhaar verification, submission, or e-verification is implemented or collected.
- No LLM can determine schema validity, and no ITR is submitted.
- Readiness is only a preparation indicator.

## Disclaimer

TaxMate AI is an educational and tax-preparation assistance tool. It does not replace professional tax, legal, or Chartered Accountant advice. Tax laws and filing requirements may change, and users should verify important information before filing.
