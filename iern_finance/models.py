
from django.db import models
from django.core.validators import MinValueValidator
from django.conf import settings
from decimal import Decimal, ROUND_HALF_UP
from django.core.exceptions import ValidationError

class Empresa(models.Model):
    SITUACAO_CHOICES = [
        ('E', 'Inadimplente'),
        ('A', 'Adimplente'),
    ]

    nome = models.CharField(max_length=100)
    responsavel = models.CharField(max_length=100)
    cnpj = models.CharField(max_length=14, unique=True)
    numero = models.CharField(max_length=15, blank=True, default="")
    email = models.EmailField(unique=True)
    endereco = models.CharField(max_length=100)
    detalhes = models.TextField(max_length=1000, blank=True)

    situacao = models.CharField(
        max_length=1,
        choices=SITUACAO_CHOICES,
        default='A'
    )

    def __str__(self):
        return self.nome

class HistoricoEmpresa(models.Model):

    ACAO_CHOICES = [
        ('CADASTRO', 'Empresa cadastrada'),
        ('ALTERACAO', 'Dados alterados'),
    ]

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='historicos'
    )

    empresa_nome = models.CharField(max_length=100)

    acao = models.CharField(
        max_length=10,
        choices=ACAO_CHOICES
    )

    campo_alterado = models.CharField(max_length=100)

    valor_anterior = models.TextField(blank=True)

    novo_valor = models.TextField(blank=True)

    justificativa = models.TextField(blank=True)

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='historicos_empresas'
    )

    data_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-data_registro']

    def __str__(self):
        return f'{self.empresa_nome} - {self.get_acao_display()}'


class Produto(models.Model):
    CATEGORIAS_CHOICES = [
        ('A', 'Alimento'),
        ('L', 'Limpeza'),
        ('E', 'Eletrônicos'),
        ('O', 'Outro'),
    ]

    UNIDADE_CHOICES = [
        ('KG', 'kg'),
        ('G', 'g'),
        ('UN', 'un'),
        ('MG', 'mg'),
        ('L', 'l'),
        ('ML', 'ml'),
        ('M', 'm'),
        ('CM', 'cm'),
        ('PC', 'pc'),
        ('CX', 'cx'),
        ('N', 'Não especificado'),
    ]

    nome = models.CharField(max_length=100)
    descricao = models.TextField(blank=True)

    categoria = models.CharField(
        max_length=1,
        choices=CATEGORIAS_CHOICES,
        default='O'
    )

    unidade_de_medida = models.CharField(
        max_length=2,
        choices=UNIDADE_CHOICES,
        default='N'
    )

    quantidade = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        validators=[MinValueValidator(0.001)]
    )

    def __str__(self):
        return self.nome


class Oferta(models.Model):
    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.CASCADE,
        related_name='ofertas'
    )

    produto = models.ForeignKey(
        Produto,
        on_delete=models.CASCADE,
        related_name='ofertas'
    )

    preco = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    descricao = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['empresa', 'produto'],
                name='empresa_produto_unicos'
            )
        ]

    def __str__(self):
        return f"{self.produto.nome} - {self.empresa.nome}"


class FonteRecurso(models.Model):
    nome = models.CharField(max_length=100, unique=True)
    detalhes = models.TextField(blank=True)

    aceita_capital = models.BooleanField(default=True)
    aceita_custeio = models.BooleanField(default=True)

    def __str__(self):
        return self.nome


class Recebimento(models.Model):
    CATEGORIA_CHOICES = [
        ('C', 'Capital'),
        ('U', 'Custeio'),
    ]

    fonte = models.ForeignKey(
        FonteRecurso,
        on_delete=models.PROTECT,
        related_name='recebimentos'
    )

    categoria = models.CharField(
        max_length=1,
        choices=CATEGORIA_CHOICES
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    data_recebimento = models.DateField()
    descricao = models.TextField(blank=True)

    def clean(self):
        super().clean()

        if not self.fonte_id or not self.categoria:
            return

        if self.categoria == 'C' and not self.fonte.aceita_capital:
            raise ValidationError(
                "Esta fonte de recurso não permite recebimentos de Capital."
            )

        if self.categoria == 'U' and not self.fonte.aceita_custeio:
            raise ValidationError(
                "Esta fonte de recurso não permite recebimentos de Custeio."
            )

    def __str__(self):
        return f"{self.fonte.nome} - R$ {self.valor}"


class Despesa(models.Model):
    CATEGORIA_CHOICES = [
        ('C', 'Capital'),
        ('U', 'Custeio'),
    ]

    fonte = models.ForeignKey(
        FonteRecurso,
        on_delete=models.PROTECT,
        related_name='despesas'
    )

    categoria = models.CharField(
        max_length=1,
        choices=CATEGORIA_CHOICES
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    compra = models.OneToOneField(
        'Compra',
        on_delete=models.PROTECT,
        related_name='despesa',
        null=True,
        blank=True
    )

    data_despesa = models.DateField()
    descricao = models.TextField()

    def __str__(self):
        return f"{self.fonte.nome} - R$ {self.valor}"

    def clean(self):
        super().clean()

        if not self.fonte_id or not self.categoria or self.valor is None:
            return

        from .services import validar_despesa

        validar_despesa(
            self.fonte,
            self.categoria,
            self.valor,
            despesa=self
        )


class Compra(models.Model):
    CATEGORIA_CHOICES = [
        ('C', 'Capital'),
        ('U', 'Custeio'),
    ]

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name='compras'
    )

    fonte = models.ForeignKey(
        FonteRecurso,
        on_delete=models.PROTECT,
        related_name='compras'
    )

    categoria = models.CharField(
        max_length=1,
        choices=CATEGORIA_CHOICES
    )

    data_compra = models.DateField()

    def __str__(self):
        return f"Compra #{self.pk} - {self.empresa.nome}"

    @property
    def valor_total(self):
        return sum(
            (item.subtotal for item in self.itens.all()),
            Decimal('0.00')
        )


class ItemCompra(models.Model):
    compra = models.ForeignKey(
        Compra,
        on_delete=models.CASCADE,
        related_name='itens'
    )

    produto = models.ForeignKey(
        Produto,
        on_delete=models.PROTECT,
        related_name='itens_compra'
    )

    quantidade = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        validators=[MinValueValidator(0.001)]
    )

    preco_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    @property
    def subtotal(self):
        valor = self.quantidade * self.preco_unitario

        return valor.quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

    def __str__(self):
        return f"{self.produto.nome} - Compra #{self.compra_id}"


class HistoricoCompra(models.Model):
    compra = models.ForeignKey(
        Compra,
        on_delete=models.PROTECT,
        related_name='historico_alteracoes'
    )

    campo_alterado = models.CharField(max_length=100)
    valor_anterior = models.TextField(blank=True)
    novo_valor = models.TextField(blank=True)
    justificativa = models.TextField()

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='alteracoes_compras'
    )

    data_alteracao = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-data_alteracao']

    def __str__(self):
        return f"Alteração da compra #{self.compra_id}"


# =====================================================
#                  PESQUISAS DE PREÇOS
# =====================================================


class PesquisaPreco(models.Model):
    SITUACAO_CHOICES = [
        ('A', 'Em andamento'),
        ('C', 'Concluída'),
        ('X', 'Cancelada'),
    ]

    codigo = models.CharField(
        max_length=12,
        unique=True,
        editable=False,
        null=True,
        blank=True
    )

    produto = models.ForeignKey(
        Produto,
        on_delete=models.PROTECT,
        related_name='pesquisas_preco'
    )

    data_criacao = models.DateTimeField(auto_now_add=True)

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pesquisas_criadas'
    )

    situacao = models.CharField(
        max_length=1,
        choices=SITUACAO_CHOICES,
        default='A'
    )

    observacoes = models.TextField(blank=True)

    vencedor = models.ForeignKey(
        'PropostaPesquisa',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pesquisas_vencidas'
    )

    justificativa_vencedor = models.TextField(blank=True)

    data_conclusao = models.DateTimeField(
        null=True,
        blank=True
    )

    concluido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pesquisas_concluidas'
    )

    justificativa_cancelamento = models.TextField(blank=True)

    data_cancelamento = models.DateTimeField(
        null=True,
        blank=True
    )

    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pesquisas_canceladas'
    )

    class Meta:
        ordering = ['-data_criacao']

    def save(self, *args, **kwargs):
        nova_pesquisa = self.pk is None

        super().save(*args, **kwargs)

        # O código usa o ID gerado pelo banco.
        # Assim, cada pesquisa recebe um identificador único.
        if nova_pesquisa and not self.codigo:
            self.codigo = f'PES-{self.pk:04d}'

            type(self).objects.filter(pk=self.pk).update(
                codigo=self.codigo
            )

    def clean(self):
        super().clean()

        if self.vencedor_id:
            if self.pk and self.vencedor.pesquisa_id != self.pk:
                from django.core.exceptions import ValidationError

                raise ValidationError({
                    'vencedor': 'A proposta escolhida não pertence a esta pesquisa.'
                })

    def __str__(self):
        return self.codigo or f'Pesquisa #{self.pk}'


class PropostaPesquisa(models.Model):
    pesquisa = models.ForeignKey(
        PesquisaPreco,
        on_delete=models.CASCADE,
        related_name='propostas'
    )

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name='propostas_pesquisa'
    )

    # Cópia do preço da Oferta no momento da inclusão.
    # Alterações posteriores na Oferta não modificam este valor.
    preco = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    data_adicao = models.DateTimeField(auto_now_add=True)

    adicionada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='propostas_adicionadas'
    )

    class Meta:
        ordering = ['preco', 'empresa__nome']

        constraints = [
            models.UniqueConstraint(
                fields=['pesquisa', 'empresa'],
                name='empresa_unica_por_pesquisa'
            )
        ]

    def __str__(self):
        return f'{self.empresa.nome} - R$ {self.preco}'


class HistoricoPesquisa(models.Model):
    ACAO_CHOICES = [
        ('CRIACAO', 'Pesquisa criada'),
        ('ADICAO', 'Empresa adicionada'),
        ('REMOCAO', 'Empresa removida'),
        ('PRECO', 'Preço alterado'),
        ('VENCEDOR', 'Vencedor selecionado'),
        ('CONCLUSAO', 'Pesquisa concluída'),
        ('CANCELAMENTO', 'Pesquisa cancelada'),
    ]

    pesquisa = models.ForeignKey(
        PesquisaPreco,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='historicos'
    )

    # Cópias para preservar a identificação mesmo se a pesquisa
    # for posteriormente excluída.
    codigo_pesquisa = models.CharField(max_length=12)
    produto_nome = models.CharField(max_length=100, blank=True)

    acao = models.CharField(
        max_length=15,
        choices=ACAO_CHOICES
    )

    empresa_nome = models.CharField(
        max_length=100,
        blank=True
    )

    preco_anterior = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    preco_novo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    justificativa = models.TextField(blank=True)

    detalhes = models.TextField(blank=True)

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='historicos_pesquisas'
    )

    data_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-data_registro']

    def __str__(self):
        return f'{self.get_acao_display()} - {self.codigo_pesquisa}'


class NotaFiscal(models.Model):
    compra = models.OneToOneField(
        Compra,
        on_delete=models.PROTECT,
        related_name='nota_fiscal'
    )

    numero = models.CharField(max_length=50)

    data_emissao = models.DateField()

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)]
    )

    arquivo = models.FileField(
        upload_to='notas_fiscais/'
    )

    data_cadastro = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Nota Fiscal {self.numero} - Compra #{self.compra_id}'