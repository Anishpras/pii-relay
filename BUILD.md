# PII Relay build list

The agent should be able to update units from 5,000 to 5,500 without learning the customer's name.

## 1. Local round trip in Blood

- [ ] Accept a JSON table and explicit field policy. Reject undeclared fields.
- [ ] Replace sensitive values with consistent references. Keep the lookup table in memory.
- [ ] Give the agent only the protected view. Accept numeric patches by row reference.
- [ ] Validate the entire patch before writing a restored document. Reject identity edits and unknown references.
- [ ] Test repeated identities, duplicates, malformed input, and a complete update.

## 2. Detection and document support

- [ ] Detect emails, phones and identifiers locally. Measure misses on synthetic fixtures.
- [ ] Add local name detection, ambiguous-match review and an option for realistic aliases.
- [ ] Support free text and CSV with reversible spans and spreadsheet-safe export.
- [ ] Preserve DOCX formatting and XLSX formulas in round-trip tests.

## 3. Agent integrations

- [ ] Expose protected reads and validated patches over MCP with scoped permissions.
- [ ] Add SDK bindings and per-task isolation. Prevent raw data from entering logs and errors.
- [ ] Add encrypted expiring storage for sessions that must survive restarts.
- [ ] Review threat model, indirect identifiers, access controls and adversarial inputs before production use.
