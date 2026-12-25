# CLOUDGUARD — Security & Threat Model

## 1. Key Mitigations Summary
| ID | Risk | Severity | Control |
| :--- | :--- | :--- | :--- |
| SEC-01 | Cross-tenant data leakage (IDOR) | Critical | Repo `org_id` predicates + PostgreSQL RLS (`app.current_org_id`) under non-superuser role |
| SEC-02 | Cloud credential leak / Confused deputy | Critical | STS AssumeRole + random External ID; Fernet encryption for fallback secrets; redacted from responses/logs |
| SEC-03 | Accidental cloud modification | Critical | Strictly read-only IAM policy (`infra/aws/cloudguard-readonly-policy.json`); zero mutating boto3 calls |
| SEC-04 | JWT / session compromise / brute force | High | Argon2id password hashing, 15m in-memory JWT, rotating hashed HttpOnly refresh cookie w/ reuse revocation, Redis rate limiting |
| SEC-05 | Malicious CSV / formula injection | High | 25 MB limit, UTF-8/MIME check, chunked parser, strict schema validation; export neutralizes `=`, `+`, `-`, `@`, `\t`, `\r` |
| SEC-06 | PDF injection / SSRF | High | Pure-Python ReportLab rendering with strict string escaping and zero external URL fetching |
| SEC-07 | SQL injection / mass assignment | High | Parameterized SQLAlchemy 2.0 queries; allowlisted enums; Pydantic `extra="forbid"` |
| SEC-08 | Secret leakage in Git | High | `.env.example` only; `.gitignore` rules; CI secret checks; fail-fast config validation |
| SEC-09 | ML leakage / demo contamination | Medium | Chronological CV assertions + `is_demo` enforcement across queries & training |
| SEC-10 | Dependency / container risk | Medium | Non-root containers, pinned deps, `bandit`, `pip-audit`, `npm audit` in CI |

## 2. Generating Local Secrets (PowerShell)
Never commit `.env`. Generate strong local secrets with:
```powershell
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('CREDENTIALS_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```
*(Fallback before `cryptography` is installed: `python -c "import base64, secrets; print('CREDENTIALS_ENCRYPTION_KEY=' + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"`)*

## 3. Responsible Disclosure & Read-Only Guarantee
CLOUDGUARD is a FinOps analytics and recommendation tool. It will **never** automatically terminate, stop, resize, or delete cloud infrastructure.
