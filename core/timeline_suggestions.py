"""Local candidate retrieval, not a determination of incident truth."""
import logging
import re
from functools import lru_cache

from . import embeddings


@lru_cache(maxsize=1)
def _vectors(descriptions):
    return embeddings.embed_texts(list(descriptions))


def suggest(excerpt, catalogue):
    # Keep the evidence shown to the reviewer identical to the text scored.
    lines = [s.strip() for s in re.split(r'(?<=[.!?])\s+|\n+', excerpt) if s.strip()]
    exclude = r'\b(no|not|never|without|false positive|ruled out|simulation|training|exercise|hypothetical|test|denied)\b'
    lines = [s for s in lines if 8 <= len(s) <= 600 and not re.search(exclude, s, re.I)]
    if not lines or len(lines) > 16:
        return {'suggestions': [], 'message': 'Insufficient evidence. Select a short, specific observation.'}
    entries = list(catalogue.values())
    vectors = None
    if embeddings._BACKEND == 'sentence-transformers':
        try:
            descriptions = tuple(f"{t['title']}. {t['text']}" for t in entries)
            documents = _vectors(descriptions)
            vectors = embeddings.embed_texts(lines)
        except Exception:
            logging.getLogger(__name__).warning('Semantic matching unavailable; using catalogue titles only')
    matches = {}
    for i, line in enumerate(lines):
        scores = []
        for j, entry in enumerate(entries):
            exact = re.search(r'\b' + re.escape(entry['title']) + r'\b', line, re.I)
            if exact:
                scores.append((1.0, j, 'catalogue'))
            elif vectors is not None:
                score = sum(a*b for a, b in zip(vectors[i], documents[j]))
                scores.append((score, j, 'semantic'))
        scores.sort(reverse=True)
        for score, j, method in scores:
            # Conservative heuristic, not a calibrated probability.
            if method == 'semantic' and (score < .72 or score < scores[0][0] or
                                         (len(scores) > 1 and score - scores[1][0] < .05)):
                continue
            key = entries[j]['id']
            if score > matches.get(key, (0,))[0]:
                matches[key] = (score, dict(id=key, method=method, evidence=line))
    ranked = sorted(matches.values(), key=lambda item: item[0], reverse=True)
    message = 'Local semantic and catalogue search.' if vectors is not None else 'AI unavailable. Exact catalogue titles only.'
    return {'suggestions': [item for _, item in ranked[:3]], 'message': message}