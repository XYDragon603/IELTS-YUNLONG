# Cambridge IELTS 11 and 13–20 audit

Date: 2026-10-25

Follow-up template review: [2026-10-25 full-library audit](EXAM_TEMPLATE_AUDIT_2026-10-25.md). Availability does not certify official template parity. C11 still lacks inline layouts and some independent question prompts; full original question images now provide the fallback.

Cambridge 12 remains intentionally excluded because the project has no reliable original paper for it.

## Result

The audit covers 36 tests and 144 skill files. The catalog now exposes **144/144** entries for Cambridge 11 and 13–20. Every entry remains `needs-review` and `verified: false`; availability means the website has complete usable content, not independent certification.

| Book | Available skill entries | Unavailable |
| --- | ---: | --- |
| 11 | 16 / 16 | None |
| 13 | 16 / 16 | None |
| 14 | 16 / 16 | None |
| 15 | 16 / 16 | None |
| 16 | 16 / 16 | None |
| 17 | 16 / 16 | None |
| 18 | 16 / 16 | None |
| 19 | 16 / 16 | None |
| 20 | 16 / 16 | None |

## Repairs completed

- Cambridge 11 Listening: all four tests now contain 40 source-checked prompts and 40 source-checked answers. Audioscript references cover Q1–40 and every validation report passes 17/17.
- Follow-up: the shared older-book importer inherited some option labels from its reference paper. Cambridge 9–11 now derive options from their own curated prompts and retain full original question images. The old 17-check reports alone did not detect this defect.
- Cambridge 11 Reading: all four tests contain 40 answers and reconstructed passage text. Twelve passages were rebuilt with independent column OCR where required; the OCR text audit reports zero findings.
- Cambridge 11 Writing and Speaking: corrupted visible text was replaced against the source pages, including the omitted questions.
- Cambridge 13 Tests 3–4 Reading passage boundaries and titles were repaired.
- Cambridge 18 Test 3 and Cambridge 19 Test 2 two-column passages were reconstructed in reading order.
- Cambridge 15 Test 3 and Cambridge 16 Test 3 title errors were repaired; Cambridge 17 control characters were removed.

## Reproducible repairs

```powershell
python backend/scripts/generate_c11_curations.py
foreach ($t in 1..4) { python backend/scripts/import_cambridge_listening.py --book 11 --test $t }
python backend/scripts/repair_cambridge_text_content.py
python backend/scripts/audit_ocr_text.py --book 11
```

The catalog gate continues to reject incomplete numbering, missing answers or assets, placeholder Listening prompts, Reading segmentation fallback, visible OCR corruption and explicit publication blocks.
