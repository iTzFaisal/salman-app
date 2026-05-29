## ADDED Requirements

### Requirement: Fetch all CI classes from ServiceNow CMDB
The system SHALL fetch all CI classes from ServiceNow CMDB via its REST API on each full reconciliation cycle.

#### Scenario: Successful CMDB fetch
- **WHEN** the full reconciliation cycle runs
- **THEN** the system queries `/api/now/cmdb/instances` for all CI classes
- **THEN** the system stores each asset's IP, hostname, CI class, and CI name in the SQLite `assets` table

#### Scenario: CMDB API is unreachable
- **WHEN** the CMDB API returns a network error or non-200 status
- **THEN** the system logs the error and skips the current reconciliation cycle
- **THEN** the system does not modify existing asset state

### Requirement: Determine Splunk coverage for each asset
The system SHALL query Splunk to determine whether each CMDB asset has sent logs in the last 7 days.

#### Scenario: Coverage check by hostname
- **WHEN** checking coverage for an asset with hostname "web-prod-01"
- **THEN** the system executes `| tstats count where index=* by host | where host="web-prod-01"`
- **THEN** if the result count > 0, the asset status is set to GREEN

#### Scenario: Coverage fallback by IP
- **WHEN** the hostname query returns zero results
- **THEN** the system executes `| tstats count where index=* by host | where host="10.0.1.42"` using the asset's IP
- **THEN** if the result count > 0, the asset status is set to GREEN

#### Scenario: Forwarder heartbeat check
- **WHEN** both hostname and IP queries return zero results
- **THEN** the system queries `index=_internal source=*metrics.log group=tcpin_connections host="hostname"`
- **THEN** if a heartbeat is found, the asset status is set to YELLOW

#### Scenario: No coverage detected
- **WHEN** hostname, IP, and forwarder heartbeat queries all return zero results
- **THEN** the asset status is set to RED

### Requirement: Persist coverage state to SQLite
The system SHALL update the SQLite database with each asset's coverage status after every reconciliation cycle.

#### Scenario: Asset status update
- **WHEN** a reconciliation cycle completes
- **THEN** the `last_seen_splunk` column is updated for assets found in Splunk
- **THEN** the `status` column is updated to match the coverage check result

#### Scenario: New asset detected
- **WHEN** a reconciliation cycle finds an asset in CMDB that is not in the SQLite database
- **THEN** a new row is created in the `assets` table
- **THEN** the `first_seen` column is set to the current timestamp
