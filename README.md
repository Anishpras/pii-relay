# PII Relay

Give an AI agent a local document view with replaceable private details. Review its proposed changes, then export a restored copy on your machine.

**Prototype for synthetic data.** Detection missed 3 of 15 synthetic examples. Inspect every preview. Read the [threat model](SECURITY.md) before connecting an agent.

Blood 0.0.25 handles identity references, alias assignment, token validation, restoration and the standalone JSON CLI. Python 3.13 supplies the local detector, file adapters, SDK, encrypted sessions and MCP transport. No model credentials are required.

## Run the demo

Install [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25). From the repository root on macOS or Linux, run the following commands. Tested on macOS arm64.

```sh
blood build -o relay
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m examples.demo
```

The [SDK example](examples/demo.py) simulates a model, reloads an encrypted session, changes 5,000 units to 5,500 and checks every field against the expected result. Synthetic name aliases are shuffled once per session. A typical protected view looks like this.

| Location | Agent sees | Writable in demo |
| --- | --- | --- |
| R1:name | ⟦Mira Wells#0⟧ | No |
| R1:email | ⟦email#1⟧ | No |
| R1:phone | ⟦phone#2⟧ | No |
| R1:units | 5000 | Yes |
| R1:revenue | 50000 | No |

## Connect an MCP client

Use a trusted local machine. Keep the repository, vault, source, key and output outside the model's filesystem access. These commands use the ignored private directory for the synthetic example.

```sh
mkdir -m 700 private
python -m pii_relay keygen private/local.key
python -m pii_relay prepare private/local.key private/task.vault examples/customers.json --aliases --write 3
```

Review the full preview and type **APPROVE** locally. Omit `--write` for read-only access. Use `--write 3 8` for two writable indices. Use `--terms private/terms.txt` to mask extra literal strings, one per line, case-insensitively. Sessions default to one hour. Set `--ttl` in seconds up to 86400.

Configure your client's stdio server with the repository root as its working directory. Replace both absolute paths.

```json
{
  "mcpServers": {
    "pii-relay": {
      "command": "/absolute/path/pii-relay/.venv/bin/python",
      "cwd": "/absolute/path/pii-relay",
      "args": ["-m", "pii_relay", "serve", "private/local.key", "private/task.vault", "private/proposed.vault"]
    }
  }
}
```

Ask the agent to call `read_protected` and increase the first customer's units by 10%. The writable server accepts one encrypted proposal via `propose_edits` with the returned task identifier and `edits` equal to `[{"index":3,"text":"5500"}]`. Use a fresh proposal path for another attempt. The agent cannot export through MCP.

```sh
python -m pii_relay export private/local.key private/task.vault private/proposed.vault private/restored.json
```

Check each before/after pair and type **EXPORT** locally. Output paths must be new. Expiry blocks access through the application. Clean up retained keys, documents and vaults separately.

## Supported inputs

| Format | Scope and limitations |
| --- | --- |
| JSON | Customer array as below. Only units are writable. |
| TXT | One UTF-8 block. Keep every ⟦token⟧ exactly once per occurrence, in order. |
| CSV | Rectangular UTF-8 comma-separated table. First row supplies headings. Export quotes all cells and prefixes risky formula-like values with an apostrophe, including some phone numbers. |
| DOCX | Main-body paragraph text, including table paragraphs. Unchanged spans keep their runs. Insertions inherit adjacent styling. Check layout locally. |
| XLSX | Worksheet number and string cells. Formulas are excluded from the view and retained in the file. Recalculate in a spreadsheet app. Changed strings lose rich text. |
| PDF | Selectable text only. Replaces simple horizontal single-span lines with printable ASCII in Helvetica. Check spacing and nearby text. No OCR or exact layout guarantee. |

Recognized sensitive column headings are listed in [detect.py](pii_relay/detect.py). The SDK locks those columns. Other fields use local patterns and optional terms. Exact kind/value pairs share a reference. The first 64 distinct names can receive aliases from the available pool, then generic tokens are used. Source text containing reserved token brackets is rejected. Inputs are limited to 8 MB and 50,000 blocks, subject to parser limits. Review [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html) before redistribution.

## Verification

```sh
blood check
blood lint
blood test
blood build -o relay
python -m unittest discover -s tests -v
```

The integration suite starts real local MCP clients and servers. See [BUILD.md](BUILD.md) for tracked work.

## Standalone Blood JSON CLI

This smaller workflow runs without Python. It uses sequential person references and an in-memory source.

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
