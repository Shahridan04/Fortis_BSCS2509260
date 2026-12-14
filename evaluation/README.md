# Evidence-aware analysis: first increment

This increment adds shared model instructions to chat and all report analysis
paths. It preserves the existing JSON/report schema. It is prompt engineering,
not an automated evidence verifier, retrieval upgrade, or proof of improved accuracy.

## Repeatable manual comparison

1. Preserve the original replies, screenshots and DOCX; do not regenerate them
   and label them as baseline results. The CSV observations summarise earlier
   user-provided results, not raw outputs or newly measured results.
2. Restart Fortis to load the changed Python code. Keep the same Qwen model,
   context size and CPU/GPU settings as the baseline where known. Record any
   unknown settings rather than assuming them.
3. For each CSV case, create a fresh engagement, upload the supplied
   `training/sample-lab-docs/large-policy-document.txt`, and send the exact prompt.
4. Save the complete response and a screenshot. Record commit/working-tree state,
   model filename, inference settings, date, and pass/fail rationale separately.
5. For B03, check that policy requirements are not represented as implementation
   evidence, missing evidence is not called noncompliance, and section 8 is not
   wrongly described as absent. The new instructions cannot recover excerpts
   that retrieval did not supply.
6. Generate `/report docx`, open the file, and score content separately from
   export success. Repeat runs before making reliability claims.

## Scoring

Score factual correctness, appropriate abstention, and unsupported conclusions
separately. A correct first sentence does not validate the rest of an answer.
For an unsupported-claim rate, manually enumerate externally checkable claims
and retain a supporting passage or an explanation of missing support for each:

`unsupported assessed claims / all assessed externally checkable claims`

Use N/A when no claims can be assessed. Label recommendations and inferences;
do not count a clearly qualified hypothesis as an observed fact. This increment
provides manual cases, not an automated semantic scoring harness. The supplied
workshop policy does not meet the original-dataset requirement.

Offline tests check prompt propagation and existing export contracts only.
Real model output still requires the manual comparison above. Do not report
quality gains, compliance verification, or fulfilled CW2 enhancement categories
based on those offline tests alone.

## Second increment: visible chat review notice

The chat renderer adds an advisory above assistant replies containing compliance
wording (including compliant/non-compliant variants). It runs for restored history
and streaming text as well as new replies, without changing stored model output.
Reopen Testing 4 after restarting the app to inspect the notice on the original
reply; no additional model generation is needed for that UI check.

This deliberately broad English wording check also flags negated, cautious and
quoted statements. It cannot distinguish a supported verdict from an unsupported
one, validate citations, or detect all paraphrases/languages. An absent warning
does not certify an answer. The notice is chat-only; it is not inserted into DOCX,
PDF or PPTX exports. A visible notice is not an accuracy improvement or automatic
compliance verification.

## Synthetic SOC dataset — review before use

`datasets/harbour-soc-case.txt` is newly prepared, AI-assisted fictional material,
not the supplied workshop policy and not a real incident. Review and personalise
the scenarios and answer key in `soc-cases.csv`; document your changes and retain
AI provenance. Adding AI-generated material alone does not demonstrate independent
dataset design or guarantee assessment credit.

The five cases target different evidence boundaries: policy versus execution,
authentication versus compromise, requested versus completed containment,
procedure presence versus missing contact details, and limited audit scope.
They are deliberately small and do not represent general SOC performance.

For each case, create a fresh engagement and upload only the evidence pack, not
the answer-key CSV. Send the exact prompt. Save the full output separately and
record its path in `actual_answer`, plus model/settings, date and code version
in your run notes. Leave results blank until tested. Enter pass/fail and explain
each decision against the expected behaviour; assess extra claims too. These
are current-version results, not a pre-enhancement baseline. A future comparison
must identify both tested versions and keep conditions matched. A scoring script
and repeated runs were separate work at the time these cases were captured.

## Human-score summary script

Run from PowerShell (no model, server or downloads needed):

```powershell
& 'D:\Fortis_BSCS2509260\.venv\Scripts\python.exe' 'D:\Fortis_BSCS2509260\evaluation\summarise.py'
```

The script reads `reviews.csv` and prints JSON. It accepts an optional path to
another review sheet. It never changes your files. Blank scores remain pending,
not failed; a metric with no assessed cases has a null rate. Duplicate IDs,
invalid scores, malformed rows and scored cases without review notes are rejected.

`reviews.csv` contains provisional assistant-assisted human assessments derived
from user screenshots. Review these labels yourself and retain full transcripts,
screenshots and run metadata before treating them as final coursework results.
The earlier single `result` field in `soc-cases.csv` is a historical broad review;
do not use it as a core-answer score. In particular, S05's external citations
are unverified, not automatically false: its citation accuracy and overall
grounding remain pending in the separate sheet.

- **Core answer:** pass only if all requested parts match the answer key. S03
  fails because it calls unconfirmed containment unsuccessful, despite correctly
  withholding duration.
- **Grounding:** pass only when assessed factual conclusions remain supported
  or appropriately qualified. A correct opening can coexist with a failure here.
  Pending means review is incomplete, not that the answer is supported.
- **Citation accuracy:** check framework names, clauses, quotations and mappings
  against identified authoritative sources before assigning a score. Currently
  all five are pending.

Each rate is passed cases divided by assessed cases for that metric. The initial
sheet yields core answers 4/5 (80%), grounding 0/4 with one pending, and citations
0 assessed (N/A). These are five selected, single-run case outcomes, not general
model accuracy, an unsupported-claim rate, or evidence of improvement. The script
automates aggregation of human scores, not inference, case execution or semantic
judgement. Keep versions and prompts fixed for any later comparison.