## Purpose

Defines how skill and plugin versions are recorded in this repository and how an operator checks which version each local install (Codex, Copilot, Claude Code) holds, so a stale install can be identified without reading file contents by hand.

## ADDED Requirements

### Requirement: Skill version field
Every non-vendored skill `SKILL.md` under `plugins/<plugin>/skills/<skill>/` SHALL declare `metadata.version` in its frontmatter using semantic versioning (`MAJOR.MINOR.PATCH`). Skills in plugins marked vendored SHALL be exempt.

#### Scenario: Skill has a version
- **WHEN** a non-vendored skill's `SKILL.md` is read
- **THEN** its frontmatter contains `metadata:` with a `version:` value in `MAJOR.MINOR.PATCH` form

#### Scenario: Vendored plugin is exempt
- **WHEN** the skill belongs to the vendored `skill-creator` plugin
- **THEN** the skill is not required to declare `metadata.version` and its files are not modified to add one

### Requirement: Skill version bump on change
A skill's `metadata.version` SHALL be bumped in the same change that adds the skill or modifies its content.

#### Scenario: Skill content changed
- **WHEN** a change modifies the body or frontmatter of an existing skill
- **THEN** that change also increases the skill's `metadata.version`

#### Scenario: New skill added
- **WHEN** a change adds a new skill
- **THEN** the skill is created with a `metadata.version` value

### Requirement: Plugin version bump and consistency
When a change adds or modifies a skill in a plugin, the owning plugin's version SHALL be bumped in the same change. The version in `plugins/<plugin>/.claude-plugin/plugin.json` and the `version` of that plugin's entry in `.claude-plugin/marketplace.json` SHALL be equal.

#### Scenario: Plugin version bumped with a skill change
- **WHEN** a change modifies any skill in `plugins/<plugin>/`
- **THEN** the plugin's `plugin.json` version and its `marketplace.json` entry version are both increased to the same new value

#### Scenario: Mismatched plugin versions
- **WHEN** the `plugin.json` version and the `marketplace.json` version of a non-vendored plugin differ
- **THEN** the change is non-conformant until the two values are equal

### Requirement: Read-only version listing
The repository SHALL provide `scripts/list-skill-versions.ps1`, which reports skill and plugin versions without modifying the repository or any install location.

#### Scenario: Listing is read-only
- **WHEN** the script runs
- **THEN** it reads repository files and install locations and writes no files

#### Scenario: Install status reported
- **WHEN** the script runs and a skill's repository version differs from an installed copy's version, or has no version
- **THEN** the skill's status is reported as `STALE`

#### Scenario: Skill not yet installed
- **WHEN** a repository skill is present in no install target
- **THEN** its status is reported as `NOT INSTALLED`

#### Scenario: Unversioned skill
- **WHEN** a repository skill has no `metadata.version`
- **THEN** its status is reported as `UNVERSIONED`

### Requirement: Legacy Codex-only copies are reported and kept
Skills installed for Codex that are not present in the repository SHALL be listed under the `powerbi (legacy)` label and SHALL NOT be removed by the script or by this change.

#### Scenario: Codex-only skill present
- **WHEN** an installed Codex skill has no counterpart in the repository
- **THEN** the script lists it under `powerbi (legacy)` with its installed version

#### Scenario: System folders ignored
- **WHEN** the Codex skills directory contains a folder whose name begins with `.`
- **THEN** the script does not list it as a skill

### Requirement: Scope limited to this repository's marketplace
The listing SHALL cover only the `powerbi-agentic-plugins` marketplace. Other marketplaces installed on the machine SHALL NOT be reported, modified, or removed by this capability.

#### Scenario: Other marketplace installed
- **WHEN** another marketplace (for example `fabric-collection`) is installed in Copilot
- **THEN** the listing omits it and the capability leaves it unchanged
