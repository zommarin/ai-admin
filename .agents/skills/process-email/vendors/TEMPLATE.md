# <Vendor Display Name>

_Brief description of what this vendor bills for._

| Field              | Value                                                         |
| ------------------ | ------------------------------------------------------------- |
| Vendor folder      | `<slug>`                                                      |
| Vendor display     | `<Vendor Display Name>`                                       |
| Gmail query        | `subject:"<subject>" from:<sender> -label:Downloaded`         |
| Subject prefix     | `<prefix>` (drops anything starting with `Fwd:`)              |
| Sender (sanity)    | `<sender@example.com>`                                        |
| Attachment pattern | `*.pdf` (describe which attachment to pick if multiple exist) |
| Date source        | body / PDF — describe the exact line or field to parse        |
| Amount source      | body / PDF — describe the exact line or field to parse        |
| Currency map       | `$` -> `USD`, `€` -> `EUR`, etc.                              |
| Gmail label        | `Vendors/<Vendor Display Name>`                               |
| Filename example   | `2026-01-15 - 99.00 USD - Vendor [T].pdf`                    |

<!-- Only needed if the email body lacks date or amount: -->
<!-- | Provisional filename | `Vendor_Invoice_<invoice-number>.pdf` | -->

## Notes

- _Add edge cases, template changes, and quirks here as you discover them._
- _Date each note so future runs know when the observation was made._
