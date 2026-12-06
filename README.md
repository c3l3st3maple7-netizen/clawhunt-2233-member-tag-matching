# 【S5-INTEL-024】Tag-based member matching and relevance scoring

`match_members(item)` answers "which member companies should see this item, and why" for
the intelligence brief. The matching core is pure Python 3.11+ and needs no network and
no database; the optional persistence layer stores reviewer removals in PostgreSQL 16
through SQLAlchemy 2 + Alembic, as the platform stack requires. Ten fictional member
companies and five fictional items ship as fixtures.

## Quick start

```bash
python3 -m pytest -q                       # pure unit suite, no dependency to install
python3 -m app.matching.cli match --item I01
python3 -m app.matching.cli matrix         # all five items, member by member
python3 -m app.matching.report             # regenerate docs/scoring-table.md and docs/match-matrix.md
```

Full stack (PostgreSQL 16 store, lint, types):

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m ruff check .
python3 -m mypy app
DATABASE_URL=postgresql+psycopg://user:password@127.0.0.1:5432/dbname alembic upgrade head
TEST_DATABASE_URL=postgresql+psycopg://user:password@127.0.0.1:5432/dbname \
  python3 -m pytest -q                     # adds the PostgreSQL 16 tests
```

`data/expected_matches.json` is the hand-computed matrix: every company x item pair,
its score, its band and the reason it was excluded. `tests/test_hand_calculation.py`
re-derives all 50 pairs from the fixtures with its own implementation of the rules and
then checks both the table and the module against it, so the table cannot simply echo a
bug in the code. `docs/match-matrix.md` prints the points of every dimension next to the
total - that is the same arithmetic a reviewer redoes by hand.

## Scoring rule table

| Dimension | Points | Hit rule |
|---|---:|---|
| industry | 40 | any shared industry tag |
| qualification | 25 | member holds a required qualification |
| region | 20 | item region covers the member's region |
| company_size | 10 | member size is in the item's target sizes |
| policy_type | 5 | member subscribes to the policy type |
| **total** | **100** | |

Points are earned by a **hit** only, as the rule table states. A dimension the item does
not constrain (no industry tags, no required qualification, no size list, no policy type)
has nothing to hit and awards **0**, so an item reaches 100 only when it constrains all
five dimensions. Each dimension keeps its points and what matched (`dimensions` /
`matched_tags`), so the review screen explains a score without recomputing it. Tags are
compared after whitespace and case normalisation; the label kept in `matched_tags` is
the item's own spelling.

Bands: `score >= 85` → `high_relevance`, `score >= 60` → `suggested`. A member below 60 is
not a suggestion: it is counted as `below_threshold` and **not returned** in `matches`, so
the employee view only ever shows companies worth looking at. `MatchResult.suggested`
returns the returned matches (high_relevance is the stronger half of that band) and
`high_relevance` gives the narrower list. At most **30** companies are kept per item,
highest score first, ties broken by company id; the number that did not fit is reported
as `truncated` so the UI can say "30 of 34". A company repeated by a paged CRM read is
scored once (the last row wins) and the repeat count is reported as `duplicate_members`.

## Hard filters, in order

| # | Filter | Result |
|---:|---|---|
| 1 | company removed by a reviewer for this item | excluded `manual_exclusion` |
| 2 | `personalization_opt_out = true` | excluded `personalization_opt_out` |
| 3 | membership status not `active` | excluded `membership_not_active` |
| 4 | item at province/city/district level and the region does not cover the member | excluded `region_mismatch` |
| 5 | a required qualification the member does not hold | excluded `qualification_missing` |

The order matters and is asserted: an opted-out company is reported as `opt_out` even
when its region would also have excluded it, and a reviewer's removal outranks everything
else. Excluded companies come back with a human-readable `detail` (for a region
mismatch: `city 310100 does not cover member region 320102`), so the workbench can show
why a company is missing.

A membership status the ticket has never seen (`frozen`, `grace`, ...) fails closed as
`membership_not_active` and keeps the raw status in the detail rather than crashing the
whole run for every item.

## Regions

Administrative codes are six digits: province `310000`, city `310100`, district
`310105`. An item at province level covers every member whose code shares the first two
digits, a city item the first four, a district item exactly six. A national item
restricts nobody. A member address known only to city depth therefore matches a province
item but not a district item, and a malformed or empty code never matches a regional
item (it fails closed).

An item's code must describe its declared level: a province code ends `0000`, a city
code ends `00` but is not a province code, a district code does not end `00`. A
"city-level" item carrying district code `310105` would otherwise be read at city width
and silently cover the whole city, so `Item` rejects that combination on construction
instead of guessing the intended border.

## Re-tagging and reviewer removals

* A CRM re-tagging is just another `list_members()` call: `match_all(items, members)`
  re-scores everything from the new snapshot (`crm.StubCrmClient.update_tags` is the
  test stand-in for the CRM write). `match_all` is a read-only convenience: it returns a
  new result list and writes nothing, so it cannot overwrite a stored match.
* A company a reviewer removed is kept per item and is never added back by a later
  re-match - not after a tag change, not after a restart. Two stores implement the same
  `ExclusionStore` contract: `ManualExclusionStore` (atomic JSON file with an exclusive
  lock and re-read before write, for local runs) and `SqlExclusionStore` (PostgreSQL 16,
  transactions and a partial unique index). Removing the exclusion puts the company back.
* The PostgreSQL table `intel_match_manual_exclusion` is created by Alembic
  (`migrations/versions/0001_create_manual_exclusion.py`) and follows the unified
  business columns: UUID `id`, `org_id`, `site_id`, `created_at`, `created_by`,
  `updated_at`, `deleted_at`. A removal is a row; removing it again is a soft delete, so
  the audit trail keeps who removed what and when while the matcher only sees active
  rows. A partial unique index keeps one active removal per company per item per tenant.
  The connection string and tenant ids come only from the environment
  (`DATABASE_URL`, `ORG_ID`, `SITE_ID`).
* Results are for staff only. Nothing in this package notifies a member; the delivery
  side of the brief is another ticket.

## CRM join point (S2-CRM)

Production reads member tags from

```
GET {CRM_BASE_URL}/internal/v1/members/tags?org_id=…&site_id=…&updated_since=…
→ {"items": [{"company_id": …, "industry_tags": [...], "qualifications": [...],
              "region_code": "310105", "company_size": "small",
              "subscribed_policy_types": [...], "personalization_opt_out": false,
              "membership_status": "active", "manager_id": "…"}],
   "next_cursor": "…"}
```

`app/matching/crm.py::CrmClient` is that contract; `StubCrmClient` reads
`data/members.json` with identical field names. Connecting the real CRM means adding one
HTTP implementation of `list_members()`; the matcher and every test stay unchanged. No
HTTP client is imported in this package (a delivery-contract test enforces that).

The reader tolerates the shapes a CRM export actually carries - `"false"` as a string,
comma-joined tags, a missing display `name` (the company id is shown instead), a status
the ticket does not know - and refuses to guess where a decision would change: an
unreadable boolean or an unknown `company_size` names the company and field in a
`CrmRowError` instead of being coerced.

## Acceptance criteria → how each is checked

| # | Criterion | Test |
|---|---|---|
| 1 | 10 fictional companies x 5 fictional items, scores equal to hand computation | `tests/test_fixture_matrix.py::test_every_item_matches_the_hand_computed_table`, `tests/test_hand_calculation.py` (independent re-derivation of all 50 pairs) |
| 2 | a city-level policy does not match a member outside its region | `tests/test_region_rules.py::test_city_policy_excludes_a_member_in_another_city`, `…::test_region_containment` |
| 3 | `personalization_opt_out = true` never appears in results | `tests/test_opt_out.py::test_opt_out_member_is_absent_from_every_item` |
| 4 | a manually removed company is not added back | `tests/test_manual_exclusion.py::test_removed_company_stays_out_after_its_tags_change`, `tests/test_persistence_postgres.py::test_the_matcher_uses_the_store_and_keeps_a_removed_company_out` |

## Verification

* `docs/test-results.txt` - the exact commands and raw output of the lint, type, unit and
  PostgreSQL 16.4 runs, with the environment; `docs/postgres-16-verification.txt` is the
  raw PostgreSQL run (version, migration round trip, psql schema, suite).
* `.github/workflows/ci.yml` - lint/types/unit tests on Python 3.11 and 3.12, and a
  `pgvector/pgvector:pg16` job that runs the Alembic migration up/down, `alembic check`
  and the full suite (including the PostgreSQL store tests).
* `scripts/verify_postgres.sh` - the one command that reproduces the PostgreSQL part.

## Layout

```
app/matching/models.py        Member, Item (validated), Match, Excluded, MatchResult
app/matching/region.py        administrative prefix containment and code validation
app/matching/scoring.py       weights, per-dimension hits, bands
app/matching/matcher.py       filters, de-duplication, ordering, 30-row cap
app/matching/exclusions.py    ExclusionStore contract + atomic JSON store
app/matching/crm.py           CRM contract + file stub
app/matching/persistence/     SQLAlchemy 2 models + PostgreSQL exclusion store
app/matching/report.py        rule table and matrix documents
app/matching/cli.py           match / matrix from the shell
migrations/                   Alembic environment and the one revision
data/                         10 members, 5 items, hand-computed expected matrix
docs/                         generated scoring-table.md and match-matrix.md, test results
tests/                        unit suite + PostgreSQL 16 suite
```

## Scope notes

* Only fictional data is used; every company name and policy title is marked 虚构
  (fictional). No customer name appears anywhere in the delivery.
* The matcher is a library: the workbench API (FastAPI) that calls it, the review-screen
  UI and member-facing delivery belong to other tickets. `match_item(item, crm, store)`
  is the intended call.
* Amounts, files and notifications are outside this ticket; no monetary value is stored.
