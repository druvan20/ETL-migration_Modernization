# Technical Specification - Retail Transaction Aggregation Pipeline

**Pipeline ID:** legacy_retail_txn_agg
**Spec Version:** v3
**Generated:** 2026-06-17 22:31 UTC by DocumentCodeAgent v0.3.1
**Source Analysis Report:** lar_2026_retail_txn_agg_v3
**Status:** Validated against legacy_analysis_report_v3.json

---

## 1. Pipeline Overview

The retail transaction aggregation pipeline consolidates point-of-sale (POS)
transaction data from 14 regional source systems, performs currency normalisation
and deduplication, enriches with customer loyalty attributes and rolling spend
metrics, and lands a monthly mart for downstream reporting.

**Runtime characteristics:**
- Frequency: nightly at 02:00 UTC
- Average runtime: 142 minutes (p99: 178 minutes)
- SLA: 240 minutes
- Avg volume: 2.4B rows/day | Peak: 4.1B rows/day (Black Friday/Cyber Monday)

---

## 2. Execution Order & Dependencies

| Order | Segment | Artifact | Depends On |
|---|---|---|---|
| 1 | seg_01_ssis_ingest | POS_Ingest.dtsx | - |
| 2 | seg_02_tsql_staging | sp_StageTransactions.sql | seg_01 |
| 3 | seg_03_python_enrich | enrich_customer_segments.py | seg_02 |
| 4 | seg_04_reporting_load | sp_LoadReportingMart.sql | seg_03 |

---

## 3. Schema Mappings

### 3.1 staging.raw_transactions (source -> staging)

| Source Column | Source Type | Target Column | Target Type | Transformation |
|---|---|---|---|---|
| TxnID | BIGINT | txn_id | BIGINT | Direct |
| CustID | VARCHAR(20) | customer_id | STRING | TRIM |
| Amt | DECIMAL(18,2) | amount | DECIMAL(18,2) | Direct |
| CurCode | CHAR(3) | currency_code | STRING | UPPER |
| TxnTS | DATETIME | txn_ts | TIMESTAMP | UTC normalisation |
| Status | VARCHAR(10) | status | STRING | Direct |

### 3.2 staging.clean_transactions (staging -> clean)

- All columns from raw_transactions
- Added: effective_amount DECIMAL(18,2) = amount * currency_rate
- Added: effective_amount_adjusted DECIMAL(18,2) (dynamic SQL - see 5.3)

### 3.3 staging.enriched_transactions (clean -> enriched)

- All columns from clean_transactions
- Added: loyalty_tier STRING (from customer_master join)
- Added: rolling_30d_spend DECIMAL(18,2) (window function - see 5.4)
- PII columns flowing through: customer_email, customer_phone

### 3.4 reporting.txn_mart_monthly (enriched -> mart)

- Partitioned by month(txn_ts) (partition strategy may need revision)
- MERGE on txn_id

---

## 4. Column-Level Lineage

POS.Amt -> raw.amount -> clean.effective_amount -> enriched.effective_amount -> mart.effective_amount
ref.currency_rates.rate -> clean.effective_amount
ref.customer_master.loyalty_tier -> enriched.loyalty_tier -> mart.loyalty_tier

---

## 5. Transformation Logic (Pseudocode)

### 5.1 seg_01 - POS Ingest (step_001)

FOREACH source IN [POS01..POS14]:
    SELECT * FROM source.dbo.Transactions
    WHERE txn_date >= DATEADD(day, -1, GETDATE())
    UNION ALL INTO staging.raw_transactions

Confidence: High | Source: POS_Ingest.dtsx#DataFlowTask_01

### 5.2 seg_02 - Clean + Currency Convert (step_002)

INSERT INTO staging.clean_transactions
SELECT DISTINCT
    txn_id, customer_id,
    amount * COALESCE(r.rate, r_prev.rate) AS effective_amount,
    currency_code, txn_ts, status
FROM staging.raw_transactions raw
LEFT JOIN ref.currency_rates r
    ON raw.currency_code = r.currency_code AND raw.txn_date = r.rate_date
LEFT JOIN ref.currency_rates r_prev
    ON raw.currency_code = r_prev.currency_code
    AND r_prev.rate_date = DATEADD(day, -1, raw.txn_date)
WHERE status != 'VOIDED' AND amount IS NOT NULL;

Confidence: High | Source: sp_StageTransactions.sql#L301-L380

### 5.3 seg_02 - Region-Specific Adjustment (step_003)

DECLARE @region_formula NVARCHAR(MAX) = (
    SELECT formula FROM ref.region_rules WHERE region = @region
);
EXEC('UPDATE staging.clean_transactions
      SET effective_amount_adjusted = ' + @region_formula +
      ' WHERE region = ''' + @region + '''');

Confidence: Low - formula varies by region; static analysis cannot enumerate all branches
Recommendation: SME review required before code generation
Source: sp_StageTransactions.sql#L340-L355

### 5.4 seg_03 - Customer Enrichment (step_004)

for idx, row in df.iterrows():
    cust = customer_master[customer_master.customer_id == row['customer_id']].iloc[0]
    row['loyalty_tier'] = cust['loyalty_tier']
    if row['loyalty_tier'] is None:
        continue
    row['rolling_30d_spend'] = df[
        (df.customer_id == row['customer_id']) &
        (df.txn_ts >= row['txn_ts'] - timedelta(days=30)) &
        (df.txn_ts <= row['txn_ts'])
    ]['amount'].sum()

Confidence: High (pattern detection) | Source: enrich_customer_segments.py#L42-L118
Anti-patterns flagged: row_by_row_iteration (High), silent_null_drop (High)
Target equivalent: PySpark window function - see Migration Notes 7

### 5.5 seg_04 - Reporting Mart Load (step_005)

MERGE INTO reporting.txn_mart_monthly tgt
USING staging.enriched_transactions src
ON tgt.txn_id = src.txn_id
WHEN MATCHED THEN UPDATE SET ...
WHEN NOT MATCHED THEN INSERT (...) VALUES (...);

Confidence: Medium | Source: sp_LoadReportingMart.sql#L501-L560
Note: Target uses monthly partitioning; reassess for target platform.

---

## 6. Error Handling Patterns

| Location | Pattern | Behaviour |
|---|---|---|
| SSIS DataFlow | Row redirect on error | Bad rows -> error.raw_transactions_errors |
| sp_StageTransactions | TRY/CATCH | Logged to audit.error_log; transaction rolled back |
| enrich_customer_segments.py | Try/except, broad | Errors logged to stdout; silent continuation |
| sp_LoadReportingMart | TRY/CATCH | Logged; partial commit possible |

---

## 7. Known Data Quality Issues

1. Silent null drop in Python enrichment (~0.4% volume loss; undocumented)
2. Dynamic SQL in region adjustment - coverage incomplete
3. PII unmasked through pipeline - customer_email, customer_phone
4. Monthly partition strategy on mart - may not suit columnar target
5. Currency rate fallback to previous-day rate - documented but not configurable

---

## 8. Confidence Summary

- High-confidence elements: 152 / 187 (81%)
- Medium-confidence: 22 / 187 (12%)
- Low-confidence: 13 / 187 (7%)
- Overall field-level coverage: 93% (>=90% threshold met)