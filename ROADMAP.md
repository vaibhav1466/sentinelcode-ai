# Roadmap

1. Add tested backup and restore, versioned schema upgrades, authorization expiry and paginated audit export. Gate on recovery after interruption and preservation of version 1 records.
2. Add documented requirement revisions and links to approved test receipts. Invalidate stale approvals on policy revision. Gate on isolation and stale-record tests.
3. Add parser-versioned module inventory and cache reuse. Verify against representative language fixtures before claiming coverage.
4. Evaluate a public-document summarizer with schema validation, no tools and no repository content. Keep interpretations separate from official reference editions.
5. Evaluate authenticated aggregate reporting, approved change records and CI consumption of signed human decisions. Require a deployment review and restore exercises before wider release.

The v2 migration and first structural inventory are implemented. Next measure cache overhead, test more grammar constructs, isolate native parsing and paginate graph export. Backup and restore automation remains outstanding.

## After 0.3.0

The first recovery workflow, migration and Linux parser boundary now have tests. Before wider use, add workload-wide deadlines, page large exports, exercise crash recovery on production-sized synthetic stores, document key retention, and independently review access control and backup confidentiality. Extend the human evidence register with signed review receipts and expiry policy.
