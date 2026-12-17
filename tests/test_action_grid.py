from copy import deepcopy
import unittest

from action_grid import apply_rows, table_rows, TYPE_LABELS
from engine import example_project, generate, InputError
from project_io import dump_project, load_project


class GridTests(unittest.TestCase):
    def setUp(self):
        self.p = example_project()
        self.rows = table_rows(self.p)

    def test_unedited_table_keeps_project_and_generation(self):
        project, pending = apply_rows(self.p, self.rows)
        self.assertEqual(project, self.p)
        self.assertFalse(pending)
        self.assertEqual(generate(project).combinations, generate(self.p).combinations)

    def test_case_name_and_group_updates_preserve_linkage_and_json(self):
        self.rows[2].update(Caso=13, Nome="Vento editado", Grupo=2, Relação="Compatíveis")
        p, pending = apply_rows(self.p, self.rows)
        a = p["actions"][2]
        self.assertEqual((a["case"], a["name"], a["group"], a["compatibility"]),
                         (13, "Vento editado", 2, "compatible"))
        self.assertEqual(a["origin"], self.p["actions"][2]["origin"])
        self.assertFalse(pending)
        self.assertEqual(p, load_project(dump_project(p)))
        combos = generate(p).combinations
        self.assertTrue(any(13 in dict(c.cases) for c in combos))
        self.assertFalse(any(3 in dict(c.cases) for c in combos))

    def test_type_switch_does_not_guess_psi(self):
        self.rows[2]["Tipo"] = TYPE_LABELS["OUT"]
        candidate, pending = apply_rows(self.p, self.rows)
        self.assertEqual(pending, [3])
        self.assertIsNone(candidate["actions"][2]["profile"])
        with self.assertRaisesRegex(InputError, "perfil psi"):
            generate(candidate)
        self.rows[2]["Tipo"] = TYPE_LABELS["TEM"]
        candidate, pending = apply_rows(self.p, self.rows)
        self.assertFalse(pending)
        self.assertEqual(candidate["actions"][2]["profile"], "TEM")

    def test_duplicate_invalid_group_and_blank_name_are_atomic(self):
        old = deepcopy(self.p)
        for col, value, msg in [('Caso', 2, 'repetido'), ('Grupo', 1.5, 'inteiro'),
                                ('Relação', 'Compatíveis', 'mistura'), ('Nome', ' ', 'nome')]:
            r = deepcopy(self.rows);r[2][col]=value
            with self.subTest(col=col), self.assertRaisesRegex(InputError,msg):
                apply_rows(self.p,r)
            self.assertEqual(self.p,old)

    def test_clearing_group_also_clears_relation(self):
        self.rows[2]["Grupo"] = None
        p,_ = apply_rows(self.p,self.rows)
        self.assertIsNone(p["actions"][2]["group"])
        self.assertIsNone(p["actions"][2]["compatibility"])

    def test_existing_custom_preserved_when_editing_another_field(self):
        a = self.p["actions"][0]
        a.update(type="CUSTOM", custom={"standard":self.p["standard"],"nature":"G direta",
                 "gamma":["1.25","1","1.15","1","1.1","1"],"psi":[0,0,0],"source":"critério do exemplo"})
        rows=table_rows(self.p);rows[0]["Nome"]="G manual"
        p,_=apply_rows(self.p,rows)
        self.assertEqual(p["actions"][0]["custom"],a["custom"])

    def test_nav_keys(self):
        from pathlib import Path
        from streamlit.testing.v1 import AppTest
        at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py")).run()
        next(x for x in at.button if x.label=="Gerar combinações").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["primary_tab"],"02 · Gerar e copiar")
        next(x for x in at.button if x.label=="Carregar exemplo didático").click().run()
        next(x for x in at.button if x.label=="Gerar combinações").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["primary_tab"],"02 · Gerar e copiar")
        self.assertEqual(at.metric[0].value,"50")

    def test_grid_submit_drives_saved_actions_and_new_tsv(self):
        import json
        from pathlib import Path
        from streamlit.testing.v1 import AppTest
        at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py")).run()
        next(x for x in at.button if x.label=="Carregar exemplo didático").click().run()
        next(x for x in at.button if x.label=="Gerar combinações").click().run()
        table=next(x for x in at.dataframe if (x.key or "").startswith("action_grid_"))
        state=at._tree.get_widget_states()
        edit=json.dumps({
            "edited_rows":{"2":{"Caso":13, "Nome":"Novo vento", "Tipo":TYPE_LABELS["TEM"],
                                "Grupo":2, "Relação":"Compatíveis"}},
            "added_rows":[], "deleted_rows":[],
        })
        state.widgets.add(id=table.proto.id, string_value=edit)
        at._run(state)
        self.assertTrue(next(x for x in at.button if x.label=="Gerar combinações").disabled)
        self.assertFalse(at.code)
        next(x for x in at.button if x.label=="Salvar alterações da tabela").click()
        state=at._tree.get_widget_states()
        state.widgets.add(id=table.proto.id, string_value=edit)
        at._run(state)
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        self.assertFalse(at.code)
        a=at.session_state["project"]["actions"][2]
        self.assertEqual((a["case"],a["name"],a["type"],a["profile"],a["group"],a["compatibility"]),
                         (13,"Novo vento","TEM","TEM",2,"compatible"))
        self.assertTrue(next(x for x in at.button if x.label=="Gerar combinações").disabled)
        next(x for x in at.checkbox if x.label.startswith("Conferi os números")).check().run()
        next(x for x in at.button if x.label=="Gerar combinações").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["primary_tab"],"02 · Gerar e copiar")
        self.assertTrue(any("13" in line.split("\t")[2::2] for line in at.code[0].value.splitlines()))
