"""Agents: one definition for the simulation lab and for the live paper-trading test.

At the day-ahead gate (12:00 Warsaw on D-1) the prices up to and including D-1 are known.
A forecaster turns them into 96 quarter-hour prices for D; an agent turns a forecast into a
96-step power schedule (+ charge, - discharge, MW). The schedule is fixed before the
realized prices of D exist and is scored against them afterwards. Because simulation and
live use these same functions, a live result and a backtest result mean the same thing.

The perfect-foresight ceiling is not an agent: it needs the realized prices and is only a bound.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from gridmind_research.polish_forecast import lear as lear_forecast
from gridmind_research.polish_forecast import profile as profile_forecast
from gridmind_research.polish_market import BESS, optimize_schedule

DEFAULT = BESS()
T = 96

FORECASTS = {
    'lear': ('LEAR', 'needs 56 past days that each have their D-1, D-2, D-3 and D-7 prices, and those four days for D'),
    'profile': ('7-day average', 'needs all 7 days before D'),
    'yesterday': ("yesterday's prices", 'needs the prices of D-1'),
}


def forecasts(history, day, lear_cache=None):
    """Every forecast available at the gate for `day`, built only from history rows before `day`.

    lear_cache: the walk-forward LEAR forecasts recorded in the repository for the development
    days; they come from the same lear() call, cached because it takes seconds per day.
    """
    day = pd.Timestamp(day)
    hist = history.loc[history.index < day]
    out = {}
    if lear_cache is not None and day in lear_cache.index:
        out['lear'] = lear_cache.loc[day].to_numpy(float)
    else:
        f = lear_forecast(hist, day)
        if f is not None:
            out['lear'] = np.asarray(f, float)
    recent = hist.loc[hist.index >= day - pd.Timedelta(days=7)]
    if len(recent) == 7:
        out['profile'] = np.asarray(profile_forecast(hist, day, 7), float)
    if day - pd.Timedelta(days=1) in hist.index:
        out['yesterday'] = hist.loc[day - pd.Timedelta(days=1)].to_numpy(float)
    return out


@dataclass(frozen=True)
class Agent:
    key: str
    label: str
    group: str          # optimiser | learned | rule
    method: str         # milp | ppo | rule | idle
    forecast: str | None
    param: object = None   # the PPO policy, or the threshold rule's slots per side


def roster(policies=None, rule_slots=10):
    """The agents of the thesis, in display order."""
    agents = [Agent('milp_lear', 'MILP · LEAR forecast', 'optimiser', 'milp', 'lear'),
              Agent('milp_profile', 'MILP · 7-day average', 'optimiser', 'milp', 'profile'),
              Agent('milp_yesterday', "MILP · yesterday's prices", 'optimiser', 'milp', 'yesterday')]
    for key, policy in sorted((policies or {}).items()):
        agents.append(Agent(key, f'PPO seed {key.split("_")[1]} · LEAR', 'learned', 'ppo', 'lear', policy))
    agents += [Agent('rule', f'Threshold rule ({rule_slots} slots) · LEAR', 'rule', 'rule', 'lear', rule_slots),
               Agent('idle', 'Do nothing', 'rule', 'idle', None)]
    return agents


class Unavailable(Exception):
    """The agent cannot decide for this day; the message says why."""


def project(spec, energy, power, steps_left):
    """Clip requested AC power to power, energy limits and end-of-day reachability."""
    p = min(spec.power_mw, spec.grid_mw)
    e_min, e_max = spec.energy_mwh * spec.min_fraction, spec.energy_mwh * spec.max_fraction
    e0 = spec.energy_mwh * spec.target_fraction
    up, down = p * spec.eta_ch * spec.dt_hours, p * spec.dt_hours / spec.eta_dis
    low = max(e_min, e0 - (steps_left - 1) * up)
    high = min(e_max, e0 + (steps_left - 1) * down)
    delta = power * spec.eta_ch * spec.dt_hours if power >= 0 else power * spec.dt_hours / spec.eta_dis
    delta = min(max(delta, max(-down, low - energy)), min(up, high - energy))
    ac = delta / (spec.eta_ch * spec.dt_hours) if delta >= 0 else delta * spec.eta_dis / spec.dt_hours
    return energy + delta, ac


def milp(spec, forecast):
    s = optimize_schedule(np.asarray(forecast, float), spec)
    power = np.asarray(s['charge_mw']) - np.asarray(s['discharge_mw'])
    return {'power': power.tolist(), 'soc': np.asarray(s['energy_mwh']).tolist()}


def rule(spec, forecast, k):
    """Full power in the k cheapest forecast quarter-hours, full discharge in the k dearest."""
    p = min(spec.power_mw, spec.grid_mw)
    order = np.argsort(forecast, kind='stable')
    want = np.zeros(T)
    want[order[:k]], want[order[len(order) - k:]] = p, -p
    energy, power, soc = spec.energy_mwh * spec.target_fraction, [], []
    for t in range(T):
        energy, ac = project(spec, energy, want[t], T - t)
        power.append(ac)
        soc.append(energy)
    return {'power': power, 'soc': soc}


def ppo(policy, forecast):
    """Deterministic PPO policy on the thesis battery; its own actions drive its state, prices do not."""
    import torch

    from gridmind_research.polish_rl import E0, observe
    from gridmind_research.polish_rl import project as thesis_project

    energy, power, soc, clipped = np.array([E0]), [], [], []
    for t in range(T):
        x = torch.as_tensor(observe(np.asarray(forecast, float)[None, :], energy, t))
        with torch.no_grad():
            request = float(policy.power(policy.distribution(x).mean).numpy()[0])
        energy, ac = thesis_project(energy, np.array([request]), T - t)
        power.append(float(ac[0]))
        soc.append(float(energy[0]))
        clipped.append(bool(abs(request - ac[0]) > 1e-8))
    return {'power': power, 'soc': soc, 'clipped': clipped}


def decide(agent, spec, fc):
    """The agent's schedule for one day from the forecasts known at the gate, or Unavailable."""
    if agent.method == 'idle':
        e0 = spec.energy_mwh * spec.target_fraction
        return {'power': [0.0] * T, 'soc': [e0] * T}
    if agent.forecast not in fc:
        raise Unavailable(f'no {FORECASTS[agent.forecast][0]} forecast yet: {FORECASTS[agent.forecast][1]}')
    forecast = fc[agent.forecast]
    if agent.method == 'milp':
        return milp(spec, forecast)
    if agent.method == 'rule':
        return rule(spec, forecast, agent.param)
    if spec != DEFAULT:
        raise Unavailable('trained for the 1 MW / 2 MWh thesis battery only')
    return ppo(agent.param, forecast)


def step_eur(spec, power, price):
    """Realized EUR per quarter-hour: sell on discharge, buy on charge, wear on both."""
    power, price = np.asarray(power, float), np.asarray(price, float)
    return ((-price * power - spec.degradation_eur_mwh * np.abs(power)) * spec.dt_hours).tolist()


def ceiling(spec, price):
    """Perfect-foresight bound: the MILP schedule on the realized prices themselves."""
    return milp(spec, price)
