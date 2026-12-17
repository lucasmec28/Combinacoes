"""Histórico exibido no aplicativo. Acrescentar cada revisão no início da lista."""

REVISIONS = [
    {
        'version': 'PY06',
        'date': '17/12/2026',
        'changes': [
            'Incluído o atalho SC para sobrecarga com categoria inicial USO1, ajustável em Parâmetros.',
            'Os cinco atalhos mostram os números que serão criados no próximo clique. A sequência começa após o maior caso cadastrado, inclusive inativo, e mantém as lacunas.',
            'Inclusões, alterações, exclusões e abertura de projetos atualizam a previsão. Com quatro casos consecutivos, temperaturas ocupam 5 e 6 e os ventos adicionados em seguida ocupam 7 a 10.',
            'Os atalhos evitam repetir ações com o mesmo nome e tipo e ficam indisponíveis se o lote inteiro não couber no limite de casos simples.',
        ],
    },
    {
        'version': 'PY05',
        'date': '17/12/2026',
        'changes': [
            'Quatro atalhos cadastram PP de aço (1), CP de industrializados com adições in loco (2), T+ e T− (4 e 5) e ventos X+, Y+, X− e Y− (6 a 9). O caso 3 fica disponível para a sobrecarga.',
            'Temperaturas e ventos usam grupos de incompatibilidade distintos. Um número ocupado impede a inclusão do lote inteiro. O formulário de nova ação sugere o primeiro número livre.',
            'Uma cópia só entra no cadastro após informar o número do Robot, dar um nome e salvar. Cancelar descarta o rascunho.',
            'Caso, nome, tipo, grupo e relação são editados na tabela. Parâmetros reúne fatores, ativação e vínculos.',
            'Alterações pendentes impedem a geração e ocultam saídas antigas. A guia 02 destaca lacunas e nomes de cópia, inclusive em projetos antigos.',
            'O maior número de caso simples pode ser informado para bloquear referências acima desse limite. Mantidos os critérios de cálculo e os formatos de arquivos.',
        ],
    },
    {
        'version': 'PY04',
        'date': '11/11/2026',
        'changes': [
            'ELU com vento principal e todos os fatores de PP/CP iguais a 1: descartadas hipóteses com outras variáveis acompanhantes, exceto temperatura atmosférica ou de equipamentos. ELS mantém o comportamento anterior.',
            'γ comum de variáveis condicionado a pelo menos 2 grupos cadastrados e ativos. Com um grupo, cada carregamento usa o próprio γ. A contagem independe da presença na combinação.',
            'Variáveis sem grupo contam por ação física; casos vinculados contam juntos. Grupos numéricos contam uma vez, independentemente da compatibilidade.',
            'Retirados os campos Prefixo dos nomes e Observações. Nomes passam a seguir família e sequência, inclusive em projetos antigos. Observações antigas são preservadas nos arquivos e na conferência.',
            'Restrições de presença e de principal de Q dispensam justificativa textual. Fatores manuais continuam exigindo fonte; a escolha de ψ efetivo mantém seu campo de critério.',
            'Incluída esta aba de histórico. Banco normativo e formatos de exportação para Robot, Excel e Word preservados.',
            'Recarga dos módulos de cálculo quando o Streamlit conservar uma revisão anterior durante a atualização do aplicativo.',
            'Atualização do Word (11/12/2026): quadro de carregamentos com grupos mesclados e tabelas editáveis por família, com nomes e coeficientes originais.',
            'Atualização da interface (10/12/2026): edição de caso, nome, tipo, grupo e relação na tabela; a guia 02 permanece aberta após gerar. Sem mudança nos critérios ou no JSON.',
        ],
    },
    {
        'version': 'PY03',
        'date': '27/10/2026',
        'changes': [
            'Incluído o tipo ELU/ELS ou ULS/SLS na segunda coluna das saídas TSV e Excel.',
            'Incluída exportação Word com lista editável das combinações selecionadas, nomes das ações e coeficientes com precisão preservada.',
        ],
    },
    {
        'version': 'PY02',
        'date': '30/09/2026',
        'changes': [
            'Seleção global de famílias, identificação automática da ação física e vínculo avançado entre casos.',
            'Permanentes favoráveis sem justificativa obrigatória, exportação Excel com casos numéricos e melhorias de contraste nas listas.',
            'Limites de geração mantidos como proteções internas, sem campos na interface.',
        ],
    },
]
