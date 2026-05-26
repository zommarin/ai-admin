---
name: process-email
description: Scans Gmail for known vendor receipts and invoices, downloads PDFs with a normalized filename, files them under `invoices/<vendor>/`, and labels each processed message with both `Downloaded` and the vendor's own Gmail label. Also supports a catch-up mode that backfills the vendor label onto previously-processed messages. Use when the user says "process inbox", "process my inbox", "download invoices", "catch up labels", or names a specific vendor. The shared workflow (output conventions, search loop, PDF-parse rules, label policy, idempotency) lives in this file; the per-vendor parsing recipe lives in `vendors/<slug>.md` and is loaded on demand. Agents using this skill MUST update it whenever they observe a vendor format change, a new edge case, or a recurring vendor that lacks a handler — keeping the regexes, label mappings, and notes in sync with reality is part of every run, not a follow-up task.
---

# process-email

Automates the recurring bookkeeping chore of pulling vendor receipt PDFs out of Gmail and filing them under `invoices/<vendor>/` with a uniform filename, then marking the source emails as `Downloaded` so the same message is never processed twice.

This skill is a **registry of vendor handlers**. The shared workflow is identical for every vendor; only the search query, extraction rules, and attachment selector change. The detailed handler for each vendor lives in `vendors/<slug>.md` next to this file. Open the handler you need before processing that vendor — do not try to remember the table from memory.

If the user names a vendor, jump straight to that handler. If they say "process my inbox" without naming one, iterate through every entry in the registry below in turn.

## Required MCP backend: GongRzhe `gmail` (not `gmail_google_preview`)

This skill calls the following Gmail tools by name:

- `gmail_search_emails`
- `gmail_read_email`
- `gmail_download_attachment`
- `gmail_get_or_create_label`
- `gmail_batch_modify_emails`

Those names resolve to the **GongRzhe** local-stdio MCP server, registered as `gmail` in `opencode.json`. Google's official Gmail MCP (entry `gmail_google_preview`, tools prefixed `gmail_google_preview_*`) does **not** expose `download_attachment` or batch label modification, so this workflow cannot run on it alone. The tool-gap table is in `docs/gmail-mcp-setup.md`.

If the agent observes that tools with the `gmail_*` prefix are unavailable, the GongRzhe MCP is disabled. Re-enable it in `opencode.json` (`mcp.gmail.enabled = true`) and restart the opencode session before retrying.

Google's `gmail_google_preview_*` tools may be present and useful for other workflows (thread/label/draft management, etc.) — both MCPs can run in parallel — but `process-email` must always use the `gmail_*` tools.

## Output conventions (apply to every vendor)

- **Filing root**: `invoices/<vendor>/` relative to the repo root. Vendor folder is always lowercase ASCII, no spaces — exactly the slug column in the registry. Create it with `mkdir -p` before downloading.
- **Filename**: `YYYY-MM-DD - <AMOUNT> <CURRENCY> - <VendorDisplayName>.pdf`
  - `YYYY-MM-DD` is the **payment / receipt date**. Prefer a `Paid <Month DD, YYYY>` line in the body when present (Stripe-style receipts); otherwise fall back to the Gmail message Date header or to a date extracted from the PDF. The handler file for each vendor specifies which source to use.
  - `<AMOUNT>` is the gross total (incl. VAT), formatted with a `.` decimal separator and no thousands separator. Strip any commas / dots / spaces the email body shows depending on locale: `$1,147.01` → `1147.01`, `SEK 10 571,00` → `10571.00`, `1.355,25 kr` → `1355.25`.
  - `<CURRENCY>` is the ISO 4217 code resolved from the symbol or token in the receipt: `$` / `US$` → `USD`, `€` → `EUR`, `£` → `GBP`, `kr` / `SEK` → `SEK`. When the PDF already prints an ISO code (e.g. `USD 132.00`, `7,041.40 SEK`), honour that directly.
  - `<VendorDisplayName>` matches the casing in the vendor handler file.
- **Gmail labels** (two labels per processed message):
  - The shared workflow label `Status/Downloaded` — flags the message as filed by this skill so future runs skip it.
  - The vendor-specific label declared in each handler's `Gmail label` field (e.g. `Vendors/Anthropic`, `Vendors/GitHub`). Resolve label IDs once per run with `gmail_get_or_create_label(<name>)` (it returns the existing label when one exists and only creates if missing — safe to call unconditionally). Apply both labels at the end of the run with `gmail_batch_modify_emails`, passing `addLabelIds: [<Downloaded>, <vendor>]`.
- **Idempotency**: every handler's `Gmail query` must include `-label:Status/Downloaded` so an already-processed message is not picked up again. A second run on a clean inbox should be a no-op.

## Shared workflow (run for each vendor handler)

> **Search scope: all mail, not just INBOX.** None of the handler queries include `in:inbox`, and none of them ever should. Gmail's default search scope (no `in:` clause) is "all mail except Spam and Trash" — which deliberately includes archived messages. If a handler query adds `in:inbox`, every archived receipt for that vendor will silently disappear from the result set.

1. **Read the handler file**: `Read .agents/skills/process-email/vendors/<slug>.md` for the vendor you are about to process. It contains the canonical Gmail query, attachment pattern, date source, amount source, and any vendor-specific notes.
2. `gmail_search_emails` with the handler's `Gmail query`, `maxResults: 500`. The Gmail MCP tool caps each call at ~500 rows; if you ever hit that cap, paginate with `before:YYYY/MM/DD` windowing.
3. Filter the hit list to messages whose subject **starts with** the handler's `Subject prefix`. This drops user-forwarded copies (`Fwd:`, `Re:`).
4. **Dedupe**: if a vendor sends the same receipt to multiple addresses, keep the one whose `From:` matches the handler's `Sender (sanity)` field and drop the rest.
5. Read each remaining message with `gmail_read_email`. From the rendered body (and the message Date header when needed), extract the fields the handler specifies — `Date source` and `Amount source`. If the handler marks the email body as insufficient (no amount or no date), follow the [PDF-parse path](#when-the-canonical-filename-cant-be-built-from-the-email-body) below.
6. Build the target filename per the conventions above. If two receipts share the same date+amount+currency, append ` (#<discriminator>)` before `.pdf` to keep filenames unique.
7. Download with `gmail_download_attachment`, passing the built filename and `savePath` set to the absolute path of `invoices/<vendor>/`.
8. Collect the processed `messageId` values **per vendor**. For each vendor, call `gmail_batch_modify_emails` once with `addLabelIds: [<Downloaded label id>, <vendor label id>]`.
9. Print a one-line summary per vendor: count downloaded, date range covered, count already-labeled (skipped), and the vendor label that was applied.

`gmail_download_attachment` accepts `filename` and `savePath` directly — never use `mv` to rename afterwards for the body-parseable case.

### Link-based PDF downloads (no attachment)

Some vendors (e.g. Bolt) do not attach a PDF — the receipt email body contains a link to an externally-hosted PDF. For these handlers the `Attachment pattern` field is set to `link` and a `PDF link pattern` field provides the regex to extract the URL from the HTML body.

Workflow differences for link-based handlers:

1. **Skip step 7** (`gmail_download_attachment`). Instead, extract the PDF URL from the HTML body using the handler's `PDF link pattern`.
2. The link may be wrapped in an email-tracking redirect (e.g. AWS SES `awstrack.me`). The handler specifies whether to follow the redirect or to extract the real URL from the tracking wrapper. Most handlers embed the real URL as a URL-encoded path segment inside the tracking link — decode it with percent-decoding.
3. Download the PDF with `curl -sL -o <target-path> "<url>"` (follows redirects). Verify the result is a valid PDF with `file <target-path>` — it must report `PDF document`.
4. All other steps (search, dedupe, filename building, labelling, commit) remain identical.

## Commit policy

Every `process-email` run that produces new PDFs **must commit them before finishing**, even when the user did not explicitly say "commit". Leaving filed invoices uncommitted strands them in the working tree where the next run can't tell processed from unprocessed.

Commit kinds (keep separate):

1. **Invoice-PDF commits** — one per vendor. Subject: `invoices(<slug>): add <N> invoices <YYYY-MM> to <YYYY-MM>`. Stage only `invoices/<slug>/`.
2. **Skill-update commits** — for any handler / registry / workflow edits. Subject prefix: `docs(process-email): …`. Keep separate from invoice PDFs.

### When the canonical filename can't be built from the email body

Some vendors ship a payment-confirmation email whose body contains no amount and/or no date — those values only exist inside the PDF. For such handlers:

1. Download the attachment to `invoices/<vendor>/` using a **provisional filename** derived from something stable in the email (e.g. invoice number). Each handler file specifies its own `Provisional filename` rule.
2. Extract text from the freshly-saved PDF: `pdftotext -layout <file> -` (from `poppler-utils` in the nix devShell). Fallback: the `Read` tool returns per-page PDF text.
3. Parse out date and amount per the handler's regexes, build the canonical filename, and `mv` the provisional file to the canonical name.
4. Then proceed to step 8 (collect `messageId` for batch-labelling).

## Catch-up: backfilling vendor labels onto historical messages

Run catch-up when the user says "catch up labels" or "backfill vendor labels". It is cheap (no downloads, no PDF parsing) and idempotent.

For each vendor handler:

1. **Read the handler file** to get its `Gmail query` and `Gmail label`.
2. **Build the catch-up query** by stripping `-label:Downloaded` from the handler's query and adding `-label:"<vendor label>"`.
3. `gmail_search_emails` with that query and `maxResults: 500`.
4. Apply the same subject-prefix + sender/dedupe filters the regular workflow uses.
5. Resolve the vendor label ID via `gmail_get_or_create_label("<vendor label>")`.
6. Batch-apply with `gmail_batch_modify_emails(messageIds=[...], addLabelIds=[<vendor label id>])`. Do **not** add `Downloaded` — catch-up is strictly a labelling pass.
7. Print a one-line summary per vendor.

## Vendor registry

| Slug   | Vendor display | Brief              | Gmail label    | Parse | Handler              |
| ------ | -------------- | ------------------ | -------------- | ----- | -------------------- |
| `bolt` | Bolt           | Taxi ride receipts | `Vendors/Bolt` | link  | `vendors/bolt.md`    |

## Adding a new vendor

1. Run `gmail_search_emails` for a candidate subject and read 1–2 sample messages with `gmail_read_email`.
2. Open one real receipt PDF and verify (a) the attachment is actually attached (not just linked), (b) the body contains a parseable total and date OR a clean field is available in the PDF, (c) the subject prefix uniquely identifies the receipt class.
3. Copy `vendors/TEMPLATE.md` to `vendors/<slug>.md` and fill in all fields.
4. Append a new row to the registry table above, alphabetized by slug.
5. Run the handler once against the live inbox in dry-run mode (skip the final `gmail_batch_modify_emails` step) to confirm the canonical filenames look right, then enable labelling.

## Keep the skill current

**Every time you process the inbox, treat unexpected findings as a signal to update this skill before finishing the run.** Vendors change their email templates, attachment naming, and PDF layouts without warning, so the regexes and tables here drift unless we actively maintain them.

Update when you observe:

- A handler's fields no longer match a real message (vendor changed template). Update `vendors/<slug>.md` and add a dated note.
- A vendor introduces a second receipt variant. Extend or split the handler.
- An edge case: multi-currency invoice, thousands-separator drift, locale-specific date format. Record in the handler's `## Notes`.
- A new recurring vendor shows up. Add a handler file + registry row.
- The shared workflow needs a tweak (new locale, new currency, etc.). Update this file.
