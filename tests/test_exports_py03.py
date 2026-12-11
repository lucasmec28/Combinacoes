import unittest
from copy import deepcopy
from io import BytesIO
from decimal import Decimal as D
from zipfile import ZipFile
from pathlib import Path
from unittest.mock import patch
from docx import Document
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
from engine import Combination, FAMILIES, InputError, example_project, generate
from project_io import combination_type, robot_tsv
from excel_export import robot_xlsx
from word_export import coefficient_text, combination_expression, combinations_docx

class ExportTests(unittest.TestCase):
    def test_all_family_types(self):
        for family in FAMILIES:
            self.assertEqual(combination_type(family), 'ELU' if family.startswith('ELU') else 'ELS')
            self.assertEqual(combination_type(family,'en'), 'ULS' if family.startswith('ELU') else 'SLS')
        with self.assertRaises(InputError):combination_type('WRONG')
        with self.assertRaises(InputError):combination_type('ELUN','wrong')
    def test_types_do_not_depend_on_names(self):
        c=Combination('ELS_nome_enganoso','ELUN',((4,D('1.25')),))
        self.assertEqual(robot_tsv([c]),'ELS_nome_enganoso\tELU\t4\t1,25')
        self.assertEqual(robot_tsv([c],False,'en'),'ELS_nome_enganoso\tULS\t4\t1.25')
    def test_xlsx_and_tsv_alignment(self):
        rows=generate(example_project()).combinations
        for language in ('pt','en'):
            ws=load_workbook(BytesIO(robot_xlsx(rows,language)))['ROBOT']
            lines=robot_tsv(rows,type_language=language).splitlines()
            for i,(c,line) in enumerate(zip(rows,lines),1):
                fields=line.split('\t')
                self.assertEqual(fields[:2],[c.name,combination_type(c.family,language)])
                self.assertEqual(ws.cell(i,2).value,fields[1])
                for j,(cid,coef) in enumerate(c.cases):
                    self.assertEqual(int(fields[2+2*j]),cid)
                    self.assertEqual(D(fields[3+2*j].replace(',','.')),coef)
                    self.assertEqual(ws.cell(i,3+2*j).value,cid)
                    self.assertEqual(D(str(ws.cell(i,4+2*j).value)),coef)
    def test_word_exact_precision_and_signs(self):
        c=Combination('X','ELUN',((1,D('1.25')),(9,D('-0.375')),(8,D('0'))),detail=({'case':1,'name':'PP'},{'case':9,'name':'Vento -X'},{'case':8,'name':'SC'}))
        self.assertEqual(combination_expression(c),'1,25PP - 0,375Vento -X')
        self.assertEqual(coefficient_text(D('1')),'1,00')
        self.assertEqual(coefficient_text(D('0.000001')),'0,000001')
        with self.assertRaises(InputError):coefficient_text(D('NaN'))
    def test_word_missing_name_rejected(self):
        with self.assertRaises(InputError):combination_expression(Combination('X','ELUN',((7,D('1')),)))
    def test_word_selected_rows_order_and_no_equations(self):
        rows=[c for c in generate(example_project()).combinations if c.family=='ELSF']
        before=deepcopy(rows)
        data=combinations_docx(rows,'Projeto teste')
        doc=Document(BytesIO(data));strings=[p.text for p in doc.paragraphs]
        self.assertEqual(len(doc.tables),1)
        table=doc.tables[0]
        self.assertEqual(table.cell(0,0).text,'COMBINAÇÕES ELS FREQUENTES (ELSF)')
        self.assertEqual(len(table._tbl.tr_lst[0].tc_lst),1)
        self.assertTrue(table.rows[0]._tr.xpath('./w:trPr/w:tblHeader'))
        self.assertTrue(all(row._tr.xpath('./w:trPr/w:cantSplit') for row in table.rows))
        self.assertEqual(len(table.rows),len(rows)+1)
        for row,c in zip(table.rows[1:],rows,strict=True):
            self.assertEqual([cell.text for cell in row.cells],[c.name, combination_expression(c)])
        self.assertEqual(rows,before)
        self.assertNotIn(FAMILIES['ELUN'],strings)
        self.assertEqual(doc._element.body[-2].tag.rsplit('}',1)[-1], 'p')
        with ZipFile(BytesIO(data)) as z:
            self.assertFalse(any(n.startswith('word/media/') for n in z.namelist()))
            self.assertNotIn(b'oMath',z.read('word/document.xml'))
    def test_word_xml_controls_do_not_break_exports(self):
        c=Combination('X','ELUN',((1,D('1.25')),),detail=({'case':1,'name':'PP\x00teste'},))
        doc=Document(BytesIO(combinations_docx([c],'Projeto\x00teste')))
        self.assertEqual([c.text for c in doc.tables[0].rows[1].cells],['X','1,25PPteste'])
        self.assertIn('Projetoteste',[p.text for p in doc.paragraphs])
    def test_word_families_and_original_names_without_renumbering(self):
        rows=generate(example_project()).combinations
        chosen=[c for c in rows if c.family=='ELUN'][2::4]
        chosen += [c for c in rows if c.family=='ELSF'][2::4]
        data=combinations_docx(chosen,'Projeto teste')
        doc=Document(BytesIO(data))
        self.assertEqual(len(doc.tables),2)
        actual=[]
        for table in doc.tables:
            actual += [tuple(cell.text for cell in row.cells) for row in table.rows[1:]]
        self.assertEqual(actual,[(c.name,combination_expression(c)) for c in chosen])
        for table in doc.tables:
            self.assertEqual(table._tbl.getnext().tag.rsplit('}',1)[-1], 'p')
        self.assertFalse(doc._element.xpath('.//w:pageBreakBefore'))

    def test_word_load_groups_merge_only_their_used_cases(self):
        actions=[
            {'case':1,'group':5,'type':'VEN','name':'VX+'},
            {'case':2,'group':None,'type':'ACO','name':'PP'},
            {'case':3,'group':4,'type':'TEM','name':'T+'},
            {'case':4,'group':5,'type':'VEN','name':'VX-'},
            {'case':5,'group':4,'type':'TEM','name':'T-'},
            {'case':6,'group':None,'type':'EQ','name':'EQ'},
            {'case':7,'group':5,'type':'VEN','name':'VY+'},
        ]
        selected=actions[:6]
        rows=[Combination('ELUN_00017','ELUN',tuple((a['case'],D('1')) for a in selected),
                          detail=tuple(selected))]
        doc=Document(BytesIO(combinations_docx(rows,actions=actions)))
        tbl=doc.tables[0]
        self.assertEqual([[c.text for c in r.cells] for r in tbl.rows],[
            ['Grupo','Carregamento','Sigla'],
            ['—','Peso próprio – estrutura de aço','PP'],
            ['—','Peso próprio – equipamentos','EQ'],
            ['4','Temperatura atmosférica','T+'],
            ['4','Temperatura atmosférica','T-'],
            ['5','Vento','VX+'],
            ['5','Vento','VX-'],
        ])
        self.assertEqual([r.tc_lst[0].vMerge for r in tbl._tbl.tr_lst[1:]],
                         [None,None,'restart','continue','restart','continue'])
        self.assertEqual(doc.tables[1].rows[1].cells[0].text,'ELUN_00017')
        self.assertEqual(doc.tables[1].rows[1].cells[1].text,combination_expression(rows[0]))

    def test_empty_exports(self):
        self.assertEqual(robot_tsv([]),'')
        self.assertTrue(combinations_docx([]))
    def test_app_export_language_and_stale_results(self):
        at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=30).run()
        next(b for b in at.button if b.label=='Carregar exemplo didático').click().run()
        exported = []
        def record(*args, **kwargs):
            data = combinations_docx(*args, **kwargs)
            exported.append(data)
            return data
        with patch('word_export.combinations_docx', side_effect=record) as exporter:
            next(b for b in at.button if b.label=='Gerar combinações').click().run()
            exporter.assert_called()
            exported_rows=exporter.call_args.args[0]
            doc=Document(BytesIO(exported[-1]))
            self.assertEqual(len(doc.tables),1+len({c.family for c in exported_rows}))
            self.assertEqual([c.text for c in doc.tables[0].rows[0].cells],['Grupo','Carregamento','Sigla'])
            actual=[(r.cells[0].text,r.cells[1].text) for t in doc.tables[1:] for r in t.rows[1:]]
            self.assertEqual(actual,[(c.name,combination_expression(c)) for c in exported_rows])
        self.assertFalse(at.exception)
        self.assertIn('\tELU\t',at.code[0].value)
        next(r for r in at.radio if r.label=='Tipo de combinação no Robot').set_value('en').run()
        self.assertIn('\tULS\t',at.code[0].value)
        labels=[b.label for b in at.get('download_button')]
        self.assertIn('Baixar Word para MC (.docx)',labels)
        next(x for x in at.multiselect if x.label=='Famílias a copiar / baixar').set_value(['ELSF']).run()
        self.assertEqual(len(at.code[0].value.splitlines()),10)
        self.assertNotIn('\tULS\t',at.code[0].value)
        next(x for x in at.text_input if x.label=='Projeto').set_value('Projeto alterado').run()
        self.assertFalse(at.code)
        self.assertNotIn('Baixar Word para MC (.docx)',[b.label for b in at.get('download_button')])

if __name__=='__main__':unittest.main()
