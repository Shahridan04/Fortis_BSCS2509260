"""Build an offline, escaped results viewer from saved answers and reviewer scores."""
import argparse
import csv
import hashlib
import html
import json
from pathlib import Path

from evaluation.score_pairs import METRICS, summarise


METHOD = ('AI-assisted rubric-based assessment of the visible saved answers; not an '
          'independent or blinded human review. Scoring was reconciled after seeing '
          'outputs, not preregistered. Citation scores cover supplied-source quotation '
          'and reference fidelity, not external-standard validity. No exhaustive '
          'atomic-claim annotation or analyst-effort study was conducted.')


def build(answers, scores, output):
    answers, scores, output = map(Path, (answers, scores, output))
    summary = summarise(scores, answers)
    summary['assessment_method'] = METHOD
    summary['limitation'] = ('Single-run fixed-evidence prompt ablation with AI-assisted '
                             'scores; not automatic truth verification, retrieval '
                             'evaluation, independent human validation or statistical proof.')
    with scores.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    index = {(r['case_id'], r['arm']): r for r in rows}
    metadata = json.loads((answers / 'metadata.json').read_text(encoding='utf-8'))
    escape = lambda value: html.escape(str(value))
    sections = []
    for path in sorted(answers.glob('*.json')):
        if path.name == 'metadata.json':
            continue
        case = json.loads(path.read_text(encoding='utf-8'))
        cards = []
        for arm in ('baseline', 'enhanced'):
            row = index.get((case['case_id'], arm), {})
            marks = ' · '.join(f'{m}: {row.get(m) or "pending"}' for m in METRICS)
            cards.append(f'<article><h3>{arm.capitalize()}</h3>'
                         f'<p class="marks">{escape(marks)}</p>'
                         f'<pre>{escape(case[arm]["answer"])}</pre>'
                         f'<p><strong>Rationale:</strong> {escape(row.get("review_note", "Not assessed"))}</p></article>')
        sections.append(f'<section id="{escape(case["case_id"])}"><h2>{escape(case["case_id"])} — '
                        f'{escape(case["prompt"])}</h2><p><strong>Expected:</strong> '
                        f'{escape(case["expected_behaviour"])}</p><details><summary>Supplied evidence</summary>'
                        f'<pre>{escape(case["evidence"])}</pre></details><div class="pair">'
                        + ''.join(cards) + '</div></section>')
    table = []
    for metric in METRICS:
        a, b = (summary['arms'][arm]['metrics'][metric] for arm in ('baseline', 'enhanced'))
        pair = summary['paired'][metric]
        table.append(f'<tr><th>{escape(metric)}</th><td>{a["passed"]}/{a["assessed"]}</td>'
                     f'<td>{b["passed"]}/{b["assessed"]}</td><td>{pair["improved"]}</td>'
                     f'<td>{pair["regressed"]}</td><td>{pair["unchanged"]}</td></tr>')
    page = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>Fortis paired evaluation results</title>'
            '<style>body{font:16px/1.55 system-ui;margin:24px auto;padding:0 20px;max-width:1200px;'
            'color:#172536;background:#f5f7fa}section,header{background:white;padding:22px;margin:20px 0;'
            'border:1px solid #ccd3db;border-radius:8px}h1{font-size:28px}h2{font-size:21px}'
            '.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}'
            'pre{white-space:pre-wrap;overflow-wrap:anywhere;font:15px/1.6 system-ui;background:#f1f4f7;'
            'padding:16px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:8px;'
            'border-bottom:1px solid #ccd3db}.marks{font-size:13px;font-weight:600}'
            '@media(max-width:750px){.pair{grid-template-columns:1fr}header,section{padding:12px}}'
            '@media print{details{display:block}section{break-before:page}.pair{display:block}}</style>'
            '<header><h1>Fortis paired evaluation results</h1>'
            '<p><a href="README.md">Evaluation methodology and scoring criteria</a></p>'
            '<p><strong>Generation:</strong> '
            f'{summary["available_answers"]}/30 saved answers; metadata complete: '
            f'{escape(metadata.get("complete"))}. GPU layers requested: '
            f'{escape(metadata.get("requested_gpu_layers"))}; context: 4096; temperature: 0; '
            'output budget: 320 tokens.</p><p>Both arms already contain evidence-handling rules. '
            'Only the requested/completed and conflicting-record instructions differ. '
            'Some answers end mid-sentence; finish reasons were not recorded. '
            'The results do not establish improved general model accuracy.</p>'
            '<table><caption>Passes / assessed; N/A and pending excluded</caption><thead><tr>'
            '<th>Metric</th><th>Baseline</th><th>Enhanced</th><th>Improved</th><th>Regressed</th>'
            '<th>Unchanged pairs</th></tr></thead><tbody>' + ''.join(table) + '</tbody></table>'
            '<p>Start with S04 (improvement), A05/I04/I05 (regressions), S03 (unchanged). '
            'Citation fidelity is not logical support. See summary.json for N/A and pending denominators.</p>'
            '</header>' + ''.join(sections) + '</html>')
    output.mkdir(parents=True, exist_ok=True)
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    (output / 'results.html').write_text(page, encoding='utf-8')
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(answers.glob('*.json'))}
    manifest['scores.csv'] = hashlib.sha256(scores.read_bytes()).hexdigest()
    (output / 'sha256.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('answers', type=Path)
    parser.add_argument('scores', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        result = build(args.answers, args.scores, args.output)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.exit(2, f'Results input error: {error}\n')
    print(json.dumps(result, indent=2))