USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;

CREATE OR REPLACE TASK PRODUCT.TASK_AGGREGATE_ANALYTICS
    WAREHOUSE = DE_AGENT_WH
    AFTER PRODUCT.TASK_LOAD_PRODUCT_CURRENT
    COMMENT = 'Aggregates claims metrics for analytics and reporting'
AS
BEGIN
    TRUNCATE TABLE PRODUCT.CLAIMS_ANALYTICS;
    INSERT INTO PRODUCT.CLAIMS_ANALYTICS (
        claim_status, claim_category, customer_segment, adjuster_region,
        total_claims, open_claims, closed_claims, pending_claims, reopened_claims,
        total_incurred, total_paid, total_outstanding, avg_reserve, max_claim_amount, min_claim_amount,
        claims_with_fraud_flag, claims_with_litigation, claims_with_subrogation, high_severity_claims,
        avg_days_to_close, avg_days_to_first_contact, claims_breaching_sla, avg_complexity_score,
        report_month, report_quarter, report_year, created_timestamp, last_refreshed_timestamp
    )
    SELECT
        p.normalized_status AS claim_status, p.claim_category, p.customer_segment, adj.region AS adjuster_region,
        COUNT(*) AS total_claims,
        SUM(CASE WHEN p.normalized_status = 'OPEN' THEN 1 ELSE 0 END) AS open_claims,
        SUM(CASE WHEN p.normalized_status IN ('CLOSED_PAID', 'CLOSED_DENIED') THEN 1 ELSE 0 END) AS closed_claims,
        SUM(CASE WHEN p.normalized_status = 'PENDING' THEN 1 ELSE 0 END) AS pending_claims,
        SUM(CASE WHEN p.normalized_status = 'REOPENED' THEN 1 ELSE 0 END) AS reopened_claims,
        SUM(p.total_incurred) AS total_incurred,
        SUM(p.paid_to_date) AS total_paid,
        SUM(p.outstanding_amount) AS total_outstanding,
        AVG(p.current_reserve) AS avg_reserve,
        MAX(p.total_incurred) AS max_claim_amount,
        MIN(p.total_incurred) AS min_claim_amount,
        SUM(CASE WHEN p.fraud_flag = TRUE THEN 1 ELSE 0 END) AS claims_with_fraud_flag,
        SUM(CASE WHEN p.litigation_flag = TRUE THEN 1 ELSE 0 END) AS claims_with_litigation,
        0 AS claims_with_subrogation,
        SUM(CASE WHEN p.severity_level IN ('High', 'Critical') THEN 1 ELSE 0 END) AS high_severity_claims,
        AVG(CASE WHEN p.normalized_status IN ('CLOSED_PAID', 'CLOSED_DENIED') THEN p.days_open ELSE NULL END) AS avg_days_to_close,
        NULL AS avg_days_to_first_contact,
        SUM(CASE WHEN p.sla_breach_flag = TRUE THEN 1 ELSE 0 END) AS claims_breaching_sla,
        AVG(p.complexity_score) AS avg_complexity_score,
        DATE_TRUNC('MONTH', CURRENT_DATE()) AS report_month,
        CONCAT(YEAR(CURRENT_DATE()), '-Q', QUARTER(CURRENT_DATE())) AS report_quarter,
        YEAR(CURRENT_DATE()) AS report_year,
        CURRENT_TIMESTAMP() AS created_timestamp,
        CURRENT_TIMESTAMP() AS last_refreshed_timestamp
    FROM PRODUCT.CLAIMS_CURRENT_STATE p
    LEFT JOIN REF.ADJUSTERS adj ON p.adjuster_id = adj.adjuster_id
    GROUP BY p.normalized_status, p.claim_category, p.customer_segment, adj.region;
    RETURN 'Analytics aggregation completed';
END;

-- Verification
SHOW TASKS IN DATABASE DE_AGENT_DEMO;

SELECT 'All tasks created successfully' AS STATUS;
