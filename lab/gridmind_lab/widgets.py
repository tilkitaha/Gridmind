"""Shared widgets: the battery form (all parameters entered by hand) and a matplotlib canvas."""
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from .charts import new_figure
from .engine.simulation import make_battery

PRESETS = {
    'Thesis battery: 1 MW / 2 MWh': {'energy_mwh': 2.0, 'power_mw': 1.0, 'grid_mw': 1.0, 'min_fraction': 10, 'max_fraction': 90,
                                         'target_fraction': 50, 'eta_ch': 95, 'eta_dis': 95, 'degradation_eur_mwh': 10.0},
    'Grid scale: 10 MW / 40 MWh': {'energy_mwh': 40.0, 'power_mw': 10.0, 'grid_mw': 10.0, 'min_fraction': 5, 'max_fraction': 95,
                                       'target_fraction': 50, 'eta_ch': 94, 'eta_dis': 94, 'degradation_eur_mwh': 8.0},
    'Home battery: 5 kW / 10 kWh': {'energy_mwh': 0.010, 'power_mw': 0.005, 'grid_mw': 0.005, 'min_fraction': 10,
                                        'max_fraction': 95, 'target_fraction': 50, 'eta_ch': 95, 'eta_dis': 95,
                                        'degradation_eur_mwh': 40.0},
}

# field, label, unit, minimum, maximum, decimals, step
FIELDS = [
    ('energy_mwh', 'Energy capacity', 'MWh', 0.001, 10000, 3, 0.5),
    ('power_mw', 'Battery power', 'MW', 0.001, 10000, 3, 0.25),
    ('grid_mw', 'Grid connection limit', 'MW', 0.001, 10000, 3, 0.25),
    ('min_fraction', 'Minimum charge', '%', 0, 100, 1, 1),
    ('max_fraction', 'Maximum charge', '%', 0, 100, 1, 1),
    ('target_fraction', 'Start and end charge', '%', 0, 100, 1, 1),
    ('eta_ch', 'Charging efficiency', '%', 1, 100, 1, 0.5),
    ('eta_dis', 'Discharging efficiency', '%', 1, 100, 1, 0.5),
    ('degradation_eur_mwh', 'Wear cost per MWh moved', 'EUR/MWh', 0, 1000, 2, 1),
]


class BatteryForm(QGroupBox):
    """Every physical parameter is a hand-entered value; the battery is validated on each change."""

    changed = Signal()

    def __init__(self):
        super().__init__('Battery')
        lay = QVBoxLayout(self)
        self.preset = QComboBox()
        self.preset.addItems([*PRESETS, 'Custom'])
        lay.addWidget(self.preset)
        form = QFormLayout()
        self.boxes = {}
        for key, label, unit, lo, hi, dec, step in FIELDS:
            box = QDoubleSpinBox()
            box.setRange(lo, hi)
            box.setDecimals(dec)
            box.setSingleStep(step)
            box.setSuffix(f' {unit}')
            box.setKeyboardTracking(False)
            box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)  # typed; arrow keys and wheel still step
            box.valueChanged.connect(self._edited)
            form.addRow(label, box)
            self.boxes[key] = box
        self.rule_slots = QSpinBox()
        self.rule_slots.setRange(1, 48)
        self.rule_slots.setValue(10)
        self.rule_slots.setSuffix(' slots per side')
        self.rule_slots.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        form.addRow('Threshold rule', self.rule_slots)
        lay.addLayout(form)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.preset.currentTextChanged.connect(self._apply_preset)
        self._loading = False
        self._apply_preset(self.preset.currentText())

    def _apply_preset(self, name):
        if name not in PRESETS:
            return
        self._loading = True
        for key, value in PRESETS[name].items():
            self.boxes[key].setValue(value)
        self._loading = False
        self._edited()

    def _edited(self):
        if self._loading:
            return
        values = self.values()
        matches = [n for n, p in PRESETS.items() if all(abs(self.boxes[k].value() - v) < 1e-9 for k, v in p.items())]
        self.preset.blockSignals(True)
        self.preset.setCurrentText(matches[0] if matches else 'Custom')
        self.preset.blockSignals(False)
        try:
            spec = make_battery(**values)
            usable = spec.energy_mwh * (spec.max_fraction - spec.min_fraction)
            self.status.setObjectName('ok')
            self.status.setText(f'Valid: {usable:.3g} MWh usable, {min(spec.power_mw, spec.grid_mw):.3g} MW, '
                                f'round-trip efficiency {spec.eta_ch * spec.eta_dis * 100:.1f}%')
        except ValueError as e:
            self.status.setObjectName('warn')
            self.status.setText(f'Not a physical battery: {e}')
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.changed.emit()

    def values(self):
        v = {k: b.value() for k, b in self.boxes.items()}
        for k in ('min_fraction', 'max_fraction', 'target_fraction', 'eta_ch', 'eta_dis'):
            v[k] /= 100
        return v

    def battery(self):
        """The validated BESS, or a ValueError with the reason."""
        return make_battery(**self.values())


def swatch(color, size=12):
    """Round colour dot that ties a table row to its line in the charts."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pix)


class Canvas(FigureCanvasQTAgg):
    def __init__(self, height_cm=8):
        self.figure = new_figure(height_cm)
        super().__init__(self.figure)

    def reset(self, height_cm=None):
        self.figure.clear()
        if height_cm:
            self.figure.set_size_inches(self.figure.get_figwidth(), height_cm / 2.54)
        return self.figure
