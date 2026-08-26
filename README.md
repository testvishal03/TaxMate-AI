# TaxMate AI

TaxMate AI is an educational tax-preparation assistant for salaried employees in India. Milestone 1 helps a user create a tax profile, upload a machine-readable Form 16 PDF, review structured extracted values, understand key terms, and track preparation readiness.

It does **not** calculate or submit an ITR, recommend a tax regime, guarantee correctness, or replace a Chartered Accountant.

## Milestone 1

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

## Architecture

```text
React + TypeScript
        │ JWT API
        ▼
FastAPI routes → services → repositories → SQLAlchemy → MySQL 8
                       │
                       ├→ DocumentStorage → local uploads
                       └→ PyMuPDF → Form16Parser → validators → relational extraction

Document → extraction → structured data → validation → versioned rules (future)
                                               → calculation (future) → explanation
```

The parser never calls an LLM. Tax calculation and eligibility are intentionally absent. Versioned rule registration starts at `backend/app/tax_rules/`; the AY 2026-27 module is an explicit no-calculation placeholder, so changing tax rules need not leak into routes, React, or parsing code.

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
| POST | `/api/documents/upload` | Upload Form 16 PDF |
| GET | `/api/documents` | List owned documents |
| GET, DELETE | `/api/documents/{id}` | Read/delete owned document |
| POST | `/api/documents/{id}/process` | Idempotently parse and validate |
| GET | `/api/documents/{id}/extraction` | Masked extraction and explanations |
| GET | `/api/dashboard/readiness` | Deterministic preparation indicator |

All tax-profile, document and dashboard endpoints require `Authorization: Bearer <access-token>`.

## MySQL schema

The initial migration creates seven InnoDB-compatible relational tables:

- `users`
- `refresh_tokens`
- `tax_profiles`
- `documents`
- `form16_extractions`
- `document_extracted_fields`
- `document_validation_results`

UUID strings are primary keys. Foreign keys use meaningful cascade behavior. Email, token hash, one-profile-per-user, one-extraction-per-document and one-field-name-per-document are unique. User/document, expiry, upload-time and validation lookup columns are indexed. Monetary columns are `DECIMAL(15,2)`; parser and validation metadata use MySQL JSON.

## Form 16 processing

The processor extracts text per page with PyMuPDF, scores multiple Form 16 markers, finds identity/year/money values near known labels, safely normalizes Indian-formatted currency, validates formats and year relationships, and saves evidence plus confidence. A second processing request replaces fields and validations within the same extraction instead of creating duplicates. Low-confidence values and validation warnings produce `needs_review`.

Supported fields include employee/employer identity, PAN/TAN, FY/AY, salary under section 17 components, gross salary, standard deduction, professional tax, income chargeable under salaries, Chapter VI-A/80C/80CCD(1B)/80D, taxable income, income tax, surcharge, cess, total tax and TDS. Layout variation means fields can remain unknown.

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

Coverage includes registration, duplicate email, wrong password, authenticated identity, refresh rotation, logout, tax profile CRUD, invalid file rejection, ownership, processing, idempotency, masking, currency normalization, detection, extraction, validation and readiness.

## Known limitations

- Scanned PDFs require future OCR and are marked `needs_review`.
- Form 16 layouts vary; more parser strategies and fixtures will be needed.
- PAN storage is isolated but application-level encryption-at-rest is not implemented yet.
- AIS, Form 26AS, reconciliation, multiple-employer aggregation and actual tax computation are not implemented.
- No LLM is used, and no ITR is generated or submitted.
- Readiness is only a preparation indicator.

## Roadmap

The recommended next milestone is authentication hardening and user-session operations in a deployment environment, followed by AIS/Form 26AS parsing and reconciliation. Later work can add versioned deterministic tax calculations and verified-knowledge explanations without allowing generated text to become authoritative financial arithmetic.

## Disclaimer

TaxMate AI is an educational and tax-preparation assistance tool. It does not replace professional tax, legal, or Chartered Accountant advice. Tax laws and filing requirements may change, and users should verify important information before filing.
