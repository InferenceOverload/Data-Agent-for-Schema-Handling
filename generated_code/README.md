# Generated Code for CR-2024-001

## New Columns Added
- telematics_data (VARIANT) - JSON data from vehicle telematics
- prior_claims_count (NUMBER) - Count of previous claims
- assigned_investigator_id (VARCHAR) - FK to investigators table

## Files
- ddl/alter_tables.sql - ALTER TABLE statements for all tables
- procedures/ - Modified stored procedures (TBD)
- tasks/ - Modified tasks (TBD)

## Execution Order
1. Run ALTER TABLE statements
2. Deploy modified procedure
3. Deploy modified tasks
4. Run integration tests
