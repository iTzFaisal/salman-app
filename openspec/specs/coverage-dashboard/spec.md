## ADDED Requirements

### Requirement: Display overall coverage percentage
The dashboard SHALL display a coverage summary at the top of the page showing the percentage of assets in each status.

#### Scenario: Dashboard loads
- **WHEN** a user navigates to the dashboard root URL
- **THEN** the page shows counts and percentages for GREEN, YELLOW, RED, and GRAY assets
- **THEN** the total asset count is displayed

### Requirement: Display per-asset status table
The dashboard SHALL display a sortable, filterable table of all assets with their coverage status.

#### Scenario: Table renders
- **WHEN** the dashboard loads
- **THEN** the table includes columns: IP, Hostname, CI Class, CI Name, Status, and Last Seen
- **THEN** each row is color-coded by status (green/yellow/red/gray)

#### Scenario: Filter by status
- **WHEN** a user selects a status filter (e.g., "RED")
- **THEN** the table shows only assets matching that status

#### Scenario: Filter by CI class
- **WHEN** a user selects a CI class filter (e.g., "cmdb_ci_server")
- **THEN** the table shows only assets matching that CI class

### Requirement: Display alert history
The dashboard SHALL show a history of past coverage gap alerts.

#### Scenario: Alert log visible
- **WHEN** a user navigates to the alert history section
- **THEN** the page shows a table of past alerts with IP, hostname, triggered timestamp, and resolved timestamp
