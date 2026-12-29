# Threat model and prototype review

Use synthetic data while evaluating this project. It is a pseudonymization prototype. It offers no guarantee of anonymity or regulatory compliance.

## Trust boundary

A trusted local operator owns the source, Python process, Blood executable, key file, vault, local preview, proposal and export. The external model may receive only the approved view and sanitized instructions. Never give it local file or shell tools, unrestricted host access, screenshots, the key, or local CLI streams. The internal Blood document protocol returns raw restored text to its trusted parent. It must never be attached directly to a model.

Run one stdio process per task, under a trusted host in a private directory. Paths are host configuration. The model can read the complete approved view, including amounts, ordering and coordinates. Write scope limits proposals only. No tool accepts paths or exposes an export. There is no network listener, user authentication or tenant management. A malicious local administrator or compromised host is out of scope.

## Detection and release

On the 15 standalone synthetic strings in tests/test_relay.py, rules found 3/6 names, 3/3 emails, 3/3 phone numbers and 3/3 identifiers. Madonna, 李明 and lowercase alex reed were missed. All three were masked with explicit local terms. This fixture is a regression check, not a population estimate. Capitalized phrases and long numerical values can be false positives. Names split over blocks, Unicode variants, addresses, account data and secrets can leak. An alias can coincidentally be a real person's name. Equal references reveal repetition and independent fields can identify a person in combination.

Inspect every block before approving. Abort and rerun with additional terms or withhold the document if uncertain. The SDK caller must enforce the same review. Treat text as untrusted, including embedded prompt instructions and invisible characters. Never paste private content into the model to explain an edit.

## Controls and residual risks

- Blood checks token count, identity and ordering per block, duplicate edits and bounds. It cannot detect a semantic change that misattributes an amount, a newly invented identity or malicious prose. Review the proposed text locally. Do not automate export for untrusted responses.
- The host verifies the random task identifier, allowed indices and expiry. Files are created exclusively with mode 0600 on POSIX. Use separate private directories and key files per trust domain. Keep keys outside the agent workspace. Losing the key makes the vault inaccessible. Anyone with the key and files can decrypt them.
- [Fernet](https://cryptography.io/en/latest/fernet/) authenticates and encrypts vaults and proposals. Creation time and size are visible. The application checks local wall time and enforces a maximum 24-hour session. Expiry blocks normal access. It does not delete files or revoke already released text. Remove retained files and keys according to your policy. Memory, terminal history, crash dumps and host backups are outside this control.
- The CLI and MCP tools return generic failures. Avoid capturing stdout, stderr and exception locals. Local previews may include missed data. Third-party parsers and host diagnostics can produce warnings.
- Use trusted documents only. Hidden sheets and rows may contribute visible blocks. Files can contain external links, formulas, comments, metadata, embedded objects or other active content. Export is a private restored copy, never a sanitized file to share. CSV quoting and apostrophe prefixes reduce formula injection risk, with spreadsheet-dependent behavior. Existing workbook formulas may act on edits.
- Office ZIP size and XML checks, patch limits and a Blood timeout limit some malformed inputs. They do not sandbox native parsers, prevent every denial of service or ensure visual fidelity. Blood is pre-alpha. No independent audit has been performed.

Tests cover wrong task IDs, tampered ciphertext, expiry, malformed and duplicated references, unknown rows, write scope, invalid numeric cells, overwrite attempts, reserved delimiters and read-only MCP sessions. Report issues privately to the repository owner without personal data or keys.
