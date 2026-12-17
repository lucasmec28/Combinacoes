"""Interface Streamlit. Execute: streamlit run app.py"""
from copy import deepcopy
import json
import pandas as pd
import streamlit as st
import importlib
import sys
import engine

# O processo do Streamlit pode conservar módulos da revisão anterior durante
# a atualização dos arquivos. Recarregue também seus consumidores em conjunto.
if (getattr(engine, 'APP_VERSION', None) != 'PY06'
        or any(getattr(sys.modules.get(name), 'InputError', engine.InputError) is not engine.InputError
               for name in ('action_grid', 'project_io'))):
    for module_name in ('engine', 'project_io', 'excel_export', 'word_export', 'action_grid', 'revisions'):
        importlib.reload(importlib.import_module(module_name))

from engine import (BANK, BANK_HASH, TYPES, PROFILES, GAMMA, PSI, FAMILIES, RULES,
                    InputError, new_project, new_action, example_project, factor_record,
                    generate, fingerprint, sync_global_families, action_nature, APP_VERSION, SCHEMA_VERSION,
                    active_variable_group_count)
from project_io import dump_project, load_project, robot_tsv, audit_csv
from excel_export import robot_xlsx
import word_export
if getattr(word_export, 'WORD_LAYOUT', None) != 'native-tables-2':
    importlib.reload(word_export)
from word_export import combinations_docx
from revisions import REVISIONS
from action_grid import (PRESETS, RELATIONS, TYPE_LABELS, add_preset, apply_rows,
                         available_types, case_review, copy_draft, first_available,
                         forced_profile, free_origin, preset_entries, registered_preset, table_rows)

st.set_page_config(page_title='Combinações • Robot', page_icon='🏗️', layout='wide')
st.markdown('''<style>
.block-container {padding-top:2rem;max-width:1450px}
[data-testid="stMetric"] {background:#edf5f5;border-radius:12px;padding:16px}
[data-testid="stSidebar"] {background:#e8eef6}
/* As listas são renderizadas fora da coluna: estilos no portal e nas opções. */
[data-baseweb="select"] > div {background:#ffffff !important;color:#14263d !important;border-color:#61758f !important}
[data-baseweb="select"] input {color:#14263d !important;-webkit-text-fill-color:#14263d !important}
[data-baseweb="popover"] [role="listbox"], [data-baseweb="menu"] {background:#ffffff !important;color:#14263d !important;border:1px solid #61758f !important}
[role="option"] {background:#ffffff !important;color:#14263d !important}
[role="option"]:hover, [role="option"][aria-selected="true"] {background:#d9e9ff !important;color:#102a4c !important}
[data-baseweb="tag"] {background:#174b80 !important;color:#ffffff !important}
[data-baseweb="tag"] span {color:#ffffff !important}
[data-baseweb="tag"] svg {fill:#ffffff !important}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, textarea {background:#ffffff !important;color:#14263d !important}
[data-testid="stCaptionContainer"] {color:#415269}
h1 {letter-spacing:-.04em} .stCaption {line-height:1.5}
</style>''',unsafe_allow_html=True)
if 'project' not in st.session_state:
    st.session_state.project=new_project()
    st.session_state.revision=0
    st.session_state.edit_revision=0
st.session_state.setdefault('project_id', 0)
st.session_state.setdefault('copy_index', None)
st.session_state.setdefault('edit_index', None)


def change_mode(*, parameters=None, duplicate=None):
    st.session_state.edit_index = parameters
    st.session_state.copy_index = duplicate
    st.session_state.edit_revision += 1
    st.rerun()


def replace_project(p):
    st.session_state.project=deepcopy(p)
    st.session_state.project_id += 1
    st.session_state.revision+=1
    st.session_state.edit_revision+=1
    st.session_state.edit_index=None
    st.session_state.copy_index=None
    for name in ('result', 'action_grid_saved', 'action_grid_notice', 'saved_copy',
                 'preset_notice', 'focus_case'):
        st.session_state.pop(name, None)


def pick(label, options, value, key, labels=None, help=None):
    return st.selectbox(label, options, index=options.index(value) if value in options else None,
                        format_func=(lambda x: labels.get(x,x)) if labels else str,
                        placeholder='Selecione…', key=key,help=help)


p=st.session_state.project
p['schema']=SCHEMA_VERSION
p['app_version']=APP_VERSION
p['prefix']=''  # Campo legado mantido apenas para compatibilidade do JSON.
rev=st.session_state.revision
with st.sidebar:
    st.markdown('### COMBINAÇÕES / ROBOT')
    st.caption(f'Estruturas metálicas · ELU + ELS · {APP_VERSION}')
    p['name']=st.text_input('Projeto',value=p['name'],key=f'name_{rev}',placeholder='Nome da estrutura')
    p['standard']=pick('Norma de referência',BANK['standards'],p['standard'],f'std_{rev}',
        help='Os fatores são buscados exclusivamente nesta norma. NBR 8800 inclui a errata de 2025.')
    p['families']=st.multiselect('Combinações a gerar',list(FAMILIES),default=p['families'],format_func=FAMILIES.get,key=f'families_{rev}')
    sync_global_families(p)
    st.caption('Esta seleção vale para todas as ações. Ações excepcionais entram apenas em ELU excepcional.')
    with st.expander('Como aplicar os coeficientes γ',expanded=p['g_mode'] is None or p['q_mode'] is None):
        gm={'separate':'γ específico por tipo de permanente','grouped':'γ do conjunto de permanentes diretas'}
        qm={'separate':'γ específico por tipo de variável','grouped':'γ comum para as variáveis'}
        p['g_mode']=pick('Permanentes diretas (γG)',list(gm),p['g_mode'],f'gm_{rev}',gm)
        p['q_mode']=pick('Variáveis (γQ)',list(qm),p['q_mode'],f'qm_{rev}',qm)
        st.caption('Por tipo: usa a linha própria da tabela para aço, carga permanente, vento etc. Em conjunto: usa a linha normativa de ações agrupadas. Para G, o conjunto também varia favorável/desfavorável em bloco.')
        st.caption('Esta escolha altera os coeficientes γ. Não define incompatibilidade e não transforma uma carga em ação truncada. Ação truncada, quando aplicável, é um tipo de carregamento no cadastro.')
        if p['q_mode']=='grouped':
            n=active_variable_group_count(p)
            st.caption(f'Cadastro ativo: {n} grupo(s) de variáveis. '+('γ comum aplicado.' if n>=2 else 'Usam-se os γ próprios de cada tipo; o γ comum só será aplicado com 2 ou mais grupos.'))
            st.caption('Um mesmo número de grupo conta uma vez. Sem grupo, cada ação física conta separadamente; casos vinculados contam juntos. A contagem usa o cadastro ativo, mesmo que um grupo esteja ausente de uma combinação.')
        if p['standard']=='NBR 14762:2010' and 'grouped' in (p['g_mode'],p['q_mode']):
            p['occupancy_band']=pick('Uso / ocupação (kN/m²)',['<=5','>5'],p['occupancy_band'],f'occ_{rev}',{'<=5':'Até 5 kN/m²','>5':'Acima de 5 kN/m²'})
        if p['q_mode']=='grouped':
            p['temperature_separate']=pick('Temperatura atmosférica separada?', [True,False],p['temperature_separate'],f'temp_{rev}',{True:'Sim',False:'Não'})
        for f in ('ELUE','ELUC','ELUX'):
            if f in p['families']:
                p['effective'][f]=pick(f'ψ efetivo · {FAMILIES[f]}',['psi0','psi2'],p['effective'][f],f'ef_{f}_{rev}',{'psi0':'ψ0','psi2':'ψ2'})
        if set(p['families']) & {'ELUE','ELUC','ELUX'}:
            p['effective_reason']=st.text_area('Critério / duração que fundamenta ψ efetivo',value=p['effective_reason'],key=f'efreason_{rev}')

    with st.expander('Abrir / salvar projeto'):
        st.caption('Baixe o JSON para guardar suas entradas e reabrir em outro momento. A sessão não é um arquivo salvo.')
        uploaded=st.file_uploader('Projeto salvo (.json)',type=['json'],key=f'upload_{rev}')
        if st.button('Abrir arquivo',disabled=uploaded is None):
            try:
                replace_project(load_project(uploaded.getvalue()))
                st.session_state.import_notice='Projeto aberto. As famílias do menu lateral se aplicam a todas as ações. Números, grupos, vínculos e fatores cadastrados foram preservados. Confira a numeração na guia 02 antes de gerar.'
                st.rerun()
            except InputError as exc: st.error(str(exc))
        project_download = st.empty()
        st.caption('Abrir um arquivo ou exemplo substitui as entradas da sessão. Baixe o projeto antes, se quiser preservá-lo.')
        if st.button('Carregar exemplo didático'):
            replace_project(example_project());st.rerun()
        if st.button('Novo projeto vazio'):
            replace_project(new_project());st.rerun()

st.title('Combinações prontas para o Robot')
if st.session_state.get('import_notice'):
    st.info(st.session_state.pop('import_notice'))
st.caption('Cadastre os casos, defina os critérios e copie a tabela. Fatores e decisões ficam disponíveis para conferência.')
if p['name'].startswith('Exemplo didático'):
    st.info('EXEMPLO FICTÍCIO — os carregamentos e a categoria de uso servem para demonstrar a interface. Substitua-os pelos critérios do seu projeto.')
tab_actions,tab_result,tab_bank,tab_help,tab_history=st.tabs(
    ['01 · Ações','02 · Gerar e copiar','03 · Fatores e critérios','Como usar','Histórico de revisões'],
    key='primary_tab', on_change='rerun')
idx = st.session_state.edit_index
source_idx = st.session_state.copy_index
editing = idx is not None
copying = source_idx is not None
busy = editing or copying
grid_dirty = False
with tab_actions:
    st.subheader('Casos de carregamento')
    shortcuts = st.container()
    limit = st.number_input('Maior número de caso simples no Robot (opcional)', 1, 2147483646,
                            value=None, placeholder='Exemplo: 9', key=f'robot_case_limit_{st.session_state.project_id}',
                            help='Informe o maior número real, mesmo com lacunas. O limite vale para esta sessão e é limpo ao abrir outro projeto.')
    if notice := st.session_state.pop('preset_notice', None):
        st.success(notice)
    if p['actions']:
        if pending := st.session_state.pop('action_grid_notice', None):
            st.warning('Tabela salva. Defina a categoria ψ em Parâmetros nos casos ' + ', '.join(map(str, pending)) + '.')
        elif st.session_state.pop('action_grid_saved', False):
            st.success('Tabela salva.')
        if saved_copy := st.session_state.pop('saved_copy', None):
            st.success(f'Cópia cadastrada no caso {saved_copy}.')
        st.caption('Altere caso, nome, tipo, grupo e relação na tabela. Salve as alterações antes de gerar.')
        summary = pd.DataFrame(table_rows(p))
        summary['Grupo'] = summary['Grupo'].astype('Int64')
        edited = st.data_editor(
            summary, hide_index=True, width='stretch', num_rows='fixed',
            disabled=True if busy else ['Ativo','Famílias'],
            column_config={
                'Caso':st.column_config.NumberColumn(min_value=1,max_value=2147483646,step=1,format='%d',required=True),
                'Nome':st.column_config.TextColumn(required=True),
                'Tipo':st.column_config.SelectboxColumn(options=available_types(p),required=True),
                'Grupo':st.column_config.NumberColumn(min_value=0,max_value=2147483646,step=1,format='%d',help='Vazio ou 0 = sem grupo.'),
                'Relação':st.column_config.SelectboxColumn(options=list(RELATIONS.values()),required=True),
            },
            key=f"action_grid_{rev}_{st.session_state.edit_revision}",
        )
        grid_dirty = not edited.equals(summary)
        if grid_dirty:
            st.warning('Há alterações na tabela. Salve ou descarte antes de continuar.')
            save_grid, discard_grid, _ = st.columns([2,2,4])
            if save_grid.button('Salvar alterações da tabela', type='primary'):
                try:
                    records = edited.astype(object).where(pd.notna(edited), None).to_dict('records')
                    candidate, pending = apply_rows(p, records)
                    p['actions'] = candidate['actions']
                    if pending:
                        st.session_state.action_grid_notice = pending
                    else:
                        st.session_state.action_grid_saved = True
                    change_mode()
                except InputError as exc:
                    st.error(str(exc))
            if discard_grid.button('Descartar alterações'):
                change_mode()
    left, right = st.columns([1,1], gap='large')
    with right:
        if copying:
            source = p['actions'][source_idx]
            base = copy_draft(source)
            st.subheader('Nova cópia')
            st.info(f"Origem · {source['case']} · {source['name']}. Informe o número real no Robot e um novo nome. A cópia só entra no cadastro ao salvar.")
        elif editing:
            base = deepcopy(p['actions'][idx])
            st.subheader(f"Parâmetros do caso {base['case']}")
            st.write(base['name'], '·', TYPE_LABELS[base['type']])
            st.caption('Para alterar os dados da tabela, salve ou cancele os parâmetros primeiro.')
        else:
            base = new_action(first_available(p['actions']))
            st.subheader('Adicionar ação')
        key=f'a_{rev}_{st.session_state.edit_revision}_'
        a=deepcopy(base)
        if not editing:
            c1,c2=st.columns([1,2])
            a['case']=c1.number_input('Número do caso no Robot',1,2147483646,value=base['case'],key=key+'case',placeholder='Nº no Robot',help='Informe um caso simples existente no Robot. A posição na tabela não define o número.')
            a['name']=c2.text_input('Nome do carregamento',base['name'],key=key+'name')
            available=[code for code in TYPES if (p['standard'],code) in GAMMA]+['CUSTOM']
            a['type']=pick('Tipo de carregamento',available,base['type'],key+'type',{**{k:v['label'] for k,v in TYPES.items()},'CUSTOM':'Personalizada — fatores informados pelo calculista'})
        elif base['type'] != 'CUSTOM' and st.checkbox('Usar fatores personalizados',key=key+'manual'):
            a['type']='CUSTOM'
            a['profile']=None
        nature=TYPES.get(a['type'],{}).get('nature')
        if a['type']=='CUSTOM':
            st.warning('Fatores manuais: informe a fonte e vincule à norma selecionada. Não serão apresentados como valores do banco normativo.')
            custom=base['custom'] or {'nature':None,'gamma':['']*6,'psi':['']*3,'source':''}
            nature=pick('Natureza',['G direta','G indireta','Q','E'],custom.get('nature'),key+'nature')
            gs=[]
            for j,label in enumerate(['γ normal desfavorável / Q','γ normal favorável','γ especial/construção desfavorável / Q','γ especial/construção favorável','γ excepcional desfavorável / Q / E','γ excepcional favorável']):
                if nature=='E' and j!=4 or nature=='Q' and j in (1,3,5):
                    gs.append(0)
                else:
                    value=custom.get('gamma',['']*6)[j]
                    gs.append(st.text_input(label,str(value) if value is not None else '',key=key+f'g{j}'))
            ps=[st.text_input(f'ψ{j}',str(custom.get('psi',['']*3)[j] if custom.get('psi') else ''),key=key+f'p{j}') for j in range(3)] if nature=='Q' else [0,0,0]
            source=st.text_input('Fonte dos fatores manuais',custom.get('source',''),key=key+'source')
            a['custom']={'standard':p['standard'],'nature':nature,'gamma':gs,'psi':ps,'source':source}
        else:a['custom']=None
        if nature=='Q' and a['type']!='CUSTOM':
            profiles=[k for k in PROFILES if (p['standard'],k) in PSI]
            forced=forced_profile(p['standard'],a['type'])
            a['profile']=forced if forced else pick('Categoria para ψ0 / ψ1 / ψ2',profiles,base['profile'],key+'profile',{k:v['label'] for k,v in PROFILES.items()})
            if forced:st.caption(f"Perfil ψ vinculado: {PROFILES[forced]['label']}")
            if (p['standard'], a['profile']) in PSI:
                profile_row=PSI[(p['standard'],a['profile'])]
                st.caption(f"ψ0 / ψ1 / ψ2: {' / '.join(str(v) for v in profile_row['values'])}. {profile_row.get('note','')}")
        elif nature!='Q':a['profile']=None
        a['active']=st.checkbox('Ação ativa',base['active'],key=key+'active')
        a['families']=[f for f in p['families'] if nature!='E' or f=='ELUX']
        if nature=='E':st.caption('Ação excepcional: participa somente de ELU excepcional, quando selecionada no menu lateral.')
        if nature and nature.startswith('G'):
            a['group']=None;a['compatibility']=None
            a['g_effect']=pick('Ponderações a considerar',['both','unfavorable','favorable'],base['g_effect'],key+'effect',{'both':'Favorável e desfavorável','unfavorable':'Somente desfavorável','favorable':'Somente favorável'})
            st.caption('Escolha conforme o efeito que você está verificando.')
        if nature in ('Q','E') and not editing:
            group=st.number_input('Grupo de compatibilidade (0 = sem grupo)',0,2147483646,int(base['group'] or 0),key=key+'group')
            a['group']=group or None
            a['compatibility']=pick('Relação dentro do grupo',['compatible','exclusive'],base['compatibility'],key+'relation',{'compatible':'Compatíveis — podem coexistir','exclusive':'Incompatíveis — uma origem por vez'}) if group else None
        if nature=='Q':
            a['presence']=pick('Presença como acompanhante',['optional','required'],base['presence'],key+'presence',{'optional':'Variar presença / ausência','required':'Sempre presente quando aplicável'})
            a['primary']=st.checkbox('Pode ser principal em ELU normal / ELS',base['primary'],key=key+'primary')
            for f in ('ELUE','ELUC'):
                if f in a['families']:
                    a['roles'][f]=pick(f'Papel em {FAMILIES[f]}',['primary','companion'],base['roles'][f],key+f,{'primary':'Ação especial/de construção principal','companion':'Acompanhante'})
        peers=[x for i,x in enumerate(p['actions']) if (not editing or i!=idx) and action_nature(x)==nature]
        matching=[x for x in peers if x['origin']==base['origin']]
        with st.expander('Avançado: dois casos representam uma única ação física',expanded=bool(matching)):
            st.caption('Use apenas para partes inseparáveis de uma ação, lançadas em casos diferentes. Elas entram juntas e recebem o mesmo papel e fatores. Para direções alternativas de vento, use o grupo incompatível acima.')
            linked=st.checkbox('Vincular a outro caso da mesma ação física',value=bool(matching),key=key+'linked',disabled=not peers)
            if linked:
                target=pick('Caso ao qual vincular',[x['case'] for x in peers],matching[0]['case'] if matching else None,key+'linktarget',{x['case']:f"{x['case']} · {x['name']}" for x in peers})
                a['origin']=next((x['origin'] for x in peers if x['case']==target),'')
                st.caption('Os casos vinculados precisam ter os mesmos controles, grupo e fatores. Diferenças serão indicadas na geração.')
            else:
                a['origin']=base['origin'] if base['origin'] and not matching else free_origin(a['case'], p['actions'])
        adding = not busy and (a['case'] != base['case'] or a['name'] or a['type'] or not a['active'])
        draft = bool(busy or adding)
        save_label = 'Salvar parâmetros' if editing else 'Salvar cópia' if copying else 'Adicionar ao cadastro'
        if st.button(save_label, type='primary', disabled=grid_dirty) and not grid_dirty:
            try:
                if a['case'] is None:raise InputError('Informe o número do caso simples no Robot.')
                if not editing and limit is not None and a['case'] > limit:
                    raise InputError(f'O número supera o último caso simples informado ({limit}).')
                if not a['name'].strip():raise InputError('Preencha o nome do carregamento.')
                if not a['origin'].strip():raise InputError('Selecione o caso ao qual vincular ou desmarque o vínculo avançado.')
                if any(x['case']==a['case'] for i,x in enumerate(p['actions']) if not editing or i!=idx):raise InputError('Este número de caso já está cadastrado.')
                if len(p['actions'])>=200 and not editing:raise InputError('Limite de 200 ações.')
                candidate=deepcopy(p)
                if editing:candidate['actions'][idx]=a
                else:candidate['actions'].append(a)
                factor_record(candidate,a)
                p['actions'] = candidate['actions']
                sync_global_families(p)
                st.session_state.focus_case = idx if editing else len(p['actions']) - 1
                if copying:
                    st.session_state.saved_copy = a['case']
                change_mode()
            except InputError as exc:st.error(str(exc))
        cancel_label = 'Cancelar parâmetros' if editing else 'Cancelar cópia' if copying else 'Limpar formulário'
        if draft and st.button(cancel_label):
            if busy:
                st.session_state.focus_case = idx if editing else source_idx
            change_mode()
    with left:
        if p['actions']:
            if busy:
                st.caption('Salve ou cancele o formulário para voltar à tabela.')
            else:
                if (focus := st.session_state.pop('focus_case', None)) is not None:
                    st.session_state[f'select_{rev}'] = focus
                selected = st.selectbox('Ação selecionada', range(len(p['actions'])),
                    format_func=lambda i:f"{p['actions'][i]['case']} · {p['actions'][i]['name']}",
                    key=f'select_{rev}')
                locked = grid_dirty or draft
                b1,b2,b3=st.columns(3)
                if b1.button('Parâmetros', disabled=locked, help='Categoria ψ, fatores, ativação e vínculos') and not locked:
                    change_mode(parameters=selected)
                if b2.button('Duplicar ação', disabled=locked) and not locked:
                    change_mode(duplicate=selected)
                if b3.button('Excluir ação', disabled=locked) and not locked:
                    p['actions'].pop(selected)
                    st.session_state.revision+=1
                    change_mode()
                if draft:
                    st.info('Conclua ou limpe o novo carregamento antes de selecionar outra ação.')
        else:
            st.info('Comece pelo cadastro ao lado ou carregue o exemplo no menu lateral.')
        st.caption('Para ventos alternativos, use o mesmo grupo e marque Incompatíveis.')

unfinished = grid_dirty or draft
with shortcuts:
    cols = st.columns([1,1,1,1.7,1.5])
    for col, label in zip(cols, PRESETS):
        existing = registered_preset(p['actions'], label)
        if existing:
            ids = sorted(existing)
            details = ' · '.join(f'{n} {existing[n]}' for n in ids)
            if set(existing.values()) != set(PRESETS[label][2]):
                title = f'{label} · parcial'
            else:
                numbers = str(ids[0]) if len(ids) == 1 else (
                    f'{ids[0]} a {ids[-1]}' if ids[-1] - ids[0] + 1 == len(ids) else 'cadastrado')
                title = f'✓ {label} · {numbers}'
            col.button(title, width='stretch', disabled=True,
                       help=f'No cadastro · {details}. Use a tabela ou o cadastro individual para complementar.')
            continue
        try:
            entries = preset_entries(p, label, limit)
        except InputError as exc:
            col.button(f'+ {label} · indisponível', width='stretch', disabled=True, help=str(exc))
            continue
        start, end = entries[0][0], entries[-1][0]
        numbers = str(start) if start == end else f'{start} a {end}'
        details = ' · '.join(f'{num} {name}' for num, name in entries)
        if label == 'SC':
            details += ' · Outras ações variáveis (USO1). Confira a categoria de uso em Parâmetros.'
        if col.button(f'+ {label} · {numbers}', width='stretch', disabled=unfinished,
                      help=details, key=f'quick_{label}_{rev}_{st.session_state.edit_revision}') and not unfinished:
            try:
                candidate = add_preset(p, label, limit)
                st.session_state.focus_case = len(p['actions'])
                p['actions'] = candidate['actions']
                group = p['actions'][-1]['group']
                suffix = f' · Grupo {group} de ações incompatíveis' if group else ''
                st.session_state.preset_notice = f'Incluído no cadastro · {details}{suffix}'
                change_mode()
            except InputError as exc:
                st.error(str(exc))
    st.caption('Cada botão mostra os casos que criará se você clicar agora. A sequência começa após o maior número cadastrado.')
    st.caption('PP de aço · CP de industrializados com adições in loco · SC de uso sem concentração de pessoas ou equipamentos (USO1) · T+ e T− · Ventos X+, Y+, X− e Y−.')
project_download.download_button('Baixar projeto JSON', dump_project(p), 'projeto_combinacoes.json',
                                 'application/json', on_click='ignore', disabled=unfinished)
with tab_result:
    st.subheader('Gerar, conferir e copiar')
    if unfinished:
        st.warning('Há alterações pendentes em 01 · Ações. Salve ou descarte antes de gerar ou baixar resultados.')
    active_rows = sorted((r for r in table_rows(p) if r['Ativo']), key=lambda r: r['Caso'])
    ready = not unfinished
    if active_rows and not unfinished:
        count = len(active_rows)
        highest = active_rows[-1]['Caso']
        gaps, copies, outside = case_review(p['actions'], limit)
        with st.expander(f'Conferir numeração · {count} casos ativos · maior número {highest}',
                         expanded=bool(gaps or copies or outside)):
            st.caption('Compare os números com os casos simples do modelo. O app não lê o arquivo do Robot.')
            st.dataframe(pd.DataFrame(active_rows)[['Caso','Nome','Tipo','Grupo','Relação']],
                         hide_index=True, width='stretch', height=min(280, 40 + 35*count))
        if gaps:
            st.warning('Números ausentes entre os casos cadastrados: ' + ', '.join(gaps) + '. Confira se as lacunas são intencionais.')
        if copies:
            st.warning('Casos com nome de cópia: ' + ', '.join(copies) + '. Confira o número e o sentido de cada ação.')
        if outside:
            st.error(f"Acima do último caso simples informado ({limit}): " + ', '.join(outside) + '. Corrija a numeração ou o limite na guia 01.')
            ready = False
        elif gaps or copies:
            ready = st.checkbox('Conferi os números no Robot e todos os casos ativos são carregamentos simples.',
                                key=f'checked_{rev}_{fingerprint(p)}_{limit}')
    if st.button('Gerar combinações',type='primary',disabled=not ready,
                 on_click=lambda: st.session_state.update(primary_tab='02 · Gerar e copiar')) and ready:
        st.session_state.pop('result',None)
        try:
            with st.spinner('Validando entradas e gerando combinações…'):
                st.session_state.result=generate(p)
        except InputError as exc:st.error(str(exc))
    result=st.session_state.get('result') if ready else None
    if result and result.signature!=fingerprint(p):
        st.warning('As entradas mudaram após a última geração. Gere novamente para liberar a cópia e os downloads.')
        result=None
    if result:
        m1,m2,m3=st.columns(3)
        m1.metric('Combinações distintas',len(result.combinations));m2.metric('Famílias',len(result.counts));m3.metric('Repetições removidas',result.duplicates)
        st.caption(' · '.join(f'{FAMILIES[f]}: {n}' for f,n in result.counts.items()))
        if result.wind_filtered:
            st.caption(f'{result.wind_filtered} hipótese(s) descartada(s) pelo critério de vento principal em ELU com todos os fatores de PP/CP iguais a 1. Temperatura pode acompanhar; as demais variáveis são excluídas dessas hipóteses.')
        families=st.multiselect('Famílias a copiar / baixar',list(result.counts),default=list(result.counts),format_func=FAMILIES.get,key='export_families_'+result.signature)
        rows=[c for c in result.combinations if c.family in families]
        decimal_comma=st.radio('Separador decimal',[True,False],format_func=lambda v:'Vírgula (1,25)' if v else 'Ponto (1.25)',horizontal=True)
        type_language=st.radio('Tipo de combinação no Robot', ['pt','en'], format_func=lambda v:'ELU / ELS' if v=='pt' else 'ULS / SLS', horizontal=True, help='Escolha os rótulos usados no seu Robot. Confira a classificação após colar; a aceitação depende do idioma/configuração da tabela.')
        text=robot_tsv(rows,decimal_comma,type_language)
        st.info('Robot: cole a partir da coluna Nome. A sequência é Nome | Tipo de combinação | Caso | Coeficiente | Caso | Coeficiente… Mantenha essa ordem de colunas no Robot. A numeração de Combinações é automática. Confira se o Robot aceitou os tipos e os coeficientes após a colagem.')
        if rows:
            st.caption(f'{len(rows)} linhas selecionadas. Use o ícone de copiar no canto superior direito do bloco. O conteúdo não tem cabeçalho.')
            st.code(text,language=None,height=290,wrap_lines=False)
            d1,d2,d3=st.columns(3)
            d1.download_button('Baixar Excel para copiar (.xlsx)',robot_xlsx(rows,type_language),'robot_combinacoes.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',on_click='ignore',type='primary')
            d2.download_button('Baixar texto tabulado (.tsv)',text.encode('utf-8-sig'),'robot_combinacoes.tsv','text/tab-separated-values',on_click='ignore')
            d3.download_button('Baixar Word para MC (.docx)',combinations_docx(rows,p['name'],actions=p['actions']),'combinacoes_mc.docx','application/vnd.openxmlformats-officedocument.wordprocessingml.document',on_click='ignore')
            st.caption('Word: quadro de carregamentos (Grupo, Carregamento e Sigla) e uma tabela editável por família selecionada. Use o campo Nome para a sigla que deve aparecer nas expressões.')
            st.caption('Excel: abra o .xlsx, na aba ROBOT copie a região preenchida desde A1 e cole na coluna Nome do Robot. O arquivo já tem uma célula para cada caso e coeficiente; não precisa configurar delimitadores. O separador decimal acima vale para o texto; no Excel é o definido pelo seu sistema.')
            with st.expander('Arquivos de conferência e projeto'):
                st.download_button('Baixar conferência (.csv)',audit_csv(rows),'conferencia_fatores.csv','text/csv',on_click='ignore')
                st.download_button('Salvar entradas (.json)',dump_project(p),'projeto_combinacoes.json','application/json',on_click='ignore')
            with st.expander('Conferir uma combinação',expanded=True):
                ci=st.selectbox('Combinação',range(len(rows)),format_func=lambda i:rows[i].name,key='inspect_'+result.signature+'_'+'_'.join(families))
                c=rows[ci]
                st.write(RULES[c.family]);st.caption('Ações principais que produzem esta combinação: '+', '.join(c.leaders))
                st.dataframe(pd.DataFrame(c.detail).drop(columns=['origin']).rename(columns={'case':'Caso','name':'Ação','origin':'Origem','gamma':'γ','reduction':'ψ / redução','coefficient':'Coeficiente','role':'Papel','source_gamma':'Fonte γ','source_psi':'Fonte ψ','notes':'Justificativa'}),hide_index=True,width='stretch')
                st.caption('Quando rotas diferentes geram coeficientes idênticos, a tabela mostra a primeira rota; a lista de origens registra as alternativas equivalentes.')
        else:st.info('Selecione ao menos uma família para exportar.')
    elif ready and 'result' not in st.session_state:st.info('Preencha as entradas e clique em Gerar combinações. Entradas incompletas ou conflitantes serão indicadas aqui.')

with tab_bank:
    st.subheader('Banco normativo e decisões explícitas')
    st.caption('NBR 8800:2024 com errata de 2025 · NBR 14762:2010 · NBR 8681:2025. Valores por categoria, sem substituição automática entre normas.')
    std=pick('Consultar norma',BANK['standards'],p['standard'] or BANK['standards'][0],'bank_standard')
    st.markdown('**Coeficientes γ**')
    st.dataframe(pd.DataFrame([{'Tipo':TYPES.get(r['type'],{}).get('label',r['type']),'Natureza':r['nature'],**dict(zip(['Normal desf.','Normal fav.','Especial/constr. desf.','Especial/constr. fav.','Excepcional desf.','Excepcional fav.'],r['values'])),'Fonte':r['source'],'Observação':r.get('note','')} for r in BANK['gamma'] if r['standard']==std]),hide_index=True,width='stretch')
    st.markdown('**Fatores de combinação ψ**')
    st.dataframe(pd.DataFrame([{'Categoria':PROFILES[r['profile']]['label'],**dict(zip(['ψ0','ψ1','ψ2'],r['values'])),'Fonte':r['source'],'Observação':r.get('note','')} for r in BANK['psi'] if r['standard']==std]),hide_index=True,width='stretch')
    st.caption('Campos favoráveis de Q não são utilizados: a ausência da ação é controlada pelas opções de presença. Campos não aplicáveis a E também não são utilizados.')
    for f,label in FAMILIES.items():st.write(f'**{label}:** {RULES[f]}')
    st.markdown('''A escolha de **ψ efetivo** nas situações especiais, de construção e excepcionais deve considerar duração e condição normativa; o aplicativo exige escolha e justificativa. A opção “principal” especial/de construção vale para aquela situação; as demais variáveis entram como acompanhantes.

Na opção de **γ do conjunto**, todas as permanentes diretas compartilham a ponderação favorável/desfavorável. Na opção **γ por tipo**, cada ação usa sua linha da tabela. Casos vinculados no controle avançado representam uma mesma ação física e variam juntos. Grupos compatíveis permitem simultaneidade; grupos incompatíveis permitem apenas uma ação por vez. Nenhuma dessas opções caracteriza uma ação como truncada.

**Critérios de geração definidos para este aplicativo:**

- **Vento principal em ELU:** se houver permanentes diretas (PP/CP) e todos os seus fatores forem iguais a 1, só temperatura pode acompanhar o vento como variável. A exceção abrange temperatura atmosférica e de equipamentos. A restrição não se aplica a ELS, a vento acompanhante, nem quando algum fator de permanente direta é diferente de 1. Não se muda a hipótese de presença obrigatória para forçar uma combinação.
- **γ comum de variáveis:** só é aplicado com 2 ou mais grupos de variáveis cadastradas e ativas. Com um único grupo, cada tipo usa seu próprio γ. Um grupo numérico conta uma vez, seja compatível ou incompatível; ações sem grupo contam separadamente, exceto casos vinculados à mesma ação física. Temperatura também entra na contagem. A contagem não depende dos termos presentes em cada combinação.

Esses critérios são decisões de geração solicitadas pelo usuário. Os valores e as fontes do banco normativo permanecem disponíveis nas tabelas acima.

A rotina cobre combinações estáticas com fatores escalares. Não trata automaticamente sismo, incêndio, fadiga, análise não linear, imperfeições ou regras específicas externas ao banco. Não é uma memória de cálculo.''')
    st.caption(f'Banco {BANK["version"]} · identificação {BANK_HASH[:16]}')

with tab_help:
    st.subheader('Do cadastro ao Robot')
    st.markdown('''1. Escolha a norma e as famílias de combinação no menu lateral. Essa seleção vale para todas as ações; ações excepcionais participam apenas de ELU excepcional.
2. Selecione como aplicar γ. **Por tipo** usa os coeficientes específicos de aço, carga permanente, vento etc. **γ comum para as variáveis** só usa a linha de ações agrupadas quando há 2 ou mais grupos de variáveis ativas; com um grupo, usa os fatores próprios. Isso não significa considerar ações truncadas.
3. Os cinco atalhos da guia **01 · Ações** usam números consecutivos após o maior caso cadastrado, inclusive inativo. Se já houver os casos 1 a 4, **Temperaturas** cria 5 e 6. Em seguida, **Ventos** cria 7 a 10, na ordem X+, Y+, X− e Y−. Se escolher ventos primeiro, eles ocupam 5 a 8. As lacunas ficam disponíveis para preenchimento manual. O atalho **SC** usa a categoria USO1. Ajuste a categoria em **Parâmetros** conforme o uso. Se informar o maior número de caso simples no Robot, o app bloqueia lotes acima desse limite.

   Cadastre cada carregamento com o **mesmo número do caso no Robot** e um nome. Se a sobrecarga é o caso 4 no Robot, cadastre 4 aqui, mesmo que seja a terceira linha da lista. Para alterar casos já cadastrados, edite as células e salve as alterações da tabela. Use **Parâmetros** para categoria ψ, fatores manuais e vínculos. Em **Duplicar ação**, indique o número real e o nome e clique em **Salvar cópia**. Cancelar não altera o cadastro.
4. Para quatro ventos alternativos, use quatro casos com o mesmo grupo e relação **Incompatíveis**. Deixe o vínculo avançado desmarcado: ele serve para partes inseparáveis de uma única ação física.
5. Ajuste as hipóteses de G e os controles de Q conforme sua análise. As hipóteses favorável/desfavorável de G não exigem texto de justificativa.
6. Confira a lista de casos simples em **02 · Gerar e copiar**. Se houver lacunas ou nomes de cópia, revise a numeração antes de confirmar. Gere as combinações e copie o texto, ou baixe o **Excel (.xlsx)** e copie as células da aba ROBOT a partir de A1. Cole na coluna **Nome** do Robot com **Tipo de combinação** imediatamente ao lado, antes de Caso e Coeficiente. A saída já inclui ELU/ELS (ou ULS/SLS); confira se o Robot aceitou esses rótulos.
7. Para a memória de cálculo, baixe o Word com as combinações selecionadas, com o quadro de carregamentos e tabelas editáveis por família.
8. Baixe o projeto JSON para continuar depois. Projetos PY01 podem ser reabertos; a seleção global de famílias substitui as antigas seleções individuais.

**Exemplo didático:** 1 permanente, 1 sobrecarga e 4 ventos incompatíveis. Resultado esperado: 24 ELU normais, 14 ELS raras, 10 ELS frequentes e 2 ELS quase permanentes (50 no total). Quatro hipóteses com vento principal, PP igual a 1 e sobrecarga acompanhante são descartadas pelo critério PY04.

**Se o Excel abrir o TSV em uma coluna:** use a exportação .xlsx, que já contém células separadas. Evite copiar a célula única que contém a linha inteira.

**Se um caso mudar depois da colagem:** confira primeiro o número real do caso na lista de carregamentos do Robot. Os números do cadastro são exportados literalmente, sem renumeração.

**Geração:** o aplicativo mantém proteções internas contra excesso de combinações e interrompe com uma mensagem, sem liberar resultados parciais. Os controles numéricos foram retirados da interface.

**Dados:** baixe o JSON para guardar o projeto. A sessão não é um arquivo salvo; em uma publicação Streamlit, o servidor processa as entradas enviadas.''')

with tab_history:
    st.subheader('Histórico de revisões')
    st.caption(f'Versão em uso: {APP_VERSION}. Histórico das alterações do aplicativo; os projetos JSON guardam as entradas de cada cálculo.')
    for revision in REVISIONS:
        st.markdown(f"### {revision['version']} · {revision['date']}")
        st.markdown('\n'.join(f'- {change}' for change in revision['changes']))

