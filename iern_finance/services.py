
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import (
    Recebimento,
    Despesa,
    Compra,
    HistoricoCompra,
    Empresa,
    Produto,
    Oferta,
    PesquisaPreco,
    PropostaPesquisa,
    HistoricoPesquisa,
)


# =====================================================
#                  FINANCEIRO
# =====================================================


def validar_despesa(fonte, categoria, valor, despesa=None):
    if categoria == 'C' and not fonte.aceita_capital:
        raise ValidationError(
            "Esta fonte de recurso não permite despesas de Capital."
        )

    if categoria == 'U' and not fonte.aceita_custeio:
        raise ValidationError(
            "Esta fonte de recurso não permite despesas de Custeio."
        )

    total_recebido = (
        Recebimento.objects
        .filter(
            fonte=fonte,
            categoria=categoria
        )
        .aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    despesas = Despesa.objects.filter(
        fonte=fonte,
        categoria=categoria
    )

    if despesa and despesa.pk:
        despesas = despesas.exclude(pk=despesa.pk)

    total_gasto = (
        despesas.aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    if despesa and despesa.compra_id:
        compra = despesa.compra

        if compra.fonte_id != fonte.pk:
            raise ValidationError(
                "A fonte de recurso da despesa deve ser a mesma da compra."
            )

        if compra.categoria != categoria:
            raise ValidationError(
                "A categoria da despesa deve ser a mesma da compra."
            )

        if compra.valor_total != valor:
            raise ValidationError(
                "O valor da despesa deve corresponder ao total da compra."
            )

    saldo = total_recebido - total_gasto

    if valor > saldo:
        raise ValidationError(
            f"Saldo insuficiente! Disponível: R$ {saldo:.2f}"
        )


def validar_compra(compra, nova_compra=False):
    if nova_compra and compra.empresa.situacao == 'E':
        raise ValidationError(
            "Esta empresa está inadimplente e não pode realizar novas compras."
        )

    if compra.categoria == 'C' and not compra.fonte.aceita_capital:
        raise ValidationError(
            "Esta fonte de recurso não permite compras de Capital."
        )

    if compra.categoria == 'U' and not compra.fonte.aceita_custeio:
        raise ValidationError(
            "Esta fonte de recurso não permite compras de Custeio."
        )

    total_recebido = (
        Recebimento.objects
        .filter(
            fonte=compra.fonte,
            categoria=compra.categoria
        )
        .aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    despesas = Despesa.objects.filter(
        fonte=compra.fonte,
        categoria=compra.categoria
    ).exclude(compra_id=compra.pk)

    total_gasto = (
        despesas.aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    saldo = total_recebido - total_gasto

    if compra.valor_total > saldo:
        raise ValidationError(
            f"Saldo insuficiente! Disponível: R$ {saldo:.2f}"
        )



def calcular_saldo(fonte, categoria):
    total_recebido = (
        Recebimento.objects
        .filter(
            fonte=fonte,
            categoria=categoria
        )
        .aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    total_gasto = (
        Despesa.objects
        .filter(
            fonte=fonte,
            categoria=categoria
        )
        .aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    return total_recebido - total_gasto


def calcular_saldo_total(categoria):
    total_recebido = (
        Recebimento.objects
        .filter(categoria=categoria)
        .aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    total_gasto = (
        Despesa.objects
        .filter(categoria=categoria)
        .aggregate(total=Sum('valor'))['total']
        or Decimal('0.00')
    )

    return (
        total_recebido - total_gasto
    ).quantize(Decimal('0.01'))


def registrar_alteracao(
    compra,
    campo,
    valor_anterior,
    novo_valor,
    justificativa,
    usuario=None
):
    HistoricoCompra.objects.create(
        compra=compra,
        campo_alterado=campo,
        valor_anterior=str(valor_anterior),
        novo_valor=str(novo_valor),
        justificativa=justificativa,
        usuario=usuario
    )


# =====================================================
#              PESQUISAS DE PREÇOS
# =====================================================


def validar_pesquisa_em_andamento(pesquisa):
    """
    Impede alterações em pesquisas concluídas ou canceladas.
    """

    if pesquisa.situacao != 'A':
        raise ValidationError(
            "Esta pesquisa não pode mais ser alterada."
        )


def registrar_historico_pesquisa(
    pesquisa,
    acao,
    usuario=None,
    empresa_nome="",
    preco_anterior=None,
    preco_novo=None,
    justificativa="",
    detalhes=""
):
    """
    Registra uma ação e preserva os dados principais
    mesmo se a pesquisa ou proposta for excluída.
    """

    return HistoricoPesquisa.objects.create(
        pesquisa=pesquisa,
        codigo_pesquisa=pesquisa.codigo,
        produto_nome=pesquisa.produto.nome,
        acao=acao,
        empresa_nome=empresa_nome,
        preco_anterior=preco_anterior,
        preco_novo=preco_novo,
        justificativa=justificativa,
        detalhes=detalhes,
        usuario=usuario
    )


# =====================================================
#              CRIAR PESQUISA
# =====================================================


@transaction.atomic
def criar_pesquisa(
    produto,
    empresas_ids,
    observacoes="",
    usuario=None
):
    """
    Cria uma pesquisa com pelo menos três empresas.

    Cada proposta recebe uma cópia do preço atual
    cadastrado em Oferta.
    """

    produto_id = getattr(produto, 'pk', produto)

    try:
        produto = Produto.objects.get(pk=produto_id)
    except Produto.DoesNotExist:
        raise ValidationError("Produto não encontrado.")

    # Remove IDs repetidos, preservando a ordem.
    empresas_ids = list(dict.fromkeys(empresas_ids))

    if len(empresas_ids) < 3:
        raise ValidationError(
            "Uma pesquisa precisa ter pelo menos três empresas."
        )

    empresas = Empresa.objects.filter(
        pk__in=empresas_ids
    )

    empresas_por_id = {
        empresa.pk: empresa
        for empresa in empresas
    }

    if len(empresas_por_id) != len(empresas_ids):
        raise ValidationError(
            "Uma ou mais empresas selecionadas não existem."
        )

    ofertas = Oferta.objects.filter(
        produto=produto,
        empresa_id__in=empresas_ids
    )

    ofertas_por_empresa = {
        oferta.empresa_id: oferta
        for oferta in ofertas
    }

    for empresa_id in empresas_ids:
        empresa = empresas_por_id[empresa_id]

        if empresa.situacao == 'E':
            raise ValidationError(
                f"A empresa {empresa.nome} está inadimplente "
                "e não pode participar de uma nova pesquisa."
            )

        if empresa_id not in ofertas_por_empresa:
            raise ValidationError(
                f"A empresa {empresa.nome} não possui uma oferta "
                "cadastrada para este produto."
            )

    pesquisa = PesquisaPreco.objects.create(
        produto=produto,
        observacoes=observacoes,
        criado_por=usuario
    )

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='CRIACAO',
        usuario=usuario,
        detalhes="Pesquisa de preços criada."
    )

    for empresa_id in empresas_ids:
        empresa = empresas_por_id[empresa_id]
        oferta = ofertas_por_empresa[empresa_id]

        proposta = PropostaPesquisa.objects.create(
            pesquisa=pesquisa,
            empresa=empresa,
            preco=oferta.preco,
            adicionada_por=usuario
        )

        registrar_historico_pesquisa(
            pesquisa=pesquisa,
            acao='ADICAO',
            usuario=usuario,
            empresa_nome=empresa.nome,
            preco_novo=proposta.preco,
            detalhes="Empresa adicionada à pesquisa."
        )

    return pesquisa


# =====================================================
#              ADICIONAR PROPOSTA
# =====================================================


@transaction.atomic
def adicionar_proposta(
    pesquisa,
    empresa,
    usuario=None
):
    """
    Adiciona uma empresa à pesquisa usando o preço atual
    da Oferta como valor inicial da proposta.
    """

    pesquisa = PesquisaPreco.objects.select_for_update().get(
        pk=pesquisa.pk
    )

    validar_pesquisa_em_andamento(pesquisa)

    empresa_id = getattr(empresa, 'pk', empresa)

    try:
        empresa = Empresa.objects.get(pk=empresa_id)
    except Empresa.DoesNotExist:
        raise ValidationError("Empresa não encontrada.")

    if empresa.situacao == 'E':
        raise ValidationError(
            "Esta empresa está inadimplente e não pode participar."
        )

    if PropostaPesquisa.objects.filter(
        pesquisa=pesquisa,
        empresa=empresa
    ).exists():
        raise ValidationError(
            "Esta empresa já participa da pesquisa."
        )

    try:
        oferta = Oferta.objects.get(
            empresa=empresa,
            produto=pesquisa.produto
        )
    except Oferta.DoesNotExist:
        raise ValidationError(
            "Esta empresa não possui uma oferta cadastrada "
            "para o produto pesquisado."
        )

    proposta = PropostaPesquisa.objects.create(
        pesquisa=pesquisa,
        empresa=empresa,
        preco=oferta.preco,
        adicionada_por=usuario
    )

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='ADICAO',
        usuario=usuario,
        empresa_nome=empresa.nome,
        preco_novo=proposta.preco,
        detalhes="Empresa adicionada à pesquisa."
    )

    return proposta


# =====================================================
#              ALTERAR PREÇO
# =====================================================


@transaction.atomic
def alterar_preco_proposta(
    proposta,
    novo_preco,
    justificativa,
    usuario=None
):
    """
    Altera o preço de uma proposta.

    A justificativa é obrigatória e o valor anterior
    permanece registrado no histórico.
    """

    proposta = PropostaPesquisa.objects.select_for_update().get(
        pk=proposta.pk
    )

    pesquisa = PesquisaPreco.objects.select_for_update().get(
        pk=proposta.pesquisa_id
    )

    validar_pesquisa_em_andamento(pesquisa)

    if not justificativa or not justificativa.strip():
        raise ValidationError(
            "É obrigatório informar uma justificativa para alterar o preço."
        )

    try:
        novo_preco = Decimal(str(novo_preco))
    except Exception:
        raise ValidationError("Informe um preço válido.")

    if not novo_preco.is_finite() or novo_preco < Decimal('0.01'):
        raise ValidationError(
            "O preço deve ser maior que zero."
        )

    if novo_preco.as_tuple().exponent < -2:
        raise ValidationError(
            "O preço deve possuir no máximo duas casas decimais."
        )

    valor_anterior = proposta.preco

    if valor_anterior == novo_preco:
        raise ValidationError(
            "O novo preço é igual ao preço atual."
        )

    proposta.preco = novo_preco
    proposta.save(update_fields=['preco'])

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='PRECO',
        usuario=usuario,
        empresa_nome=proposta.empresa.nome,
        preco_anterior=valor_anterior,
        preco_novo=novo_preco,
        justificativa=justificativa.strip(),
        detalhes="Preço da proposta alterado."
    )

    return proposta


# =====================================================
#              REMOVER PROPOSTA
# =====================================================


@transaction.atomic
def remover_proposta(
    proposta,
    usuario=None
):
    """
    Remove uma empresa da pesquisa em andamento.

    A pesquisa precisa continuar com pelo menos três
    propostas após a remoção.
    """

    proposta = PropostaPesquisa.objects.select_for_update().get(
        pk=proposta.pk
    )

    pesquisa = PesquisaPreco.objects.select_for_update().get(
        pk=proposta.pesquisa_id
    )

    validar_pesquisa_em_andamento(pesquisa)

    quantidade_propostas = pesquisa.propostas.count()

    if quantidade_propostas <= 3:
        raise ValidationError(
            "A empresa não pode ser removida, pois a pesquisa "
            "precisa manter pelo menos três participantes."
        )

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='REMOCAO',
        usuario=usuario,
        empresa_nome=proposta.empresa.nome,
        preco_anterior=proposta.preco,
        detalhes="Empresa removida da pesquisa."
    )

    proposta.delete()


# =====================================================
#              CONCLUIR PESQUISA
# =====================================================


@transaction.atomic
def concluir_pesquisa(
    pesquisa,
    vencedor,
    justificativa="",
    usuario=None
):
    """
    Conclui a pesquisa com a escolha manual do vencedor.

    Se o vencedor não tiver o menor preço, exige
    justificativa.
    """

    pesquisa = PesquisaPreco.objects.select_for_update().get(
        pk=pesquisa.pk
    )

    validar_pesquisa_em_andamento(pesquisa)

    if pesquisa.propostas.count() < 3:
        raise ValidationError(
            "A pesquisa precisa ter pelo menos três propostas."
        )

    vencedor_id = getattr(vencedor, 'pk', vencedor)

    try:
        proposta_vencedora = (
            PropostaPesquisa.objects
            .select_for_update()
            .get(
                pk=vencedor_id,
                pesquisa=pesquisa
            )
        )
    except PropostaPesquisa.DoesNotExist:
        raise ValidationError(
            "O vencedor selecionado não pertence a esta pesquisa."
        )

    menor_preco = pesquisa.propostas.order_by(
        'preco'
    ).values_list(
        'preco',
        flat=True
    ).first()

    escolheu_menor_preco = (
        proposta_vencedora.preco == menor_preco
    )

    if not escolheu_menor_preco:
        if not justificativa or not justificativa.strip():
            raise ValidationError(
                "É obrigatório justificar a escolha de uma empresa "
                "que não apresentou o menor preço."
            )

    pesquisa.vencedor = proposta_vencedora
    pesquisa.justificativa_vencedor = (
        justificativa.strip()
        if justificativa
        else ""
    )
    pesquisa.situacao = 'C'
    pesquisa.data_conclusao = timezone.now()
    pesquisa.concluido_por = usuario

    pesquisa.save(
        update_fields=[
            'vencedor',
            'justificativa_vencedor',
            'situacao',
            'data_conclusao',
            'concluido_por'
        ]
    )

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='VENCEDOR',
        usuario=usuario,
        empresa_nome=proposta_vencedora.empresa.nome,
        preco_novo=proposta_vencedora.preco,
        justificativa=pesquisa.justificativa_vencedor,
        detalhes=(
            f"Menor preço identificado: R$ {menor_preco:.2f}. "
            "Vencedor selecionado manualmente."
        )
    )

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='CONCLUSAO',
        usuario=usuario,
        empresa_nome=proposta_vencedora.empresa.nome,
        preco_novo=proposta_vencedora.preco,
        justificativa=pesquisa.justificativa_vencedor,
        detalhes="Pesquisa concluída."
    )

    return pesquisa


# =====================================================
#              CANCELAR PESQUISA
# =====================================================


@transaction.atomic
def cancelar_pesquisa(
    pesquisa,
    justificativa,
    usuario=None
):
    """
    Cancela uma pesquisa em andamento.

    As propostas e os participantes são preservados.
    """

    pesquisa = PesquisaPreco.objects.select_for_update().get(
        pk=pesquisa.pk
    )

    validar_pesquisa_em_andamento(pesquisa)

    if not justificativa or not justificativa.strip():
        raise ValidationError(
            "É obrigatório informar uma justificativa para cancelar a pesquisa."
        )

    pesquisa.situacao = 'X'
    pesquisa.justificativa_cancelamento = justificativa.strip()
    pesquisa.data_cancelamento = timezone.now()
    pesquisa.cancelado_por = usuario

    pesquisa.save(
        update_fields=[
            'situacao',
            'justificativa_cancelamento',
            'data_cancelamento',
            'cancelado_por'
        ]
    )

    registrar_historico_pesquisa(
        pesquisa=pesquisa,
        acao='CANCELAMENTO',
        usuario=usuario,
        justificativa=justificativa.strip(),
        detalhes="Pesquisa cancelada."
    )

    return pesquisa


# =====================================================
#              EXCLUIR PESQUISA
# =====================================================


@transaction.atomic
def excluir_pesquisa(pesquisa):
    """
    Exclui somente pesquisas em andamento.

    Pesquisas concluídas ou canceladas são preservadas.
    """

    pesquisa = PesquisaPreco.objects.select_for_update().get(
        pk=pesquisa.pk
    )

    validar_pesquisa_em_andamento(pesquisa)

    pesquisa.delete()



# =======================================
#             AUTENTICAÇÃO
# =======================================

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'login'