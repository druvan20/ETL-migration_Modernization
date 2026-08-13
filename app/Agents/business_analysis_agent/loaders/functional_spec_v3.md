# Functional Specification - Retail Transaction Aggregation Pipeline

**Pipeline ID:** legacy_retail_txn_agg
**Spec Version:** v3
**Generated:** 2026-06-17 22:33 UTC by DocumentCodeAgent v0.3.1
**Audience:** Business Analysts, Product Owners, Finance Stakeholders
**Status:** Draft - pending SME validation on flagged rules

---

## 1. Business Purpose

This pipeline produces the authoritative daily snapshot of retail transactions
for finance reporting, customer analytics, and loyalty program operations. It
consolidates sales activity from all 14 regional point-of-sale (POS) systems
into a single, currency-normalised dataset enriched with customer loyalty
context.

**Primary consumers:**
- Finance Close Team (daily revenue reconciliation)
- Customer Analytics (loyalty tier performance, churn signals)
- Marketing Ops (campaign attribution, segment activation)
- Audit & Compliance (transaction-level traceability)

**Business value:** Single source of truth for ~2.4B daily transactions across
14 regions, enabling T+1 financial close and same-day loyalty tier updates.

---

## 2. Stakeholders

| Role | Name / Team | Responsibility |
|---|---|---|
| Business Owner | Finance Operations Lead | Sign-off on revenue figures |
| Data Steward | Customer Data Office | Loyalty data quality |
| Technical Owner | Retail Data Engineering | Pipeline operation |
| Compliance Lead | Privacy Office | PII handling, GDPR/CCPA |
| Downstream Consumer | BI & Analytics Team | Mart consumption |

---

## 3. Business Rules

### BR-001: Voided Transaction Exclusion
Transactions with status = 'VOIDED' must be excluded from all downstream
aggregations, including revenue, loyalty spend, and customer activity metrics.

- **Source:** sp_StageTransactions.sql line 312
- **Confidence:** High
- **Rationale:** Voided transactions represent cancelled sales; including them
  would overstate revenue.

### BR-002: Currency Conversion Policy
All transactions must be converted to USD using the daily exchange rate. If
the same-day rate is unavailable, the previous business day's rate is used
as a fallback.

- **Source:** sp_StageTransactions.sql lines 325-334
- **Confidence:** Medium
- **Open question:** Should fallback be configurable per region or per currency?
- **Stakeholder:** Finance Operations Lead

### BR-003: Loyalty Tier Requirement (FLAGGED)
Customers without an assigned loyalty tier are dropped from the enriched
output. This behaviour is undocumented in business requirements but present
in the legacy code.

- **Source:** enrich_customer_segments.py line 78
- **Confidence:** High (pattern detection); business intent unclear
- **Flagged for review:** Yes
- **Impact:** ~0.4% of daily volume (~9.6M rows) excluded silently
- **Action needed:** Business decision required - is this intentional or a bug?
- **Stakeholder:** Customer Data Office + Finance Operations

### BR-004: Rolling Spend Window
The rolling 30-day customer spend metric uses calendar days (not transaction
count) as the window basis. The window is inclusive of the current transaction.

- **Source:** enrich_customer_segments.py lines 89-97
- **Confidence:** Medium
- **Open question:** Should partial-month windows (new customers) be handled
  differently?

### BR-005: PII Handling (FLAGGED)
Customer email and phone number flow through the pipeline unmasked into the
reporting mart.

- **Source:** ref.customer_master schema
- **Confidence:** High
- **Flagged for review:** Yes
- **Compliance impact:** Potential GDPR/CCPA exposure
- **Action needed:** Confirm masking/access-control requirements with Privacy
  Office before migration.
- **Stakeholder:** Compliance Lead

---

## 4. Key Performance Indicators (KPIs)

| KPI | Definition | Consumed By |
|---|---|---|
| Daily Net Revenue | SUM(effective_amount) WHERE status != 'VOIDED' | Finance |
| Active Customer Count | DISTINCT customer_id with txn in last 24h | Marketing |
| Loyalty Tier Distribution | COUNT(*) GROUP BY loyalty_tier | Customer Analytics |
| Rolling 30d Avg Spend | AVG(rolling_30d_spend) per loyalty_tier | Customer Analytics |
| Refund Rate | COUNT(VOIDED) / COUNT(*) by region | Finance + Ops |

---

## 5. SLAs & Operational Requirements

| Requirement | Target | Current Performance |
|---|---|---|
| Pipeline completion time | by 06:00 UTC | 04:22 UTC avg (p99: 04:58) |
| Data freshness | T+1 (yesterday's data) | T+1 achieved |
| Availability | 99.5% monthly | 99.7% (last 12 months) |
| Backfill capability | Last 24 months | Currently 18 months retained |
| Recovery time objective | 4 hours | 6 hours observed (last incident) |

---

## 6. Data Quality Expectations

| Dimension | Expectation | Current State |
|---|---|---|
| Completeness | 100% of non-voided transactions land in mart | ~99.6% (BR-003 gap) |
| Accuracy | Currency conversion within 0.01 of authoritative rate | Met |
| Timeliness | Available by 06:00 UTC daily | Met |
| Consistency | txn_id unique across mart | Met (MERGE upsert) |
| Lineage | Every column traceable to source | Met for 93% of fields |

---

## 7. Compliance & Regulatory Context

- **GDPR:** European POS data (POS09-POS14) contains EU resident records;
  requires lawful basis documentation and right-to-erasure capability.
- **CCPA:** California POS data (POS01-POS03) subject to consumer opt-out.
- **PCI-DSS:** Pipeline does not handle card numbers (tokenised upstream).
- **SOX:** Revenue figures feed financial statements; audit trail required.

**Open compliance items:**
1. BR-005 PII handling - requires Privacy Office sign-off
2. Right-to-erasure propagation from mart not currently implemented
3. Audit trail for dynamic SQL adjustments (step_003) incomplete

---

## 8. Open Questions for Business Review

| ID | Question | Owner | Blocking |
|---|---|---|---|
| Q1 | Is BR-003 (loyalty tier drop) intentional? | Customer Data Office | Migration design |
| Q2 | What is required PII masking policy? | Compliance Lead | Architecture design |
| Q3 | Should backfill horizon be 24 or 36 months? | Finance Operations | Sizing decision |
| Q4 | Are region-specific formulas (step_003) still all in use? | Finance + Regional Ops | Refactor scope |
| Q5 | Is monthly partitioning a hard requirement downstream? | BI & Analytics | Architecture design |

---

## 9. Success Criteria for Migration

The migrated pipeline will be considered successful when:

1. All five business rules (BR-001 through BR-005) are explicitly implemented
   with documented behaviour (no silent drops).
2. Daily revenue figures reconcile with legacy within 0.01% for 30 consecutive
   days during parallel run.
3. SLA is met or improved (target: 06:00 UTC completion).
4. PII handling complies with Privacy Office sign-off.
5. All flagged business rules have documented business decisions.
6. Lineage coverage reaches 95%+ (current 93%).

---

## 10. Confidence Summary

- Business rules with High confidence: 3 / 5 (60%)
- Business rules flagged for review: 2 / 5 (40%)
- Open questions requiring business input: 5
- Compliance items pending: 3
