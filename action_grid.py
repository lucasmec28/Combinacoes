"""Adaptador da tabela editável. Não altera critérios do gerador."""
from copy import deepcopy
import math
import re
from numbers import Real

from engine import (GAMMA, TYPES, MAX_ACTIONS, InputError, action_nature, new_action,
                    positive_int, sync_global_families)

RELATIONS = {None: '—', 'compatible': 'Compatíveis', 'exclusive': 'Incompatíveis'}
TYPE_LABELS = {None: '—', 'CUSTOM': 'Personalizada', **{k: v['label'] for k, v in TYPES.items()}}
TYPE_CODES = {label: code for code, label in TYPE_LABELS.items()}
RELATION_CODES = {label: code for code, label in RELATIONS.items()}

# Tipo, grupo preferencial e ordem dos casos dentro de cada atalho.
PRESETS = {
    'PP': ('ACO', None, ('PP',)),
    'CP': ('ADI', None, ('CP',)),
    'SC': ('OUT', None, ('SC',)),
    'Temperaturas': ('TEM', 1, ('T+', 'T-')),
    'Ventos': ('VEN', 2, ('Vento X+', 'Vento Y+', 'Vento X-', 'Vento Y-')),
}

MAX_CASE = 2_147_483_646


def preset_entries(project, label, last_simple=None):
    """Mesma prévia para o botão e para a escrita. Preserva lacunas e casos inativos."""
    kind, _, names = PRESETS[label]
    actions = project['actions']
    start = max((a['case'] for a in actions), default=0) + 1
    end = start + len(names) - 1
    if len(actions) + len(names) > MAX_ACTIONS:
        raise InputError(f'O conjunto ultrapassa o limite de {MAX_ACTIONS} ações.')
    if end > MAX_CASE:
        raise InputError('A sequência excede o maior número de caso permitido.')
    if last_simple is not None and end > last_simple:
        raise InputError(f'O conjunto chegaria ao caso {end}, acima do limite informado ({last_simple}).')
    if project['standard'] and (project['standard'], kind) not in GAMMA:
        raise InputError('Tipo indisponível na norma selecionada.')
    return tuple(enumerate(names, start=start))


def registered_preset(actions, label):
    """Identifica um atalho já cadastrado, inclusive após renumeração manual."""
    kind, _, names = PRESETS[label]
    labels = {name.casefold(): name for name in names}
    matches = {}
    for a in actions:
        name = a['name'].strip().casefold().replace('−', '-')
        if a['type'] == kind and name in labels:
            matches[a['case']] = labels[name]
    return matches


def free_origin(case, actions):
    origin = f'CASO_{case}'
    used = {a['origin'] for a in actions}
    while origin in used:
        origin += '_'
    return origin


def add_preset(project, label, last_simple=None):
    """Inclui o conjunto inteiro ou mantém o projeto original intacto."""
    kind, group, _ = PRESETS[label]
    actions = project['actions']
    if registered_preset(actions, label):
        raise InputError(f'{label} já consta no cadastro. Confira os casos existentes antes de incluir outros.')
    entries = preset_entries(project, label, last_simple)
    groups = {a['group'] for a in actions}
    if group is not None and group in groups:
        # Não misturar o lote com outro grupo, nem ocupar o grupo do outro atalho.
        group = 3
        while group in groups:
            group += 1
    candidate = deepcopy(project)
    profile = 'USO1' if label == 'SC' else forced_profile(project['standard'], kind)
    for case, name in entries:
        action = new_action(case)
        action.update(name=name, type=kind, profile=profile,
                      group=group, compatibility='exclusive' if group else None,
                      origin=free_origin(case, candidate['actions']))
        candidate['actions'].append(action)
    return sync_global_families(candidate)


def first_available(actions):
    used = {a['case'] for a in actions}
    return next(n for n in range(1, len(used) + 2) if n not in used)


def available_types(project):
    standard = project['standard']
    codes = [k for k in TYPES if (standard, k) in GAMMA]
    # Exibe tipos legados já cadastrados sem oferecê-los para troca na norma atual.
    return list(dict.fromkeys(TYPE_LABELS[k] for k in [*codes, *(a['type'] for a in project['actions'])]))


def table_rows(project):
    return [
        {'Ativo': a['active'], 'Caso': a['case'], 'Nome': a['name'], 'Tipo': TYPE_LABELS[a['type']],
         'Grupo': a['group'], 'Relação': RELATIONS[a['compatibility']], 'Famílias': ', '.join(a['families'])}
        for a in project['actions']
    ]


def forced_profile(standard, kind):
    if kind == 'TRU' and standard == 'NBR 8800:2024':
        return 'TRU'
    return {'VEN': 'VEN', 'TEM': 'TEM'}.get(kind)


def empty(value):
    return value is None or value == '' or isinstance(value, Real) and math.isnan(value)


def table_int(value, label):
    if not isinstance(value, Real) or isinstance(value, bool) or not math.isfinite(value) or value != int(value):
        raise InputError(f'{label}: informe um número inteiro.')
    return positive_int(int(value), label)


def apply_rows(project, rows):
    """Valida e aplica de uma vez; não altera o projeto em caso de erro."""
    candidate = deepcopy(project)
    if len(rows) != len(candidate['actions']):
        raise InputError('Use os botões do cadastro para adicionar ou excluir ações.')
    standard = project['standard']
    seen = set()
    pending = []
    for i, (a, row) in enumerate(zip(candidate['actions'], rows), 1):
        case = table_int(row['Caso'], f'Linha {i}, caso')
        if case in seen:
            raise InputError(f'Número de caso repetido: {case}.')
        seen.add(case)
        name = row['Nome']
        if not isinstance(name, str) or not name.strip():
            raise InputError(f'Caso {case}: informe um nome.')
        label, relation = row['Tipo'], row['Relação']
        if label not in TYPE_CODES or (not empty(relation) and relation not in RELATION_CODES):
            raise InputError(f'Caso {case}: escolha as opções das listas da tabela.')
        kind = TYPE_CODES[label]
        changed_kind = kind != a['type']
        if changed_kind:
            if kind == 'CUSTOM':
                raise InputError(f'Caso {case}: use Parâmetros para informar os fatores personalizados.')
            if (standard, kind) not in GAMMA:
                raise InputError(f'Caso {case}: escolha um tipo disponível na norma atual.')
            a.update(type=kind, custom=None, profile=forced_profile(standard, kind))
            if action_nature(a) == 'Q' and a['profile'] is None:
                pending.append(case)
        group = row['Grupo']
        group = None if empty(group) or group == 0 else table_int(group, f'Caso {case}, grupo')
        compatibility = RELATION_CODES.get(relation)
        nature = action_nature(a)
        if nature not in ('Q', 'E'):
            if not changed_kind and (group is not None or compatibility is not None):
                raise InputError(f'Caso {case}: grupo e relação se aplicam a ações variáveis ou excepcionais.')
            group, compatibility = None, None
        elif group is None:
            if compatibility is not None and a['group'] is None:
                raise InputError(f'Caso {case}: informe um grupo para usar essa relação.')
            compatibility = None
        elif compatibility is None:
            raise InputError(f'Caso {case}: selecione a relação do grupo {group}.')
        # A origem identifica uma ação física, não a posição nem o número atual do caso.
        a.update(case=case, name=name, group=group, compatibility=compatibility)
    relations = {}
    for a in candidate['actions']:
        group = a['group']
        if a['active'] and group is not None:
            if group in relations and relations[group] != a['compatibility']:
                raise InputError(f'O grupo {group} mistura compatíveis e incompatíveis.')
            relations[group] = a['compatibility']
    return sync_global_families(candidate), pending


def copy_draft(source):
    """Uma cópia não tem número, nome nem vínculo implícito com a ação original."""
    draft = deepcopy(source)
    draft.update(case=None, name='', origin='')
    return draft


def case_review(actions, last_simple=None):
    """Não presume numeração contínua nem cria sequências do tamanho do maior ID."""
    active = sorted((a for a in actions if a['active']), key=lambda a: a['case'])
    cases = sorted({a['case'] for a in actions})
    gaps = []
    for left, right in zip(cases, cases[1:]):
        if right == left + 2:
            gaps.append(str(left + 1))
        elif right > left + 2:
            gaps.append(f'{left + 1}–{right - 1}')
    copies = [str(a['case']) for a in active if re.search(r'\(c[óo]pia\)', a['name'], re.I)]
    outside = [str(a['case']) for a in active if last_simple is not None and a['case'] > last_simple]
    return gaps, copies, outside
