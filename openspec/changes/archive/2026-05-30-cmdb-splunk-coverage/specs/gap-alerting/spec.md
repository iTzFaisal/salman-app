## ADDED Requirements

### Requirement: Start grace timer on gap detection
When an asset transitions to RED status (no coverage detected), the system SHALL start a 6-hour grace timer before sending an alert.

#### Scenario: Grace timer starts
- **WHEN** an asset's status changes to RED during a full reconciliation
- **THEN** the `grace_start` column is set to the current timestamp
- **THEN** no alert is sent yet

#### Scenario: Coverage restored during grace period
- **WHEN** a subsequent reconciliation finds the asset covered before the grace timer expires
- **THEN** the asset status is updated to GREEN
- **THEN** the `grace_start` column is cleared
- **THEN** no alert is sent

### Requirement: Send email alert when grace period expires
The system SHALL send an email alert for any asset whose grace timer has expired and whose status is still RED.

#### Scenario: Alert triggered
- **WHEN** the alert sweep runs and finds an asset with grace_start older than 6 hours and status RED
- **THEN** an email is sent with an HTML table listing all newly confirmed gaps
- **THEN** the `alert_sent` column is set to TRUE
- **THEN** an entry is added to the `alert_log` table

#### Scenario: No duplicate alerts
- **WHEN** an alert has already been sent for an asset (`alert_sent = TRUE`)
- **THEN** no additional email is sent for that asset during subsequent sweeps

### Requirement: Configurable alert recipients
The system SHALL allow configuration of email recipients via a configuration file or environment variables.

#### Scenario: Email configured
- **WHEN** the alert sweep triggers an email
- **THEN** the email is sent to all configured recipients
- **THEN** the email includes a subject line identifying the tool and gap count
