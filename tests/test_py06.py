"""Numeração dos casos no próximo clique, inclusive após cadastro manual."""
import unittest
from copy import deepcopy
from itertools import permutations
from pathlib import Path

from streamlit.testing.v1 import AppTest

from action_grid import PRESETS, add_preset, preset_entries
import engine
from engine import new_action, new_project
from project_io import dump_project, load_project


def blank():
    p = new_project()
    p.update(standard='NBR 8800:2024', families=['ELUN', 'ELSF'],
             g_mode='separate', q_mode='separate')
    return p


class Numbering(unittest.TestCase):
    def test_all_shortcut_orders_match_preview(self):
        for order in permutations(PRESETS):
            p = blank()
            for label in order:
                predicted = preset_entries(p, label)
                current = len(p['actions'])
                p = add_preset(p, label)
                self.assertEqual(tuple((a['case'], a['name']) for a in p['actions'][current:]), predicted)
            self.assertEqual([a['case'] for a in p['actions']], list(range(1, 10)))
            self.assertEqual(next(a for a in p['actions'] if a['name']=='SC')['profile'], 'USO1')
            self.assertEqual(len({a['origin'] for a in p['actions']}), 9)

    def test_holes_inactive_and_limits(self):
        p = add_preset(blank(), 'PP')
        a = new_action(9)
        a.update(active=False, name='Futura', type='OUT', profile='USO1', origin='CASO_9')
        p['actions'].append(a)
        original = deepcopy(p)
        with self.assertRaises(engine.InputError):
            add_preset(p, 'Ventos', 12)
        self.assertEqual(p, original)
        q = add_preset(p, 'Ventos', 13)
        self.assertEqual([a['case'] for a in q['actions']], [1, 9, 10, 11, 12, 13])
        a['case'] = 2147483645
        with self.assertRaises(engine.InputError):
            add_preset(p, 'Temperaturas')
        self.assertEqual(add_preset(p, 'SC')['actions'][-1]['case'], 2147483646)

    def test_duplicate_after_import_and_renumbering(self):
        p = add_preset(blank(), 'Temperaturas')
        p['actions'].pop(0)
        p['actions'][0].update(case=10, name='t−')
        q = load_project(dump_project(p))
        with self.assertRaises(engine.InputError):
            add_preset(q, 'Temperaturas')
        self.assertEqual(preset_entries(q, 'SC'), ((11, 'SC'),))


class Interface(unittest.TestCase):
    def setUp(self):
        self.at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'),
                                    default_timeout=30).run()
        self.at.session_state['project'] = blank()
        self.at.session_state['revision'] += 1
        self.at.run()

    def button(self, label):
        return next(b for b in self.at.button if b.label == label)

    def click(self, label):
        button = self.button(label)
        self.assertFalse(button.disabled)
        button.click().run()
        self.assertFalse(self.at.exception)

    def test_two_manual_cases_then_temperatures_and_wind(self):
        self.click('+ PP · 1')
        self.click('+ CP · 2')
        for i in (3, 4):
            next(n for n in self.at.text_input if n.label=='Nome do carregamento').set_value(f'Manual {i}')
            next(n for n in self.at.selectbox if n.label=='Tipo de carregamento').select('OUT').run()
            next(n for n in self.at.selectbox if n.label.startswith('Categoria para')).select('USO1').run()
            self.assertTrue(self.button(f'+ SC · {i}').disabled)
            self.click('Adicionar ao cadastro')
        before = deepcopy(self.at.session_state['project']['actions'])
        self.assertFalse(self.button('+ Ventos · 5 a 8').disabled)
        self.click('+ Temperaturas · 5 a 6')
        limit = next(n for n in self.at.number_input if n.label.startswith('Maior número'))
        limit.set_value(9).run()
        self.assertTrue(self.button('+ Ventos · indisponível').disabled)
        next(n for n in self.at.number_input if n.label.startswith('Maior número')).set_value(10).run()
        self.click('+ Ventos · 7 a 10')
        actions = self.at.session_state['project']['actions']
        self.assertEqual(actions[:4], before)
        self.assertEqual([a['case'] for a in actions], list(range(1, 11)))
        self.assertEqual([a['group'] for a in actions[4:]], [1, 1, 2, 2, 2, 2])

    def test_sc_selected_parameters_and_delete(self):
        self.click('+ PP · 1')
        self.click('+ SC · 2')
        self.click('Parâmetros')
        profile = next(n for n in self.at.selectbox if n.label.startswith('Categoria para'))
        self.assertEqual(profile.value, 'USO1')
        profile.select('USO2').run()
        self.click('Salvar parâmetros')
        self.assertEqual(self.at.session_state['project']['actions'][-1]['profile'], 'USO2')
        self.click('Excluir ação')
        self.assertFalse(self.button('+ SC · 2').disabled)
        self.assertFalse(self.button('+ Temperaturas · 2 a 3').disabled)


if __name__ == '__main__':
    unittest.main()
