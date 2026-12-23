# Product requirements

An authorized maintainer on Linux needs a reproducible file inventory, changes since the last observation and a record of human decisions against documented requirements. An auditor needs the original snapshot identity and decision history after later changes. A CI consumer needs structured output, explicit errors and no implied security verdict.

Acceptance requires refusal without authorization, no source writes or source bodies stored, no implicit script execution, rollback on incomplete traversal, accurate deltas and no carry-over of approvals to later snapshots. The operator maintains the actual requirements and supporting evidence outside the store. Automated vulnerability discovery and attack workflows are excluded.
