# PII Relay

A local Blood CLI for editing customer units with an AI agent. The agent sees a row number, a person reference, units and revenue. Names, phones and email addresses stay in the local process and restored file.

**Prototype for synthetic data.** The CLI has a fixed field policy. It does not detect arbitrary PII or make records anonymous. Row order, repeated identities and exact amounts can still identify people.

## Try it

Use [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25). Tested on macOS arm64.

```sh
blood check
blood test
blood build -o relay
./relay examples/customers.json updated.json < examples/patch.json
```

The demo uses a saved agent response. No model, API key or network connection is required at runtime. Standard output contains one line of JSON.

```json
[{"row":0,"person":"PERSON_0","units":5000,"revenue":50000},{"row":1,"person":"PERSON_1","units":800,"revenue":7000}]
```

The patch changes the first customer's units to 5,500. Open `updated.json` locally to inspect the result. Use a fresh output path for each run.

## Connect a trusted local controller

1. Start `./relay INPUT.json NEW_OUTPUT.json` in a private directory. Keep both files, the shell and the process outside the agent's access.
2. Read one line from stdout. Send only that view and a sanitized instruction to the model. Keep the process alive.
3. Review the proposed changes. Write one JSON array to stdin, then close stdin. For example, send `[{"row":0,"units":5500}]`.
4. Check for exit code zero before using the new file. The controller must pair each response with its own process. Row numbers restart at zero and do not authenticate a response.

The source is a JSON array. Each object must use the field order shown below. The strict parser compares formatted input with re-encoded JSON, so alternative key orders or escape spellings may be rejected.

```json
{"name":"Alex Reed","email":"alex@example.invalid","phone":"555-0100","units":5000,"revenue":50000}
```

- Exact matching nonblank email strings share a person reference within a run. Shared mailboxes can group different people. References are sequential.
- Units and revenue must be unsigned 64-bit integers. Only units are writable. Apply business limits in the controller before approving a patch.
- Responses are limited to 1 MiB. Unknown fields, invalid rows and duplicate edits reject the batch. An empty array copies the records unchanged.
- The output is re-encoded JSON. It preserves values, not file formatting. Use a trusted output directory with one writer. The existence check and atomic rename are separate operations.
- No vault is persisted. The original and restored files contain plaintext PII. The process does not guarantee memory erasure.

See the [build list](BUILD.md) for detection, document adapters and MCP work.
