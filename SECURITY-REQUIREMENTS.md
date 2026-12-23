# Acceptance controls

- SR1 Require explicit registration and check directory identity on each index.
- SR2 Fail closed on unsupported input, resource limits and incomplete reads.
- SR3 Store metadata only. Never log file bodies or untrusted exceptions.
- SR4 Bind each decision to an existing project requirement and snapshot. Never infer a decision.
- SR5 Persist mutations and audit events atomically. Refuse unknown schema versions.
- SR6 Keep state outside registered trees. Never invoke repository instructions.
