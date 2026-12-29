# PII Relay build list

The agent should be able to update units from 5,000 to 5,500 without learning the customer's name.

## 1. Local round trip in Blood

- [x] Accept a JSON table and explicit field policy. Reject undeclared fields.
- [x] Replace sensitive values with consistent references. Keep the lookup table in memory.
- [x] Give the agent only the protected view. Accept numeric patches by row reference.
- [x] Validate the entire patch before writing a restored document. Reject identity edits and unknown references.
- [x] Test repeated identities, duplicates, malformed input, and a complete update.

## 2. Detection and document support

- [x] Detect emails, phones and identifiers locally. Measure misses on synthetic fixtures.
- [x] Add local name detection, ambiguous-match review and an option for realistic aliases.
- [x] Support free text and CSV with reversible spans and spreadsheet-safe export.
- [x] Preserve DOCX formatting and XLSX formulas in round-trip tests.

## 3. Agent integrations

- [x] Expose protected reads and validated patches over MCP with scoped permissions.
- [x] Add SDK bindings and per-task isolation. Prevent raw data from entering logs and errors.
- [x] Add encrypted expiring storage for sessions that must survive restarts.
- [x] Review threat model, indirect identifiers, access controls and adversarial inputs before production use.

## Verification and limits

The checks above refer to the prototype and its synthetic fixtures. See [the threat model](SECURITY.md) for boundaries and known misses. PDF support covers selectable text and simple single-span line replacements. The MCP integration stages proposals for local review. No model provider is required to run the tests.

## Before production

- [ ] Test multilingual names, entity disambiguation and indirect identifiers on representative, consented samples.
- [ ] Isolate untrusted file parsing and impose OS-level resource budgets.
- [ ] Expand visual regression tests for complex Office and PDF layouts and add OCR review.
- [ ] Obtain independent security review and test key lifecycle, deletion and deployment controls.
