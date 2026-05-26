# Bolt

_Taxi ride receipts from Bolt (formerly Taxify). One email per ride._

| Field              | Value                                                         |
| ------------------ | ------------------------------------------------------------- |
| Vendor folder      | `bolt`                                                        |
| Vendor display     | `Bolt`                                                        |
| Gmail query        | `from:bolt.eu subject:"Your Bolt ride on" -label:Downloaded`  |
| Subject prefix     | `Your Bolt ride on`                                           |
| Sender (sanity)    | `receipts-sweden@bolt.eu`                                     |
| Attachment pattern | `link` (no attachment — PDF is fetched via URL in body)       |
| PDF link pattern   | see [Extracting the PDF URL](#extracting-the-pdf-url) below   |
| Date source        | body — the header area contains e.g. `Tuesday, 12 May 2026`  |
| Amount source      | body — the header shows `Total: kr 169.00`; the "Total charged" row in the body confirms |
| Currency map       | `kr` -> `SEK`                                                 |
| Gmail label        | `Vendors/Bolt`                                                |
| Filename example   | `2026-05-12 - 169.00 SEK - Bolt.pdf`                         |

## Extracting the PDF URL

The HTML body contains an `<a>` tag with text `Download PDF invoice`. The `href` is an AWS SES tracking redirect:

```
https://3zf1wp45.r.eu-central-1.awstrack.me/L0/https:%2F%2Finvoice.bolt.eu%2F%3Fs=<uuid>/1/<tracking-id>/<hash>
```

**To extract the real URL:**

1. Find the `<a>` tag whose visible text matches `Download PDF invoice`.
2. From the `href`, extract the URL-encoded segment between `/L0/` and the next `/1/`:
   ```
   https:%2F%2Finvoice.bolt.eu%2F%3Fs=<uuid>
   ```
3. Percent-decode it:
   ```
   https://invoice.bolt.eu/?s=<uuid>
   ```
4. This URL directly serves the PDF (no HTML page, no further redirect needed). Download with:
   ```
   curl -sL -o <target-path> "https://invoice.bolt.eu/?s=<uuid>"
   ```
5. Verify: `file <target-path>` must report `PDF document, version 1.4, 1 page(s)`.

**Regex for href extraction** (apply to raw HTML body):

```
href="https://[^"]*awstrack\.me/L0/(https:%2F%2Finvoice\.bolt\.eu%2F%3Fs=[^/]+)/1/
```

Capture group 1 is the percent-encoded invoice URL. Decode `%2F` -> `/`, `%3F` -> `?`.

Alternatively, skip the tracking wrapper entirely and match:

```
https://invoice\.bolt\.eu/\?s=[0-9a-f-]{36}
```

directly in a decoded/text version of the body, if available.

## Parsing date and amount from the email body

The HTML email has a structured header area. Key fields:

- **Date**: appears as `<span class="caption color-contentPrimaryInverted">Tuesday, 12 May 2026</span>`. Parse with:
  ```
  (\w+day),\s+(\d{1,2})\s+(\w+)\s+(\d{4})
  ```
  Map month name to number. Build `YYYY-MM-DD`.

- **Amount**: appears as `<span class="captionBold color-contentPrimaryInverted">kr 169.00</span>` (in the header) and repeated in "Total charged" row. Parse with:
  ```
  kr\s+([\d,]+\.\d{2})
  ```
  The amount uses `.` as decimal separator (no thousands separator observed so far). If a comma appears as thousands separator in larger amounts, strip it.

- **VAT**: the body also shows subtotal and VAT breakdown (e.g. `VAT (6%)`, `kr 9.57`). Not needed for filename but useful for bookkeeping metadata.

## Notes

- 2026-05-26: Initial handler created. Based on 10 sample emails from `receipts-sweden@bolt.eu`. All use Swedish locale, currency `kr` (SEK), 6% VAT.
- The sender address includes the country: `receipts-sweden@bolt.eu`. Other countries may use `receipts-<country>@bolt.eu`. If non-Sweden Bolt rides appear, the Gmail query and sender sanity check need broadening.
- PDF title is "Faktura" (Swedish for invoice). Single page, ~30KB.
- Subject is always `Your Bolt ride on <Weekday>` — the weekday alone is not unique. Multiple rides on the same day will share the same subject. Dedupe by message ID; disambiguate filenames by appending ` (#2)` etc. when date+amount collide.
- Payment method (Apple Pay, card, etc.) is visible in body but not needed for filename.
