"""Tabelas editáveis de combinações para memória de cálculo."""
from io import BytesIO
from decimal import Decimal
import re
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, Twips, RGBColor
from engine import InputError, TYPES
from project_io import combination_type


def word_text(value):
    """Remove apenas caracteres impossíveis em XML1.0; preserva texto Unicode."""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', '', str(value))


def coefficient_text(value):
    """No mínimo duas casas, sem arredondar precisão adicional do motor."""
    value = Decimal(str(value))
    if not value.is_finite():
        raise InputError('Coeficiente não finito na exportação Word.')
    text = format(abs(value), 'f')
    if '.' not in text:
        text += '.00'
    else:
        integer, fraction = text.split('.')
        text = integer + '.' + fraction.rstrip('0').ljust(2, '0')
    return text.replace('.', ',')


def combination_expression(combination):
    names = {int(d['case']): str(d['name']) for d in combination.detail}
    terms = []
    for case, raw in combination.cases:
        if case not in names:
            raise InputError(f'Nome do caso {case} ausente na combinação {combination.name}.')
        coefficient = Decimal(str(raw))
        if coefficient == 0:
            continue
        name = ' '.join(word_text(names[case]).split())
        if not name:
            raise InputError(f'Nome do caso {case} vazio.')
        term = coefficient_text(coefficient) + name
        if not terms:
            terms.append(('-' if coefficient < 0 else '') + term)
        else:
            terms.append((' - ' if coefficient < 0 else ' + ') + term)
    return ''.join(terms) or '0'


WORD_LAYOUT = "native-tables-2"
_TABLE_TITLES = {
    'ELUN': 'ELU NORMAIS',
    'ELUE': 'ELU ESPECIAIS',
    'ELUC': 'ELU DE CONSTRUÇÃO',
    'ELUX': 'ELU EXCEPCIONAIS',
    'ELSR': 'ELS RARAS',
    'ELSF': 'ELS FREQUENTES',
    'ELSQP': 'ELS QUASE PERMANENTES',
}


def _word_element(tag, **attributes):
    node = OxmlElement(f'w:{tag}')
    for name, value in attributes.items():
        node.set(qn(f'w:{name}'), str(value))
    return node


def _cell_text(cell, text, *, center=False, bold=False):
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    fmt = paragraph.paragraph_format
    fmt.space_before = fmt.space_after = Pt(0)
    fmt.line_spacing = 1.0
    run = paragraph.add_run(text)
    run.font.name = 'Arial'
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0, 0, 0)
    if bold:
        run.bold = True
        fmt.keep_with_next = True


def _new_table(doc, widths):
    table = doc.add_table(rows=1, cols=len(widths))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for col, width in zip(table.columns, widths):
        col.width = width
    props = table._tbl.tblPr
    props.find(qn('w:tblW')).set(qn('w:w'), '5000')
    props.find(qn('w:tblW')).set(qn('w:type'), 'pct')
    borders = _word_element('tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        borders.append(_word_element(side, val='single', sz=4, space=0, color='000000'))
    props.insert_element_before(borders, 'w:tblLayout', 'w:tblLook')
    margins = _word_element('tblCellMar')
    for side, size in (('top', 10), ('left', 90), ('bottom', 10), ('right', 90)):
        margins.append(_word_element(side, w=size, type='dxa'))
    props.insert_element_before(margins, 'w:tblLook')
    return table


_LOAD_LABELS = {
    'ACO': 'Peso próprio – estrutura de aço', 'EQ': 'Peso próprio – equipamentos',
    'PRE': 'Peso próprio – pré-moldados', 'MAD': 'Peso próprio – madeira',
    'ADI': 'Elementos industrializados com adições in loco',
    'RET': 'Retração e recalques de apoio', 'PRO': 'Protensão',
    'TEM': 'Temperatura atmosférica', 'TRU': 'Ação truncada por dispositivo físico',
    'OUT': 'Outras ações variáveis', 'EXC': 'Ação excepcional',
    'CUSTOM': 'Ação personalizada',
}


def _load_table(doc, actions, used_cases):
    listed = [a for a in actions if a.get('active', True) and a['case'] in used_cases]
    if not listed:
        return
    groups = {}
    for action in listed:
        group = action.get('group')
        # Ações sem grupo não são um grupo comum.
        key = ('group', group) if group else ('case', action['case'])
        groups.setdefault(key, []).append(action)
    widths = (Twips(1470), Twips(5970), Twips(2470))
    table = _new_table(doc, widths)
    header = table.rows[0]
    header._tr.get_or_add_trPr().append(_word_element('cantSplit'))
    header._tr.get_or_add_trPr().append(_word_element('tblHeader'))
    for cell, width, label, center in zip(header.cells, widths, ('Grupo', 'Carregamento', 'Sigla'), (True, False, True)):
        cell.width = width
        _cell_text(cell, label, center=center, bold=True)
        cell._tc.get_or_add_tcPr().insert_element_before(
            _word_element('shd', val='clear', color='auto', fill='D9D9D9'), 'w:vAlign')
    for (kind, value), entries in sorted(groups.items(), key=lambda it: (it[0][0] != 'case', it[0][1])):
        for i, action in enumerate(entries):
            row = table.add_row()
            row._tr.get_or_add_trPr().append(_word_element('cantSplit'))
            group_cell, desc, sigla = row.cells
            if kind == 'group':
                # Mesclagem nativa: início na primeira linha, continuação apenas neste grupo.
                if len(entries) > 1:
                    group_cell._tc.vMerge = 'restart' if i == 0 else 'continue'
                if i == 0:
                    _cell_text(group_cell, str(value), center=True)
            else:
                _cell_text(group_cell, '—', center=True)
            code = action.get('type')
            label = _LOAD_LABELS.get(code) or TYPES.get(code, {}).get('label') or '—'
            _cell_text(desc, word_text(label))
            _cell_text(sigla, ' '.join(word_text(action['name']).split()), center=True)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def _combination_table(doc, family, rows):
    widths = (Twips(2236), Twips(7674))
    table = _new_table(doc, widths)
    row = table.rows[0]
    for cell, width in zip(row.cells, widths):
        cell.width = width
    header = row.cells[0].merge(row.cells[1])
    _cell_text(header, f'COMBINAÇÕES {_TABLE_TITLES[family]} ({family})', center=True, bold=True)
    header._tc.get_or_add_tcPr().insert_element_before(
        _word_element('shd', val='clear', color='auto', fill='D9D9D9'), 'w:vAlign')
    row._tr.get_or_add_trPr().append(_word_element('cantSplit'))
    row._tr.get_or_add_trPr().append(_word_element('tblHeader'))
    for combination in rows:
        row = table.add_row()
        row._tr.get_or_add_trPr().append(_word_element('cantSplit'))
        name, expression = row.cells
        _cell_text(name, word_text(combination.name), center=True)
        _cell_text(expression, combination_expression(combination))


def combinations_docx(combinations, project_name='', *, actions=()):
    """Cria uma tabela por família selecionada, sem mudar nomes ou fatores."""
    tables = {}
    used_cases = set()
    for combination in combinations:
        combination_type(combination.family)
        tables.setdefault(combination.family, []).append(combination)
        used_cases.update(case for case, coefficient in combination.cases if coefficient != 0)
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin, section.bottom_margin = Twips(782), Twips(822)
    section.left_margin, section.right_margin = Twips(1123), Twips(873)
    section.footer_distance = Twips(312)
    normal = doc.styles['Normal']
    normal.font.name = 'Arial'
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.0
    title = doc.styles['Title']
    title.font.name = 'Arial'
    title.font.color.rgb = RGBColor(0, 0, 0)
    title.font.size = Pt(16)
    for border in list(title.element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
    doc.add_paragraph('Combinações de carregamento', 'Title').paragraph_format.keep_with_next = True
    if project_name:
        doc.add_paragraph(word_text(project_name)).paragraph_format.keep_with_next = True
    if tables:
        if actions:
            intro = doc.add_paragraph('Carregamentos considerados nas combinações selecionadas')
            intro.paragraph_format.keep_with_next = True
            _load_table(doc, actions, used_cases)
        for family, rows in tables.items():
            _combination_table(doc, family, rows)
            # Enter real entre as tabelas, sem quebra de página forçada.
            doc.add_paragraph().paragraph_format.space_after = Pt(0)
    else:
        doc.add_paragraph('Nenhuma combinação selecionada.')
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    label = footer.add_run('Página ')
    label.font.size = Pt(8)
    field = _word_element('fldSimple', instr='PAGE')
    footer._p.append(field)
    doc.core_properties.title = 'Combinações de carregamento'
    doc.core_properties.author = 'LRO Engenharia'
    doc.core_properties.subject = 'Tabelas de combinações para memória de cálculo'
    output = BytesIO()
    doc.save(output)
    return output.getvalue()
