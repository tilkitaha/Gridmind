"""The thesis test protocol as the app must respect it: reserved windows and registered checkpoints.

Prices inside the candidate test window (July-August 2026) and the fallback window
(September-October 2026) are never downloaded or read by the app.
"""
import hashlib
import json

import pandas as pd

from ..config import REPO

PROTOCOL = REPO / 'configs' / 'polish_test_protocol.json'


def protocol():
    return json.loads(PROTOCOL.read_text(encoding='utf-8'))


def protocol_frozen():
    return str(protocol().get('status', '')).startswith('FROZEN')


def reserved_windows():
    p = protocol()
    windows = [tuple(p['candidate_test'])]
    if 'fallback_test' in p:
        windows.append(tuple(p['fallback_test']['window']))
    return [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in windows]


def refuse_reserved(first, last):
    """Raise when [first, last] touches a reserved window."""
    for start, end in reserved_windows():
        if pd.Timestamp(first) <= end and pd.Timestamp(last) >= start:
            raise PermissionError(f'{start.date()} to {end.date()} is reserved by the test protocol; '
                                  'GridMind Lab does not read it')


def live_start():
    """First day after every reserved window."""
    return max(end for _, end in reserved_windows()) + pd.Timedelta(days=1)


def load_policies():
    """The five PPO checkpoints registered in the protocol, each verified by its SHA-256."""
    import torch

    from gridmind_research.polish_rl import PPO, Policy

    policies = {}
    for rel, expected in protocol()['treatment_checkpoints'].items():
        path = REPO / rel
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Checkpoint {rel} does not match the protocol hash')
        saved = torch.load(path, weights_only=True, map_location='cpu')
        policy = Policy(PPO['hidden'])
        policy.load_state_dict(saved['state_dict'])
        policy.eval()
        policies[f"ppo_{saved['seed']}"] = policy
    return policies
