"""Regressões de cadastro, revisão de números e atalhos da interface."""
import unittest
from copy import deepcopy
from pathlib import Path

from streamlit.testing.v1 import AppTest

from action_grid import (PRESETS, add_preset, case_review, copy_draft, first_available)
import engine
from engine import generate, new_action, new_project
from project_io import dump_project, load_project

APP = str(Path(__file__).resolve().parents[1] / 'app.py')


def initial():
    p = new_project()
    p.update(standard='NBR 8800:2024', families=['ELUN', 'ELSF'],
             g_mode='separate', q_mode='separate')
    return p


def complete():
    p = initial()
    for label in PRESETS:
        p = add_preset(p, label)
    sc = new_action(3)
    sc.update(name='SC', type='OUT', profile='USO1', origin='CASO_3',
              families=p['families'].copy())
    p['actions'].append(sc)
    return p


class Presets(unittest.TestCase):
    def test_exact_cases_families_and_exclusivity(self):
        p = complete()
        self.assertEqual(p, load_project(dump_project(p)))
        actions = {a['case']: a for a in p['actions']}
        self.assertEqual(set(actions), set(range(1, 10)))
        self.assertEqual([actions[i]['type'] for i in range(1, 10)],
                         ['ACO','ADI','OUT','TEM','TEM','VEN','VEN','VEN','VEN'])
        self.assertEqual([actions[i]['name'] for i in range(4, 10)],
                         ['T+', 'T-', 'Vento X+', 'Vento Y+', 'Vento X-', 'Vento Y-'])
        for n in range(4, 10):
            action = actions[n]
            self.assertEqual(action['group'], 1 if n < 6 else 2)
            self.assertEqual(action['compatibility'], 'exclusive')
            self.assertEqual(action['type'], action['profile'])
        r = generate(p)
        self.assertEqual(r.counts, {'ELUN':228, 'ELSF':32})
        vectors = [dict(c.cases) for c in r.combinations]
        self.assertEqual(sum(5 in v for v in vectors), 99)
        for v in vectors:
            self.assertFalse({4,5} <= v.keys())
            self.assertLessEqual(len({6,7,8,9} & v.keys()), 1)
            self.assertNotIn(10, v)

    def test_conflict_in_last_entry_is_atomic_even_for_inactive(self):
        p = initial()
        a = new_action(9)
        a.update(active=False, origin='CASO_9')
        p['actions'].append(a)
        old = deepcopy(p)
        with self.assertRaisesRegex(engine.InputError, '9'):
            add_preset(p, 'Ventos')
        self.assertEqual(p, old)

    def test_existing_groups_and_origins_are_not_reused(self):
        p = initial()
        a = new_action(3)
        a.update(type='OUT', profile='USO1', origin='CASO_5',
                 name='Other', group=1, compatibility='compatible')
        p['actions'].append(a)
        p = add_preset(add_preset(p, 'Temperaturas'), 'Ventos')
        self.assertEqual(len({a['group'] for a in p['actions']}), 3)
        self.assertEqual(len({a['origin'] for a in p['actions']}), 7)
        self.assertTrue(generate(p).combinations)

    def test_copy_draft_and_nonconsecutive_ids(self):
        p = complete()
        source = p['actions'][2]
        original = deepcopy(source)
        draft = copy_draft(source)
        self.assertIsNone(draft['case'])
        self.assertFalse(draft['origin'] or draft['name'])
        draft['roles']['ELUE']='primary'
        self.assertEqual(original,source)
        source.update(case=2147483646, name='T+ (cópia)')
        self.assertEqual(case_review(p['actions'], 9),
                         (['4','10–2147483645'],['2147483646'],['2147483646']))
        self.assertEqual(first_available(p['actions']),4)


class Interface(unittest.TestCase):
    def setUp(self):
        self.at = AppTest.from_file(APP,default_timeout=30).run()

    def button(self, name):
        return next(b for b in self.at.button if b.label==name)

    def click(self,name):
        self.button(name).click().run()
        self.assertFalse(self.at.exception)

    def test_quick_buttons_preserve_case_three_and_detect_conflict(self):
        for label in ('Ventos','CP','Temperaturas','PP'):
            self.at.button(key='quick_'+label).click().run()
            self.assertFalse(self.at.exception)
        p = self.at.session_state['project']
        self.assertEqual(sorted(a['case'] for a in p['actions']), [1,2,4,5,6,7,8,9])
        self.assertEqual(next(x for x in self.at.number_input if x.label=='Número do caso no Robot').value,3)
        self.assertTrue(self.button('Gerar combinações').disabled)
        self.at.button(key='quick_Ventos').click().run()
        self.assertTrue(any('já cadastrados' in e.value for e in self.at.error))
        self.assertEqual(len(self.at.session_state['project']['actions']),8)

    def test_cancel_duplicate_and_protect_previous_result(self):
        self.click('Carregar exemplo didático')
        self.click('Gerar combinações')
        before = dump_project(self.at.session_state['project'])
        self.click('Duplicar ação')
        self.assertFalse(self.at.code)
        self.assertTrue(self.button('Gerar combinações').disabled)
        self.click('Salvar cópia')
        self.assertTrue(any('número do caso' in e.value for e in self.at.error))
        next(x for x in self.at.number_input if x.label=='Número do caso no Robot').set_value(1)
        next(x for x in self.at.text_input if x.label=='Nome do carregamento').set_value('Teste').run()
        self.click('Salvar cópia')
        self.assertTrue(any('já está cadastrado' in e.value for e in self.at.error))
        self.click('Cancelar cópia')
        self.assertEqual(before, dump_project(self.at.session_state['project']))
        self.assertTrue(self.at.code)

    def test_old_copy_gap_limit_and_reset(self):
        p = complete()
        temp = next(a for a in p['actions'] if a['case']==5)
        temp.update(case=10, name='T+ (cópia)', origin='CASO_10')
        p['app_version']='PY04'
        self.at.session_state['project']=load_project(dump_project(p))
        self.at.session_state['revision']+=1
        self.at.run()
        self.assertTrue(any('ausentes' in w.value and '5' in w.value for w in self.at.warning))
        self.assertTrue(any('cópia' in w.value and '10' in w.value for w in self.at.warning))
        self.assertTrue(self.button('Gerar combinações').disabled)
        next(x for x in self.at.number_input if x.label.startswith('Maior número')).set_value(9).run()
        self.assertTrue(self.button('Gerar combinações').disabled)
        self.assertTrue(any('10' in x.value for x in self.at.error))
        self.assertFalse(any(x.label.startswith('Conferi os números') for x in self.at.checkbox))
        self.click('Novo projeto vazio')
        self.assertIsNone(next(x for x in self.at.number_input if x.label.startswith('Maior número')).value)
        self.assertFalse(self.at.exception)

    def test_outside_limit_blocks_shortcut_and_export(self):
        self.click('Carregar exemplo didático')
        self.click('Gerar combinações')
        self.assertTrue(self.at.code)
        next(x for x in self.at.number_input if x.label.startswith('Maior número')).set_value(5).run()
        self.assertFalse(self.at.code)
        self.assertTrue(self.button('Gerar combinações').disabled)
        self.click('Novo projeto vazio')
        next(x for x in self.at.number_input if x.label.startswith('Maior número')).set_value(8).run()
        self.at.button(key='quick_Ventos').click().run()
        self.assertTrue(self.at.error)
        self.assertFalse(self.at.session_state['project']['actions'])


if __name__=='__main__':
    unittest.main()
