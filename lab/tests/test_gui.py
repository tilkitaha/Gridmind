"""Qt pages of GridMind Lab, offscreen."""
import tempfile
import unittest
from pathlib import Path


class GridMindLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_every_chart_template_renders_and_exports(self):
        from gridmind_lab import charts
        with tempfile.TemporaryDirectory() as d:
            for key, (_title, draw, _caption, _source) in charts.TEMPLATES.items():
                fig = charts.new_figure()
                draw(fig)
                png, pdf = charts.export(fig, Path(d), key)
                self.assertGreater(png.stat().st_size, 10_000, key)
                self.assertGreater(pdf.stat().st_size, 5_000, key)

    def test_latex_follows_the_faculty_rules(self):
        from gridmind_lab import charts
        tex = charts.latex_snippet('demo', 'Profit by forecaster.', 'own study')
        self.assertIn('\\caption{Profit by forecaster}', tex)        # no full stop at the end
        self.assertIn('\\figsource{own study}', tex)
        self.assertLess(tex.index('\\includegraphics'), tex.index('\\caption'))   # caption below the figure

    def test_battery_form_validates_hand_entered_values(self):
        from gridmind_lab.widgets import BatteryForm
        form = BatteryForm()
        self.assertEqual(form.battery().energy_mwh, 2.0)
        form.boxes['energy_mwh'].setValue(40)
        self.assertEqual(form.preset.currentText(), 'Custom')
        self.assertEqual(form.battery().energy_mwh, 40)
        form.boxes['min_fraction'].setValue(95)
        with self.assertRaises(ValueError):
            form.battery()
        self.assertIn('Not a physical battery', form.status.text())

    def test_redownloaded_days_are_compared_and_never_replace_existing_files(self):
        import hashlib
        from unittest import mock

        from gridmind_lab import datasource
        good, republished = b'timestamp_utc,value_eur_mwh\n1\n', b'timestamp_utc,value_eur_mwh\n2\n'
        recorded = {'2026-01-01': hashlib.sha256(good).hexdigest(), '2026-01-02': hashlib.sha256(good).hexdigest(),
                    '2026-01-03': hashlib.sha256(good).hexdigest(), '2026-01-04': 'old'}
        with tempfile.TemporaryDirectory() as d:
            new, target = Path(d) / 'new', Path(d) / 'days'
            (new / 'days').mkdir(parents=True)
            target.mkdir()
            (new / 'days' / '2026-01-01.csv').write_bytes(good)
            (new / 'days' / '2026-01-02.csv').write_bytes(republished)
            (new / 'days' / '2026-01-04.csv').write_bytes(republished)
            (target / '2026-01-04.csv').write_bytes(b'original')
            with mock.patch.object(datasource, 'thesis_days', return_value=recorded):
                same, differ, missing, kept = datasource.adopt_redownload(new, target)
            self.assertEqual((same, differ, missing, kept), (['2026-01-01'], ['2026-01-02'], ['2026-01-03'], ['2026-01-04']))
            self.assertEqual((target / '2026-01-04.csv').read_bytes(), b'original')

    def test_window_has_every_page_and_finance_reads_a_period(self):
        import numpy as np

        from gridmind_lab.app import MainWindow
        from gridmind_lab.engine.agents import roster
        from gridmind_lab.engine.simulation import DEFAULT, simulate_day, summarize_period
        w = MainWindow()
        self.assertEqual(list(w.pages), ['Simulation lab', 'Live test', 'Finance', 'Data', 'Experiments',
                                         'Chart studio'])
        rng = np.random.default_rng(0)
        recs = []
        for d in range(1, 4):
            price = 80 + 60 * np.sin(np.linspace(-np.pi / 2, 3 * np.pi / 2, 96)) + rng.normal(0, 10, 96)
            recs.append(simulate_day(f'2026-06-0{d}', price, DEFAULT, fc={'yesterday': price + 5}, roster=roster()))
        fin = w.pages['Finance']
        fin.receive_period({'summary': summarize_period(recs), 'battery': recs[0]['battery'],
                            'first': recs[0]['day'], 'last': recs[-1]['day'], 'days': 3})
        self.assertEqual(fin.agent.currentData(), 'milp_yesterday')       # the best agent, not the ceiling
        self.assertIn('EUR', fin.metrics['npv'].text())
        self.assertIn('scaled to a year', fin.warning.text())
        self.assertGreater(fin.table.rowCount(), 1)
        fin.tabs.setCurrentIndex(1)
        fin._send()                                                       # sensitivity chart to Chart studio
        studio = w.pages['Chart studio']
        self.assertTrue(studio.caption.text().startswith('Sensitivity of the NPV'))
        self.assertIn('Schmidt et al. (2019)', studio.source.text())
        live = w.pages['Live test']
        self.assertRegex(live.gate_text.text(), r'Delivery day \d{4}-\d{2}-\d{2}|live test starts')
        w.close()


if __name__ == '__main__':
    unittest.main()
