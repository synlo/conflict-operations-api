# Community roadmap

**On the main branch** · [Arma Reforger field notes](native-testing.md) and [an offline patrol exercise](../examples/patrol_trace.py) cover AI activation, including a case the original tracker missed.

**Next checks** · Follow each early deferral until the same patrol spawns, identify which mounted weapon sends the firing event, and compare matched server workloads. Track authenticated staff actions separately from panel diagnostics.

**0.5.2** · [Connect Discord to a game account and measure returns after disconnects](../releases/2.5.28.md).

**0.5.1** · [Match server FPS by workload and try the game code](../game/everon/README.md).

**0.5.0** · [Compare connection quality by city](network.md).

**0.4.0** · [Recover missed updates](synchronization.md), inspect service freshness and verify repository identity. [Practice on disposable data](operations.md#try-recovery-offline).

**Good first contributions** · Add a synthetic log example, document an installation issue or add a failing test for a missed update. Include the platform, steps and expected result. Remove player identifiers and credentials.

**Available** · Local incident memory, log summaries, server preflight and public activity integration. Version 0.3.0 adds an offline readiness check, private aggregate reporting, and signed identity tests. Version 0.2.0 introduced manifest checks, incident comparison, evidence-bound review plans and package verification. [Try the samples](field-guide.md).

**In qualification** · Authenticated player linking, immediate staff revocation, expiry during an outage and private supporter reconciliation.

**After qualification** · Deployment adapters and operator examples based on redacted fixtures. Each release will document the tests performed and any missing platform coverage.
