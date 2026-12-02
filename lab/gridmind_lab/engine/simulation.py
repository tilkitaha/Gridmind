"""Simulation: every agent on one delivery day, for any battery the user enters.

Schedules come from engine.agents (the same code the live test commits); profit is always
scored at realized prices. A record per day holds every agent's power, stored energy and
EUR per quarter-hour; summarize_period adds the energy flows the finance page needs.
"""
import numpy as np

from gridmind_research.polish_market import BESS

from . import agents as ag

DEFAULT, T = ag.DEFAULT, ag.T


def make_battery(**values):
    """BESS from user values; raises ValueError with the reason when they are not physical."""
    spec = BESS(**{k: float(v) for k, v in values.items()})
    spec.validate()
    return spec


def _entry(spec, label, group, schedule, price):
    steps = ag.step_eur(spec, schedule['power'], price)
    return {'label': label, 'group': group, 'available': True, **schedule,
            'step_eur': steps, 'total_eur': float(np.sum(steps))}


def simulate_day(day, price, spec=DEFAULT, fc=None, roster=None, mode='lab'):
    """All agents on one day. fc: forecasts known at the gate (engine.agents.forecasts)."""
    price = np.asarray(price, dtype=float)
    if price.shape != (T,) or not np.isfinite(price).all():
        raise ValueError('Expected 96 finite realized prices')
    spec.validate()
    fc = fc or {}
    out = {'ceiling': _entry(spec, 'Perfect foresight (ceiling)', 'bound', ag.ceiling(spec, price), price)}
    for agent in roster if roster is not None else ag.roster():
        try:
            out[agent.key] = _entry(spec, agent.label, agent.group, ag.decide(agent, spec, fc), price)
        except ag.Unavailable as e:
            out[agent.key] = {'label': agent.label, 'group': agent.group, 'available': False, 'reason': str(e)}
    return {
        'day': str(day)[:10], 'mode': mode, 'price': price.tolist(),
        'forecast': {k: list(map(float, v)) for k, v in fc.items()},
        'battery': {k: getattr(spec, k) for k in spec.__dataclass_fields__},
        'agents': out,
    }


def energy_flows(record, key):
    """MWh charged and discharged, EUR paid for charging, EUR earned discharging, EUR of wear."""
    a, price, dt = record['agents'][key], np.asarray(record['price']), record['battery']['dt_hours']
    power = np.asarray(a['power'])
    ch, dis = np.clip(power, 0, None) * dt, np.clip(-power, 0, None) * dt
    return {'charged_mwh': float(ch.sum()), 'discharged_mwh': float(dis.sum()),
            'charge_cost_eur': float((price * ch).sum()), 'discharge_revenue_eur': float((price * dis).sum()),
            'wear_eur': float(record['battery']['degradation_eur_mwh'] * (ch + dis).sum())}


def summarize_period(records):
    """Per agent: mean EUR/day, share of the bound, losing days and mean daily energy flows."""
    rows = {}
    for key in records[0]['agents']:
        used = [r for r in records if r['agents'][key]['available']]
        label = records[0]['agents'][key]['label']
        if not used:
            rows[key] = {'label': label, 'available': False, 'reason': records[0]['agents'][key].get('reason', '')}
            continue
        vals = np.array([r['agents'][key]['total_eur'] for r in used])
        bound = np.array([r['agents']['ceiling']['total_eur'] for r in used])
        flows = [energy_flows(r, key) for r in used]
        rows[key] = {'label': label, 'available': True, 'days': len(used), 'eur_per_day': float(vals.mean()),
                     'share_of_bound_pct': float(100 * vals.sum() / bound.sum()) if bound.sum() else float('nan'),
                     'losing_days': int((vals < -1e-9).sum()),
                     **{f'{k}_per_day': float(np.mean([f[k] for f in flows])) for k in flows[0]}}
    return rows
