"""Investment view of a battery that trades day-ahead: cash flows, NPV, IRR, payback and LCOS.

The trading result comes from the simulation (or the live test) as mean daily energy flows.
The simulated profit already subtracts a wear cost per MWh; here that proxy is replaced by an
explicit lifetime (calendar years or cycle life, whichever ends first) and capacity fade, so
wear is not counted twice. Every input is entered by the user; the defaults are placeholders
to be replaced by cited values.

Sources (cite with the figure or table that uses them):
  NPV, IRR, payback: Brealey, R.A., Myers, S.C., Allen, F. (2020) Principles of Corporate
    Finance, 13th edn, McGraw-Hill Education, New York.
  LCOS: Schmidt, O., Melchior, S., Hawkes, A., Staffell, I. (2019) Projecting the future
    levelized cost of electricity storage technologies, Joule, 3(1), 81-100.
  19% tax rate: standard Polish corporate income tax rate (Ustawa o podatku dochodowym od
    osob prawnych, art. 19).
"""
from dataclasses import asdict, dataclass, replace

import numpy as np

SOURCES = {
    'npv': 'Brealey, Myers and Allen (2020)',
    'lcos': 'Schmidt et al. (2019)',
    'tax': 'Polish CIT Act, art. 19',
}


@dataclass(frozen=True)
class Inputs:
    energy_mwh: float = 2.0
    power_mw: float = 1.0
    capex_eur_per_kwh: float = 250.0          # placeholder: turnkey cost per kWh of capacity
    capex_eur_per_kw: float = 0.0             # placeholder: power-related cost (inverter, connection)
    capex_fixed_eur: float = 0.0              # development, permits, grid connection fee
    om_pct_capex: float = 1.5                 # fixed operation and maintenance, % of CAPEX per year
    fee_eur_per_mwh_charged: float = 0.0      # exchange, network and other charges on bought energy
    fee_eur_per_mwh_discharged: float = 0.0   # exchange and other charges on sold energy
    other_income_eur_per_mw_year: float = 0.0  # e.g. capacity market or reserve payments
    discount_rate_pct: float = 8.0
    tax_rate_pct: float = 19.0
    calendar_life_years: int = 15
    cycle_life: float = 6000.0                # full equivalent cycles (MWh discharged / nominal MWh)
    fade_pct_per_year: float = 2.0            # usable capacity, and so traded energy, lost per year
    margin_change_pct_per_year: float = 0.0   # change of the trading margin per MWh (price spreads)
    end_value_pct_capex: float = 0.0
    days_per_year: float = 365.0

    def capex(self):
        return (self.capex_eur_per_kwh * 1000 * self.energy_mwh + self.capex_eur_per_kw * 1000 * self.power_mw
                + self.capex_fixed_eur)

    def validate(self):
        if self.energy_mwh <= 0 or self.power_mw <= 0 or self.calendar_life_years < 1 or self.cycle_life <= 0:
            raise ValueError('Capacity, power, life and cycle life must be positive')
        if not -100 < self.discount_rate_pct < 100 or not 0 <= self.tax_rate_pct < 100 or not 0 <= self.fade_pct_per_year < 100:
            raise ValueError('Rates must be percentages below 100')


@dataclass(frozen=True)
class Trading:
    """Mean daily flows of one agent (engine.simulation.summarize_period)."""
    charged_mwh: float
    discharged_mwh: float
    charge_cost_eur: float
    discharge_revenue_eur: float

    @classmethod
    def from_summary(cls, row):
        return cls(row['charged_mwh_per_day'], row['discharged_mwh_per_day'],
                   row['charge_cost_eur_per_day'], row['discharge_revenue_eur_per_day'])


def lifetime(inp, trade):
    """Years until the calendar life or the cycle life ends, and full equivalent cycles per year."""
    cycles = trade.discharged_mwh * inp.days_per_year / inp.energy_mwh
    by_cycles = int(inp.cycle_life // cycles) if cycles > 0 else inp.calendar_life_years
    return max(1, min(inp.calendar_life_years, by_cycles)), cycles


def cash_flows(inp, trade):
    """Year-by-year table, year 0 = investment."""
    inp.validate()
    years, cycles = lifetime(inp, trade)
    capex, r, tax = inp.capex(), inp.discount_rate_pct / 100, inp.tax_rate_pct / 100
    fade, change, d = 1 - inp.fade_pct_per_year / 100, 1 + inp.margin_change_pct_per_year / 100, inp.days_per_year
    depreciation = capex / years
    rows = [{'year': 0, 'capex': capex, 'cash_flow': -capex, 'discounted': -capex}]
    for t in range(1, years + 1):
        energy = fade ** (t - 1)
        margin = (trade.discharge_revenue_eur - trade.charge_cost_eur) * d * energy * change ** (t - 1)
        fees = (inp.fee_eur_per_mwh_charged * trade.charged_mwh + inp.fee_eur_per_mwh_discharged * trade.discharged_mwh) * d * energy
        other = inp.other_income_eur_per_mw_year * inp.power_mw
        om = inp.om_pct_capex / 100 * capex
        ebitda = margin - fees + other - om
        taxes = max(0.0, tax * (ebitda - depreciation))          # no loss carry-forward
        end = inp.end_value_pct_capex / 100 * capex if t == years else 0.0
        cf = ebitda - taxes + end
        rows.append({'year': t, 'trading_margin': margin, 'fees': fees, 'other_income': other, 'om': om,
                     'ebitda': ebitda, 'depreciation': depreciation, 'tax': taxes, 'end_value': end,
                     'cash_flow': cf, 'discounted': cf / (1 + r) ** t,
                     'charged_mwh': trade.charged_mwh * d * energy, 'discharged_mwh': trade.discharged_mwh * d * energy,
                     'charge_cost': trade.charge_cost_eur * d * energy})
    return rows, years, cycles


def npv(flows, rate):
    return float(sum(cf / (1 + rate) ** t for t, cf in enumerate(flows)))


def irr(flows):
    """Rate with NPV = 0 by bisection; None when the flows never change sign."""
    lo, hi = -0.99, 10.0
    f_lo, f_hi = npv(flows, lo), npv(flows, hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = npv(flows, mid)
        if f_lo * f_mid <= 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def payback(values):
    """Years until the cumulative value turns non-negative, interpolated; None if it never does."""
    cum = np.cumsum(values)
    for t in range(1, len(cum)):
        if cum[t] >= 0:
            return t - 1 + (-cum[t - 1]) / (cum[t] - cum[t - 1]) if cum[t] != cum[t - 1] else float(t)
    return None


def lcos(inp, rows):
    """EUR per MWh discharged over the life, charging cost included (Schmidt et al., 2019)."""
    r = inp.discount_rate_pct / 100
    cost = rows[0]['capex'] + sum((x['om'] + x['fees'] + x['charge_cost']) / (1 + r) ** x['year'] for x in rows[1:])
    cost -= rows[-1]['end_value'] / (1 + r) ** rows[-1]['year']
    energy = sum(x['discharged_mwh'] / (1 + r) ** x['year'] for x in rows[1:])
    return cost / energy if energy else float('inf')


def evaluate(inp, trade):
    rows, years, cycles = cash_flows(inp, trade)
    flows = [x['cash_flow'] for x in rows]
    rate = irr(flows)
    revenue_per_mwh = trade.discharge_revenue_eur / trade.discharged_mwh if trade.discharged_mwh else float('nan')
    return {
        'inputs': asdict(inp), 'trading_per_day': asdict(trade), 'capex_eur': inp.capex(),
        'life_years': years, 'cycles_per_year': cycles, 'life_limited_by': 'cycles' if years < inp.calendar_life_years else 'calendar',
        'npv_eur': npv(flows, inp.discount_rate_pct / 100), 'irr_pct': None if rate is None else 100 * rate,
        'payback_years': payback(flows), 'discounted_payback_years': payback([x['discounted'] for x in rows]),
        'lcos_eur_per_mwh': lcos(inp, rows), 'sale_price_eur_per_mwh': revenue_per_mwh,
        'break_even_capex_eur_per_kwh': break_even_capex(inp, trade), 'years': rows,
    }


def project_npv(inp, trade):
    return npv([x['cash_flow'] for x in cash_flows(inp, trade)[0]], inp.discount_rate_pct / 100)


def scaled_margin(trade, k):
    """The same energy flows with the trading margin (revenue minus charging cost) times k."""
    margin = trade.discharge_revenue_eur - trade.charge_cost_eur
    return replace(trade, discharge_revenue_eur=trade.charge_cost_eur + k * margin)


def break_even_capex(inp, trade):
    """Energy CAPEX (EUR/kWh) at which NPV = 0, other inputs unchanged; None outside 0-5000."""
    def f(c):
        return project_npv(replace(inp, capex_eur_per_kwh=c), trade)

    lo, hi = 0.0, 5000.0
    if f(lo) < 0 or f(hi) > 0:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return (lo + hi) / 2


SENSITIVITY = [
    ('CAPEX ±20%', 'capex_eur_per_kwh', lambda v: (v * 0.8, v * 1.2)),
    ('Trading margin ±20%', None, None),
    ('Discount rate ±2 pp', 'discount_rate_pct', lambda v: (v - 2, v + 2)),
    ('O&M ±50%', 'om_pct_capex', lambda v: (v * 0.5, v * 1.5)),
    ('Capacity fade 0% / doubled', 'fade_pct_per_year', lambda v: (0.0, v * 2)),
    ('Calendar life ±3 years', 'calendar_life_years', lambda v: (v + 3, max(1, v - 3))),
]


def sensitivity(inp, trade):
    """NPV when one input moves to its favourable and unfavourable value, the others fixed."""
    base = project_npv(inp, trade)
    out = []
    for label, field, move in SENSITIVITY:
        if field is None:
            low, high = (project_npv(inp, scaled_margin(trade, k)) for k in (0.8, 1.2))
        else:
            a, b = move(getattr(inp, field))
            if field == 'calendar_life_years':
                a, b = int(a), int(b)
            low, high = (project_npv(replace(inp, **{field: v}), trade) for v in (a, b))
        out.append({'label': label, 'low': min(low, high), 'high': max(low, high)})
    return base, sorted(out, key=lambda x: x['high'] - x['low'])
