# TaxMate AI

TaxMate AI is an educational tax-preparation assistant for salaried employees in India. Milestones 1–3 cover profile creation, Form 16/AIS/Form 26AS extraction, reconciliation, and a traceable AY 2026–27 old-vs-new-regime estimate.

It does **not** submit an ITR, guarantee correctness, or replace a Chartered Accountant. A lower-tax comparison is an estimate, not personalised tax advice.

## Milestones 1–3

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
```

Reconciliation and tax calculation always use the latest successfully processed document of each supported type. Older uploads remain auditable but are excluded from the current estimate. Securities and mutual-fund transaction values are review signals and are never counted as capital gains.

The parser and authoritative arithmetic never call an LLM. Versioned rules live in `backend/app/tax_rules/`, isolated from routes, React, and parsing code.

## Repository

```text
backend/app/
  api/ core/ models/ schemas/ repositories/ services/
  parsers/ validators/ storage/ explanations/ tax_rules/ utils/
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

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Register |
| POST | `/api/auth/login` | Issue access/refresh pair |
| POST | `/api/auth/refresh` | Rotate refresh token and issue a new pair |
| POST | `/api/auth/logout` | Revoke refresh session |
| GET | `/api/auth/me` | Current user |
| GET, PUT | `/api/tax-profile` | Read/update tax profile |
| POST | `/api/documents/upload` | Upload Form 16, AIS, or Form 26AS PDF |
| GET | `/api/documents` | List owned documents |
| GET, DELETE | `/api/documents/{id}` | Read/delete owned document |
| POST | `/api/documents/{id}/process` | Idempotently parse and validate |
| GET | `/api/documents/{id}/extraction` | Masked extraction and explanations |
| GET | `/api/dashboard/readiness` | Deterministic preparation indicator |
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

All tax-profile, document and dashboard endpoints require `Authorization: Bearer <access-token>`.

## MySQL schema

The three migrations create sixteen InnoDB-compatible relational tables, including:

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

Inputs and outputs are JSON snapshots keyed by a SHA-256 input hash plus regime and rule version, so rerunning unchanged data returns the same record. Each result exposes slab steps, deduction decisions, assumptions, warnings and source-document IDs. Special-rate capital gains are excluded, and income above ₹50 lakh is explicitly `unsupported` because surcharge is outside this milestone.

## Security and privacy

- Argon2 password hashes; raw passwords and JWTs are never logged
- SHA-256 hashes—not raw refresh tokens—stored in MySQL, with rotation/revocation links
- Strict owner filters on document access and processing
- Generated UUID storage names and canonical-path checks
- Full PAN retained behind a specifically named protected field for future encryption-at-rest integration; only masked PAN leaves general APIs
- Raw document text is stored for parsing/audit but never returned by dashboard APIs or written to normal logs
- ORM-bound SQL parameters, restricted CORS, standardized safe errors and request identifiers

Production deployments should add a secrets manager, encrypted storage/volumes, malware scanning, HTTPS-only transport, secure token delivery appropriate to the deployment, retention/deletion policies, backups and access auditing.

## Tests

Tests use SQLite as an isolated persistence substitute and only synthetic data/PDFs; runtime production configuration remains MySQL.

```powershell
cd backend
python -m pytest -q
```

Coverage includes parsing/reconciliation plus AY 2026–27 slab edges, old/new rebates, marginal relief, statutory deduction caps, TDS/refunds, section 288 rounding, securities-turnover exclusion, unsupported surcharge scope, ownership, calculation idempotency and regime-comparison APIs.

## Known limitations

- Scanned PDFs require future OCR and are marked `needs_review`.
- Form 16 layouts vary; more parser strategies and fixtures will be needed.
- PAN storage is isolated but application-level encryption-at-rest is not implemented yet.
- AIS and Form 26AS layouts vary; the current rule parsers target machine-readable label/row formats and will need more production fixtures.
- AIS values do not automatically represent taxable income, and securities transaction values do not represent capital gains.
- Multiple employers are stored and aggregation-safe, but advanced employer-record matching is limited to exact TAN and conservative normalized names.
- Only AY 2026–27, normal-rate income, and resident salaried individuals below 60 are supported by the tax engine.
- Special-rate capital gains, house-property computation, surcharge, senior-citizen rules, business income and advanced deductions are explicitly not calculated.
- The lower estimated regime is a numeric comparison, not personalised advice. ITR generation and submission are not implemented.
- No LLM is used, and no ITR is generated or submitted.
- Readiness is only a preparation indicator.

## Roadmap

The recommended Milestone 4 is a cited tax knowledge base with retrieval-assisted explanations. Generated text must remain outside authoritative financial arithmetic.

## Disclaimer

TaxMate AI is an educational and tax-preparation assistance tool. It does not replace professional tax, legal, or Chartered Accountant advice. Tax laws and filing requirements may change, and users should verify important information before filing.
