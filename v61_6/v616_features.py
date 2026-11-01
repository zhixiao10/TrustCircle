"""Dialogue-only request/response and negation features; never label rules."""
import re

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer


ROLES = ('attacker', 'victim', 'hostage')
TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?|\d+|[.!?;,]", re.I)
NEG = {'no', 'not', 'never', 'cannot', "can't", "won't", "don't", "didn't",
       "haven't", "wouldn't", "couldn't", "isn't", "wasn't", "shouldn't"}
CUES = {
    'transfer': r'\b(?:pay\w*|paid|send\w*|sent|transfer\w*|wire\w*|deposit\w*|withdraw\w*|purchas\w*|bought|buy\w*)\b',
    'disclose': r'\b(?:shar\w*|provid\w*|giv\w*|gave|enter\w*|typ\w*|tell|told|upload\w*|submit\w*|confirm\w*)\b',
    'credential': r'\b(?:password\w*|passcode\w*|otp|pin|code\w*|credential\w*|account\w*|address\w*|number\w*|detail\w*)\b',
    'money': r'\b(?:money|fund\w*|cash|dollar\w*|bitcoin|crypto\w*|bank\w*|fee\w*|payment\w*|card\w*|voucher\w*)\b',
    'digital': r'\b(?:click\w*|link\w*|install\w*|download\w*|app\w*|website\w*|remote|access|log\s*in|sign\s*in)\b',
    'verify': r'\b(?:verif\w*|check\w*|validat\w*|authentic\w*|official\w*|independent\w*|legitimate|proof|evidence|identit\w*|contact\w*|call\w*)\b',
    'refuse': r'\b(?:refus\w*|declin\w*|stop\w*|cancel\w*|reject\w*|block\w*|scam\w*|fraud\w*|suspicio\w*|police|report\w*|hang\w*|goodbye|disconnect\w*)\b',
    'agree': r'\b(?:yes|okay|ok|sure|agree\w*|alright|understand|understood|ready|proceed\w*|done|complet\w*|follow\w*|cooperat\w*)\b',
    'conditional': r'\b(?:if|unless|until|before|after|once|first|only|but|however|provided|as\s+long\s+as)\b',
    'uncertain': r'\b(?:maybe|perhaps|might|could|would|think|unsure|uncertain|hesitan\w*|worried|concern\w*|confus\w*|doubt\w*)\b',
    'delay': r'\b(?:wait\w*|hold|later|minute\w*|moment\w*|time|tomorrow|cannot|unable|afford|need)\b',
    'complete': r"\b(?:already|just|have|has|did|done|sent|paid|transferred|provided|installed|clicked|submitted|completed|entered|shared)\b",
    'future': r"\b(?:will|shall|going\s+to|about\s+to|want\s+to|willing\s+to|can|let\s+me|i'll)\b",
    'question': r'\b(?:why|how|what|where|who|when|which)\b|\?',
}
PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in CUES.items()}


def turns(row):
    if not isinstance(row, dict) or not isinstance(row.get('dialogue'), list):
        raise ValueError('Dialogue list required.')
    result = []
    for item in row['dialogue']:
        if not isinstance(item, dict) or not isinstance(item.get('text'), str):
            raise ValueError('String dialogue text required.')
        role = str(item.get('sender', '')).strip().casefold()
        if role not in ROLES:
            raise ValueError('Unknown speaker role.')
        text = re.sub(r'\s+', ' ', item['text']).strip().replace('\u2019', "'")
        if text:
            result.append((role, text))
    if not any(r == 'victim' for r, _ in result):
        raise ValueError('Nonempty victim turn required.')
    return result


def scoped(text):
    """Extra approximate scope view; original words remain in other views."""
    result, active = [], False
    for word in TOKEN.findall(text.casefold()):
        if word in '.!?;,' or word in ('but', 'however', 'although', 'yet'):
            active = False
        elif word in NEG:
            active = True
        result.append(word + '_neg' if active and word not in NEG else word)
    return ' '.join(result)


def text_views(row):
    t = turns(row)
    victim = [s for r, s in t if r == 'victim']
    end = max(i for i, (r, _) in enumerate(t) if r == 'victim')
    request = next((s for r, s in reversed(t[:end]) if r == 'attacker'), '')
    clauses = re.split(r'[.!?;]|\b(?:but|however|although|yet)\b', victim[-1], flags=re.I)
    clauses = [s.strip() for s in clauses if s.strip()]
    substantive = [(i, s) for i, (r, s) in enumerate(t) if r == 'victim' and action_score(s) >= 3]
    evidence_index, evidence = substantive[-1] if substantive else (end, victim[-1])
    evidence_request = next((s for r, s in reversed(t[:evidence_index]) if r == 'attacker'), '')
    return ('\n'.join(r+': '+s for r, s in t), '\n'.join(victim),
            '\n'.join(victim[-3:]), victim[-1],
            ' '.join(clauses[-2:]), request or 'emptyrequesttoken',
            scoped(' '.join(victim[-2:])), evidence,
            '\n'.join(s for _, s in substantive[-3:]) or evidence,
            evidence_request or 'emptyrequesttoken')


def action_score(text):
    counts = {name: len(pattern.findall(text)) for name, pattern in PATTERNS.items()}
    return (2*(counts['transfer']+counts['disclose']+counts['digital']+counts['refuse'])
            + counts['credential']+counts['money']+counts['future']
            + .5*(counts['conditional']+counts['verify']+counts['complete'])
            + sum(w in NEG for w in TOKEN.findall(text.casefold())))


def cue_values(text):
    count = np.array([len(p.findall(text)) for p in PATTERNS.values()], dtype=np.float32)
    return np.r_[count, len(text), len(text.split()), text.count('?'), text.count('!'),
                 sum(c.isdigit() for c in text), sum(w in NEG for w in TOKEN.findall(text.casefold()))]


def numeric(row):
    t = turns(row)
    v = [s for r, s in t if r == 'victim']
    views = text_views(row)
    last = cue_values(v[-1])
    previous = cue_values(v[-2]) if len(v) > 1 else np.zeros_like(last)
    request = cue_values(views[5])
    recent = cue_values(' '.join(v[-3:]))
    all_v = cue_values(' '.join(v))
    # Scope interactions are text measurements, not assigned target labels.
    segments = re.split(r'[.!?;,]|\b(?:but|however|yet)\b', v[-1], flags=re.I)
    negated = np.zeros(len(PATTERNS), dtype=np.float32)
    conditional = np.zeros_like(negated)
    for segment in segments:
        c = np.array([len(p.findall(segment)) for p in PATTERNS.values()], dtype=np.float32)
        if any(w in NEG for w in TOKEN.findall(segment.casefold())):
            negated += c
        if PATTERNS['conditional'].search(segment):
            conditional += c
    role_stats = []
    for role in ROLES:
        texts = [s for r, s in t if r == role]
        role_stats.extend((len(texts), sum(map(len, texts))))
    a, b = set(TOKEN.findall(v[-1].casefold())), set(TOKEN.findall(views[5].casefold()))
    overlap = len(a & b)/max(1, len(a | b))
    evidence = cue_values(views[7])
    evidence_scores = [action_score(s) for s in v]
    values = np.r_[last, previous, request, recent, all_v, last-previous, evidence,
                   last[:len(PATTERNS)]*request[:len(PATTERNS)], negated, conditional,
                   role_stats, len(t), len(segments), overlap,
                   max(evidence_scores), sum(s >= 3 for s in evidence_scores)]
    return np.sign(values)*np.log1p(np.abs(values))


class ResponseFeatures:
    def __init__(self, word_caps=None, char_cap=16000, min_df=3):
        self.word_caps = word_caps or [10000, 10000, 12000, 12000, 8000, 8000, 10000, 12000, 12000, 8000]
        self.char_cap, self.min_df = char_cap, min_df

    def fit(self, rows):
        texts = [text_views(r) for r in rows]
        self.vectors = []
        for i, cap in enumerate(self.word_caps):
            vector = TfidfVectorizer(ngram_range=(1, 3), min_df=self.min_df, max_features=cap,
                                     sublinear_tf=True, dtype=np.float32)
            vector.fit([x[i] or 'emptyviewtoken' for x in texts])
            self.vectors.append(vector)
        self.char = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5),
            max_features=self.char_cap, min_df=self.min_df, sublinear_tf=True, dtype=np.float32)
        self.char.fit([x[3] for x in texts])
        return self

    def transform(self, rows):
        if not rows:
            raise ValueError('Empty feature batch.')
        text = [text_views(r) for r in rows]
        blocks = [v.transform([x[i] or 'emptyviewtoken' for x in text]) for i, v in enumerate(self.vectors)]
        dense = csr_matrix(np.stack([numeric(r) for r in rows]).astype(np.float32))
        sparse = hstack(blocks + [self.char.transform([x[3] for x in text])], format='csr', dtype=np.float32)
        return {'text': sparse, 'rich': hstack([sparse, dense], format='csr', dtype=np.float32),
                'numeric': dense.toarray()}
