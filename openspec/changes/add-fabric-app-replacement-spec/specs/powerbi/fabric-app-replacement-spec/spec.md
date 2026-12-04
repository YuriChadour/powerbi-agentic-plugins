## Purpose

Defines how a Fabric app that replaces an existing Power BI report is specified before it is built: the delivery target, parity-source discovery, required behavioural sections, real-query acceptance values, and the handoff boundary to the app project's own skills.

## ADDED Requirements

### Requirement: Brief declares the delivery target

The planning brief SHALL carry a `delivery_target` front-matter field with value `pbir` or `fabric-app`. When the request is to replace an existing report with an app, the brief SHALL also record `replaces` (the report name and workspace, or `none`).

#### Scenario: Replacement app is planned
- **WHEN** a user asks for a Fabric app that replaces a Power BI report
- **THEN** the brief SHALL record `delivery_target: fabric-app` and the `replaces` report

#### Scenario: Delivery target is missing
- **WHEN** the architect receives a brief without `delivery_target`
- **THEN** the architect SHALL treat it as `pbir` <!-- FILL: or ask? -->

### Requirement: Architect reads the parity source

For `delivery_target: fabric-app` with a `replaces` report, the architect SHALL read the report's pages, visuals, slicers and visual-interaction settings, and the semantic model's measures, parameter tables and relationships, before writing requirements. The architect SHALL NOT reconstruct behaviour from screenshots when the report definition is readable.

#### Scenario: Report definition is readable
- **WHEN** the replaced report exists and its definition can be read
- **THEN** the spec SHALL cite it as the parity source and derive the interaction matrix from Power BI's default cross-highlight plus the report's stored overrides

#### Scenario: Report does not exist or cannot be read
- **WHEN** the replaced report is absent, inaccessible or PBIR-Legacy
- **THEN** the spec SHALL record the gap and fill the interaction matrix from user-confirmed answers

### Requirement: Spec contains an interaction matrix

A `fabric-app` spec SHALL include an interaction matrix that lists, for every source visual and target visual pair, `filter`, `highlight` or `none`. It SHALL state the semantics of synthetic members (for example "Others"), both when they are selected and when another selection filters them.

#### Scenario: Page has two or more data visuals
- **WHEN** the app page contains two or more semantic-model visuals
- **THEN** the matrix SHALL cover every ordered pair, and each entry SHALL have an acceptance scenario

#### Scenario: Synthetic member is selectable
- **WHEN** a visual shows a synthetic member such as "Others"
- **THEN** the spec SHALL define what selecting it filters and what totals show under a filter

### Requirement: Spec defines parameter behaviour

A `fabric-app` spec SHALL list each parameter or slicer with its range taken from the model, the visuals it drives, and its matching rule. For generated decimal series, the matching rule SHALL use rounding rather than equality.

#### Scenario: Parameter table is a generated series
- **WHEN** a parameter table is built with `GENERATESERIES` over decimals
- **THEN** the spec SHALL state its actual stored range and require a rounded match

### Requirement: Spec includes a model measure inventory with quirks

A `fabric-app` spec SHALL list every measure the app uses with its definition source, and SHALL flag `SELECTEDVALUE` defaults, `ALLSELECTED`/`ISINSCOPE` dependence, blanks outside a visual context, bidirectional relationships and synthetic tables.

#### Scenario: Measure depends on visual context
- **WHEN** a measure returns blanks in a flat DAX query
- **THEN** the spec SHALL record the quirk and the chosen workaround (fix it in the model, or compute it in the app)

### Requirement: Acceptance values come from real queries

The architect SHALL run the app's queries against the model at three or more parameter values, including the minimum, a middle value and the maximum, and SHALL record the results as acceptance values. If the results do not change across values, the architect SHALL stop and record a defect instead of accepting them.

#### Scenario: Results differ across parameter values
- **WHEN** queries at the chosen values return different results
- **THEN** the spec SHALL record them as acceptance values for the implementer

#### Scenario: Results are identical across parameter values
- **WHEN** queries at different values return identical results
- **THEN** the architect SHALL flag the parameter as not applied and SHALL NOT mark the spec ready

### Requirement: Spec states what, the app project owns how

A `fabric-app` spec SHALL describe behaviour and acceptance only. It MAY name the app project's skills as the owners of implementation, and it SHALL NOT restate Rayfin SDK, CLI or template APIs. This plugin SHALL NOT bundle Rayfin skills.

#### Scenario: Implementation detail is needed
- **WHEN** a task needs a Rayfin API or pattern
- **THEN** the task SHALL reference the app project's skill by name and defer to it

### Requirement: Interactions are verified in a browser

A `fabric-app` spec SHALL require each interaction scenario to be verified by scripted clicks in a browser, with the resulting state checked against the acceptance values. Screenshots alone SHALL NOT satisfy an interaction scenario.

#### Scenario: Implementer reports completion
- **WHEN** the implementer reports a `fabric-app` task complete
- **THEN** the execution summary SHALL list each interaction scenario with its scripted-click result

<!-- FILL: add a requirement for the implementer choice (option a or b) once decided. -->
