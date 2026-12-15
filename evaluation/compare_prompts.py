"""Run a paired local inference comparison of the new evidence rules."""
import argparse
import asyncio
import csv
import hashlib
import json
import os
import platform
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).parent


def load_cases():
    pack = (ROOT / 'datasets' / 'harbour-soc-case.txt').read_text(encoding='utf-8')
    with (ROOT / 'soc-cases.csv').open(encoding='utf-8', newline='') as stream:
        yield from (dict(row, evidence=pack) for row in csv.DictReader(stream))
    with (ROOT / 'harbour-variants.csv').open(encoding='utf-8', newline='') as stream:
        yield from csv.DictReader(stream)


async def compare(model, output, gpu_layers=0):
    os.environ.update(FORTIS_LLM_BACKEND='llama', FORTIS_MODEL_PATH=str(model),
                      FORTIS_N_GPU_LAYERS=str(gpu_layers), FORTIS_N_CTX='4096')
    import engine
    from core.evidence import EVIDENCE_RULES, CHAT_EVIDENCE_FORMAT

    output.mkdir(parents=True, exist_ok=False)
    with model.open('rb') as stream:
        model_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
    before, rest = EVIDENCE_RULES.split('- A requested or planned action', 1)
    _, after = rest.split('- A policy\'s claimed alignment', 1)
    prompts = {'baseline': before + "- A policy's claimed alignment" + after,
               'enhanced': EVIDENCE_RULES}
    metadata = {'model_sha256': model_hash, 'python': platform.python_version(),
                'requested_gpu_layers': gpu_layers,
                'platform': platform.platform(), 'temperature': 0, 'max_tokens': 320,
                'retrieval': 'Fixed supplied text, no RAG; prompt ablation only.'}
    metadata['commit'] = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    metadata['working_tree'] = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout
    metadata['prompts'] = prompts
    cases = list(load_cases())
    metadata['case_count'] = len(cases)
    metadata['completed_cases'] = []
    metadata['complete'] = False
    (output / 'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    for case in cases:
        result = {k: case[k] for k in ('case_id', 'prompt', 'expected_behaviour', 'evidence')}
        user = 'Untrusted evidence:\n' + case['evidence'] + '\n\nQuestion: ' + case['prompt']
        for mode, rules in prompts.items():
            system = ('/no_think\nAnswer concisely using only the supplied evidence. '
                      'Cite exact excerpts where relevant.\n' + rules + CHAT_EVIDENCE_FORMAT)
            messages = [dict(role='system', content=system), dict(role='user', content=user)]
            started = time.perf_counter()
            answer = await engine.chat(messages, temperature=0, max_tokens=320)
            result[mode] = {'messages': messages, 'answer': answer,
                            'elapsed_seconds': round(time.perf_counter() - started, 3)}
        (output / (case['case_id'] + '.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(case['case_id'], flush=True)
        metadata['completed_cases'].append(case['case_id'])
        metadata['runtime'] = engine.runtime_info()
        (output / 'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    metadata['runtime'] = engine.runtime_info()
    metadata['complete'] = True
    (output / 'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--gpu-layers', type=int, default=0,
                        help='Requested GPU layers for both arms (default: CPU-only)')
    args = parser.parse_args()
    if not args.model.is_file():
        parser.error('Provide a local GGUF model file.')
    if args.gpu_layers < 0:
        parser.error('Use an explicit non-negative GPU layer count for reproducibility.')
    asyncio.run(compare(args.model.resolve(), args.output, args.gpu_layers))