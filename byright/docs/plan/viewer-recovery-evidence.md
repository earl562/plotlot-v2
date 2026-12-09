# Read-only recovery checkpoint

The original restart probe signed back in as an analyst. The revised probe uses
a fresh viewer session after restarting the host. In the local real-stack run,
the analyst submitted one start; the viewer submitted none, had no start
control, and read revision 1 of the same run from the existing analysis page.
The browser and restricted stores agreed on run
`engrun_70f68076-5b26-49ce-8d6f-44870a7aa2f3` and receipt digest
`fb836cb61973daf7a25fc2dc9f9ef060e40865bf15b4e96e9d10fbcf2258216c`.
The disposable host and engine resources passed cleanup.

Reproduce from `byright/` with `node scripts/verify-authorized-journey.mjs`.
This is a local synthetic unpriced, release-blocked case, not a published price,
a hosted result, or evidence of approved-packet recovery.

In the subsequent local run `engrun_70a7543a-bbca-4a64-8bce-3cf83c8c1821`,
the analyst recorded the synthetic packet at revision 2. A separate reviewer's
approval was denied before qualification and accepted afterward. After restart,
the viewer's host read matched the entire approval receipt; the existing page
received revision 3, displayed approval with release blocked, and submitted no
new identity screen. Cleanup passed. This exercises review and recovery, not
independent verification of actual sales or an investor-facing price.

Infrastructure-first checkpoint: the [hosted baseline](https://github.com/earl562/plotlot-v2/actions/runs/48204394198/job/147964615462)
passed host/engine restart, then failed after the browser reload at the combined
body-decode/receipt-comparison assertion. That output did not distinguish a
driver read failure from malformed data or an actual changed receipt. The
candidate separates those conditions using fixed labels; neither payloads nor
driver error text are printed. Receipt equality, UI checks, single start and
restricted-store verification are still required. Local run
`engrun_93599534-dcfc-41bf-bbc5-5ca1d53f157b` passed the same scenario,
including restart, zero viewer starts and cleanup. A local pass does not close
the hosted failure.

The [next hosted trace](https://github.com/earl562/plotlot-v2/actions/runs/48207568979/job/147975235553)
identified a failed request after headers while the test attempted to read the
body. The page cancels obsolete reads when its access scope changes. The check
now observes completed transfers made by the page itself, without issuing a
replacement request or retrying the start. It still compares full receipts,
the visible fingerprint, persisted records and one write across the journey.
Local candidate run `engrun_2af10365-fa68-460d-bafb-6e8a978c06f0` recovered
the same revision after host restart with zero viewer writes; cleanup passed.

The next hosted failure exposed a weakness in the test itself: observing a browser transport event did not establish that the page had consumed and displayed the receipt. The repaired test waits for the page's validated digest and withheld status, then reads the scoped receipt independently with the same signed session. It compares the run ID and full receipt across reload/restart and counts writes, without retrying a start. Two full isolated local recovery runs passed (see `.omo/evidence/browser-receipt-repair/verification.md`). A separate opt-in run also verified that the fresh viewer could read the actual dated public GIS split from a different authorized analysis; this made no additional identity write and did not change the saved underwriting revision.
