import asyncio
import json

import pytest

import engine
from evaluation import compare_prompts


def prepare(monkeypatch, tmp_path):
    for key in ('FORTIS_LLM_BACKEND', 'FORTIS_MODEL_PATH', 'FORTIS_N_GPU_LAYERS', 'FORTIS_N_CTX'):
        monkeypatch.setenv(key, 'test-original')
    model = tmp_path / 'fake.gguf'
    model.write_bytes(b'not a model; inference is mocked')
    monkeypatch.setattr(compare_prompts, 'load_cases', lambda: iter([
        dict(case_id='S01', prompt='When?', expected_behaviour='Unknown', evidence='Request only')]))
    monkeypatch.setattr(engine, 'runtime_info', lambda: {'backend': 'mocked'})
    return model


def test_prompt_run_preserves_metadata_and_elapsed_time(monkeypatch, tmp_path):
    model = prepare(monkeypatch, tmp_path)

    async def fake_chat(messages, **kwargs):
        assert messages[1]['role'] == 'user'
        return 'Completion unconfirmed'

    monkeypatch.setattr(engine, 'chat', fake_chat)
    output = tmp_path / 'paired'
    asyncio.run(compare_prompts.compare(model, output, gpu_layers=8))
    meta = json.loads((output / 'metadata.json').read_text())
    answer = json.loads((output / 'S01.json').read_text())
    assert meta['complete'] and meta['completed_cases'] == ['S01']
    assert meta['commit'] and len(meta['model_sha256']) == 64
    assert meta['requested_gpu_layers'] == 8
    assert answer['baseline']['elapsed_seconds'] >= 0
    assert 'requested or planned' not in meta['prompts']['baseline']
    assert 'requested or planned' in meta['prompts']['enhanced']


def test_interrupted_run_is_marked_incomplete(monkeypatch, tmp_path):
    model = prepare(monkeypatch, tmp_path)

    async def fail(*args, **kwargs):
        raise RuntimeError('simulated model error')

    monkeypatch.setattr(engine, 'chat', fail)
    output = tmp_path / 'interrupted'
    with pytest.raises(RuntimeError):
        asyncio.run(compare_prompts.compare(model, output))
    meta = json.loads((output / 'metadata.json').read_text())
    assert not meta['complete'] and meta['completed_cases'] == []