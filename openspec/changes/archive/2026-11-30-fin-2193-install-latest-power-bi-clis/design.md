## Context

FIN-2193 (PR #53) added `Install-ReportAuthoringCli` beside `Install-DesktopBridgeCli` in
`setup-team-plugins.ps1`. Both skip when the command already resolves, so existing installs go stale:
`powerbi-desktop` 0.1.2 vs npm latest 1.1.0, `powerbi-report-author` 0.1.4 vs 0.5.0 (observed on the reference
machine; the latter was refreshed manually during FIN-2193 verification). The skill already instructs
`npm install -g <pkg>@latest`.

## Architecture Diagram

```mermaid
---
config:
  look: handDrawn
  theme: neutral
---
flowchart TD
    A[setup-team-plugins.ps1] --> B{powerbi plugin targeted?}
    B -- no --> Z[skip CLI provisioning]
    B -- yes --> C[Install-ReportAuthoringCli]
    B -- yes --> D[Install-DesktopBridgeCli]
    C --> H[Install-NpmGlobalCli helper]
    D --> H
    H --> E{npm on PATH?}
    E -- no --> W[warn + manual npm command, continue]
    E -- yes --> I[npm install -g package@latest]
    I --> J{command resolves?}
    J -- yes --> K[report version]
    J -- no --> W
    I -. install failed .-> L{older install still resolves?}
    L -- yes --> M[warn: may be out of date, continue]
    L -- no --> W
```

## Decisions

1. **Always run `npm install -g <pkg>@latest`; do not pre-check versions.** npm is a no-op when already
   current, so this is idempotent and removes the need to parse versions or call `npm view`. Cost is one
   registry round-trip per package per setup run. Alternative considered: `npm view` then compare then
   install (rejected: more code, same network use).
2. **One shared helper, two thin wrappers.** FIN-2193 deferred refactoring; with both installers now needing
   identical new logic, duplicating the change would be worse. `Install-NpmGlobalCli -Package -Command
   -DisplayName` holds the logic; `Install-ReportAuthoringCli` and `Install-DesktopBridgeCli` keep their
   names and the existing call sites.
3. **Upgrade failure is distinguishable from missing.** After a failed install, if the command still
   resolves we warn "may be out of date" instead of "not installed", so a flaky network never looks like a
   missing tool.
4. **Major-version jumps are accepted.** The user chose "setup should install the latest". The bridge
   1.1.0 command set was checked against the skill's documented subcommands; flags were not exhaustively
   verified.
5. **Versioning.** Bump the `powerbi` plugin (0.5.1 -> 0.5.2) in `.claude-plugin/marketplace.json`. The skill
   file is unchanged, so no skill `metadata.version` bump.

## Risks / Trade-offs

- **Unpinned `@latest`**: a future breaking CLI release changes behavior on the next setup run with no
  review step. Revisit pinning if a break is observed.
- **Slower/less reliable setup** when the registry is slow or blocked; mitigated by non-fatal handling.
- **Supply chain**: unchanged from FIN-2193; still needs firm software-approval review (policy not
  identified).
- **FIN-2188** also bumps the `powerbi` version; a trivial conflict is expected at merge.

## Open Questions

- Should the skill itself check CLI freshness at session start, or is setup-time enough?
