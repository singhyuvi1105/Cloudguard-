# Sample Billing Data Fixtures

> **Disclaimer:** All files in this folder contain **100% synthetic data** created solely for development, testing, and demonstration of CLOUDGUARD's CSV ingestion pipeline. They do not represent any real cloud account or customer.

- `cloudguard_demo_aws_cur.csv` — Valid small canonical fixture matching CLOUDGUARD's import schema (includes AWS, Azure, and GCP rows, team/project tags, and normal vs. spike records).
- `invalid_test_cases.csv` — Negative test fixture containing missing dates, malformed costs, negative unexpected charges, and formula-injection strings (`=CMD|...`) used to verify Phase 6 CSV validation and formula escaping.
