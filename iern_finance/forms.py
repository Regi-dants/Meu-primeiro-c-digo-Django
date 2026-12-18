import re
from .formatadores import formatar_cnpj, formatar_telefone
from django.core.exceptions import ValidationError
import json
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.models import Group
from .permissoes import (
    GRUPO_TI,
    GRUPO_DIRETOR,
    GRUPO_TESOUREIRA,
    pode_atribuir_perfil,
)
from django import forms
from django.forms import inlineformset_factory
from decimal import Decimal, InvalidOperation
from .models import (
    Empresa,
    Produto,
    Oferta,
    FonteRecurso,
    Recebimento,
    Despesa,
    Compra,
    ItemCompra,
    PesquisaPreco,
    PropostaPesquisa,
    NotaFiscal,
)

# =======================================
#               funções
# =======================================
class DecimalSemZerosNumberInput(forms.NumberInput):
    def format_value(self, value):
        if value is None:
            return None

        try:
            valor = format(Decimal(str(value)), 'f')

            if '.' in valor:
                valor = valor.rstrip('0').rstrip('.')

            return valor

        except (TypeError, ValueError, InvalidOperation):
            return super().format_value(value)

# =======================================
#               EMPRESA
# =======================================

class EmpresaForm(forms.ModelForm):
    cnpj = forms.CharField(
        max_length=18,
        label="CNPJ",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Digite o CNPJ da Empresa...",
            "maxlength": "18",
            "autocomplete": "off",
        })
    )
    justificativa = forms.CharField(
        label='Justificativa da alteração',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Explique o motivo da alteração...'
    })
)
    class Meta:
        model = Empresa
        fields = (
            "nome",
            "responsavel",
            "cnpj",
            "numero",
            "email",
            "detalhes",
            "situacao",
            "endereco",
        )

        widgets = {
            "nome": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Digite o nome da Empresa..."
            }),
            "responsavel": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Digite o nome do Responsável..."
            }),
            "numero": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Digite o Número de Contato..."
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control",
                "placeholder": "Digite o Email da Empresa..."
            }),
            "detalhes": forms.Textarea(attrs={
                "class": "form-control",
                "placeholder": "Detalhes sobre a Empresa..."
            }),
            "situacao": forms.Select(attrs={
                "class": "form-control"
            }),
            "endereco": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Digite o Endereço da Empresa..."
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance and self.instance.pk:
            self.initial['cnpj'] = formatar_cnpj(
                self.instance.cnpj
            )

            self.initial['numero'] = formatar_telefone(
                self.instance.numero
            )

    def clean_cnpj(self):
        valor = self.cleaned_data.get("cnpj", "").strip().upper()
        # Aceita apenas letras, números e pontuação permitida.
        if not re.fullmatch(r"[A-Z0-9./\-\s]+", valor):
            raise ValidationError(
                "O CNPJ contém caracteres inválidos."
            )
        # Remove a pontuação e os espaços.
        cnpj = re.sub(r"[./\-\s]", "", valor)
        # As primeiras 12 posições podem ser alfanuméricas.
        # As duas últimas precisam ser numéricas.
        if not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", cnpj):
            raise ValidationError(
                "O CNPJ deve possuir 14 caracteres."
            )
        pesos_primeiro_dv = [ 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2 ]
        pesos_segundo_dv = [ 6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2 ]
        def calcular_dv(base, pesos):
            soma = sum( (ord(caractere) - 48) * peso for caractere, peso in zip(base, pesos)
            )
            resto = soma % 11
            return "0" if resto < 2 else str(11 - resto)
        primeiro_dv = calcular_dv( cnpj[:12], pesos_primeiro_dv )

        if cnpj[12] != primeiro_dv:
            raise ValidationError( "O primeiro dígito verificador do CNPJ é inválido." )
        segundo_dv = calcular_dv( cnpj[:13], pesos_segundo_dv )
        if cnpj[13] != segundo_dv:
            raise ValidationError( "O segundo dígito verificador do CNPJ é inválido." )
        # Verifica duplicidade, inclusive durante uma edição.
        duplicado = Empresa.objects.filter(cnpj=cnpj)
        if self.instance.pk:
            duplicado = duplicado.exclude(pk=self.instance.pk)
        if duplicado.exists():
            raise ValidationError( "Já existe uma empresa cadastrada com esse CNPJ." )
        return cnpj
    def clean_numero(self):
        numero = self.cleaned_data.get("numero", "")
        numero = re.sub(r'\D', '', numero)
        if numero and len(numero) not in (10, 11):
            raise ValidationError(
                "Informe um telefone válido com DDD."
            )
        return numero
    def clean(self):
        cleaned_data = super().clean()
        # Cadastro não exige justificativa.
        if not self.instance.pk:
            return cleaned_data
        campos_cadastrais = [
            'nome',
            'responsavel',
            'cnpj',
            'numero',
            'email',
            'detalhes',
            'endereco',
        ]
        houve_alteracao = False
        for campo in campos_cadastrais:
            valor_novo = cleaned_data.get(campo)
            valor_antigo = getattr(self.instance, campo)
            if valor_novo != valor_antigo:
                houve_alteracao = True
                break
        justificativa = cleaned_data.get('justificativa', '').strip()
        if houve_alteracao and not justificativa:
            self.add_error(
                'justificativa',
                'Informe o motivo da alteração dos dados cadastrais.'
            )
        cleaned_data['justificativa'] = justificativa
        return cleaned_data


# =======================================
#               PRODUTO
# =======================================

class ProdutoForm(forms.ModelForm):
    class Meta:
        model = Produto
        fields = (
            "nome",
            "descricao",
            "categoria",
            "unidade_de_medida",
            "quantidade",
        )

        widgets = {
            "nome": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nome do produto..."
            }),
            "descricao": forms.Textarea(attrs={
                "class": "form-control",
                "placeholder": "Descrição do produto...",
                "rows": 3
            }),
            "categoria": forms.Select(attrs={
                "class": "form-control"
            }),
            "unidade_de_medida": forms.Select(attrs={
                "class": "form-control"
            }),
            'quantidade': DecimalSemZerosNumberInput(attrs={
            'class': 'form-control',
            'step': '0.001',
            'min': '0.001'
        }),
        }


# =======================================
#               OFERTA
# =======================================

class OfertaForm(forms.ModelForm):
    class Meta:
        model = Oferta
        fields = ("empresa", "preco", "descricao")

        widgets = {
            "empresa": forms.Select(attrs={
                "class": "form-control"
            }),
            "preco": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0.01"
            }),
            "descricao": forms.Textarea(attrs={
                "class": "form-control",
                "placeholder": "Detalhes desta oferta...",
                "rows": 3
            }),
        }


ProdutoOfertaFormSet = inlineformset_factory(
    Produto,
    Oferta,
    form=OfertaForm,
    extra=1,
    can_delete=True
)


class OfertaEdicaoForm(forms.ModelForm):
    class Meta:
        model = Oferta
        fields = ('preco', 'descricao')

        widgets = {
            'preco': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01'
            }),

            'descricao': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Detalhes desta oferta...'
            }),
        }


# =======================================
#             RECEBIMENTOS
# =======================================

class RecebimentoForm(forms.ModelForm):
    class Meta:
        model = Recebimento
        fields = (
            'fonte',
            'categoria',
            'valor',
            'data_recebimento',
            'descricao'
        )

        widgets = {
            'fonte': forms.Select(attrs={
                'class': 'form-control'
            }),

            'categoria': forms.Select(attrs={
                'class': 'form-control'
            }),

            'valor': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01',
                'placeholder': 'Digite o valor recebido...'
            }),

            'data_recebimento': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date'
            }),

            'descricao': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Descreva a origem ou finalidade do recebimento...'
            }),
        }


# =======================================
#               DESPESAS
# =======================================

class DespesaForm(forms.ModelForm):
    class Meta:
        model = Despesa
        fields = (
            'fonte',
            'categoria',
            'valor',
            'data_despesa',
            'descricao'
        )


# =======================================
#                COMPRAS
# =======================================

class CompraForm(forms.ModelForm):
    class Meta:
        model = Compra
        fields = (
            'empresa',
            'fonte',
            'categoria',
            'data_compra'
        )

        widgets = {
            'empresa': forms.Select(attrs={
                'class': 'form-control'
            }),
            'fonte': forms.Select(attrs={
                'class': 'form-control'
            }),
            'categoria': forms.Select(attrs={
                'class': 'form-control'
            }),
            'data_compra': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date'
            }),
        }


class ProdutoPorEmpresaSelect(forms.Select):

    def create_option(
        self, name, value, label, selected,
        index, subindex=None, attrs=None
    ):
        option = super().create_option(
            name,
            value,
            label,
            selected,
            index,
            subindex=subindex,
            attrs=attrs
        )

        produto = getattr(value, 'instance', None)

        if produto:
            ofertas = produto.ofertas.values_list(
                'empresa_id',
                'preco'
            )

            precos = {
                str(empresa_id): str(preco)
                for empresa_id, preco in ofertas
            }

            option['attrs']['data-empresas'] = ','.join(
                precos.keys()
            )

            option['attrs']['data-precos'] = json.dumps(precos)

        return option


class ItemCompraForm(forms.ModelForm):

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.empresa = empresa

        if empresa is not None:
            produtos = Produto.objects.filter(
                ofertas__empresa=empresa
            ).distinct()

            if self.instance.pk:
                produtos = produtos | Produto.objects.filter(
                    pk=self.instance.produto_id
                ).distinct()

            self.fields['produto'].queryset = produtos

        else:
            self.fields['produto'].queryset = Produto.objects.all()

    def clean_produto(self):
        produto = self.cleaned_data.get('produto')

        if produto and self.empresa:

            # Permitir manter o produto que já pertence ao item histórico.
            if (
                self.instance.pk
                and produto.pk == self.instance.produto_id
            ):
                return produto

            # Produtos novos ou substituídos precisam possuir oferta atual.
            pertence_empresa = produto.ofertas.filter(
                empresa=self.empresa
            ).exists()

            if not pertence_empresa:
                raise forms.ValidationError(
                    'Este produto não possui oferta para a empresa selecionada.'
                )

        return produto

    class Meta:
        model = ItemCompra
        fields = (
            'produto',
            'quantidade',
            'preco_unitario'
        )

        widgets = {
            'produto': ProdutoPorEmpresaSelect(attrs={
                'class': 'form-control'
            }),
            'quantidade': DecimalSemZerosNumberInput(attrs={
            'class': 'form-control',
            'step': '0.001',
            'min': '0.001'
            
        }),
            'preco_unitario': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01'
            }),
        }


CompraItemFormSet = inlineformset_factory(
    Compra,
    ItemCompra,
    form=ItemCompraForm,
    extra=1,
    can_delete=True,
    min_num=1,
    validate_min=True
)

class CompraEdicaoForm(forms.ModelForm):
    empresa = forms.ModelChoiceField(
        queryset=Empresa.objects.all(),
        disabled=True,
        label='Empresa fornecedora',
        widget=forms.Select(attrs={
            'class': 'form-control'
        })
    )

    justificativa = forms.CharField(
        label='Justificativa da alteração',
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Explique o motivo da correção...'
        })
    )

    class Meta:
        model = Compra
        fields = (
            'empresa',
            'fonte',
            'categoria',
            'data_compra'
        )

CompraItemEdicaoFormSet = inlineformset_factory(
    Compra,
    ItemCompra,
    form=ItemCompraForm,
    extra=1,
    can_delete=True,
    min_num=1,
    validate_min=True
)


# =======================================
#             FONTE DE RECURSO
# =======================================

class FonteRecursoForm(forms.ModelForm):
    class Meta:
        model = FonteRecurso
        fields = (
            'nome',
            'detalhes',
            'aceita_capital',
            'aceita_custeio',
        )

        widgets = {
            'nome': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nome da fonte de recurso...'
            }),

            'detalhes': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Detalhes sobre a fonte...',
                'rows': 3
            }),

            'aceita_capital': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),

            'aceita_custeio': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }
    def clean(self):
        cleaned_data = super().clean()

        aceita_capital = cleaned_data.get('aceita_capital')
        aceita_custeio = cleaned_data.get('aceita_custeio')

        if not aceita_capital and not aceita_custeio:
            raise ValidationError(
                'A fonte precisa aceitar pelo menos uma categoria: Capital ou Custeio.'
            )

        # Protege o histórico de Capital.
        if self.instance.pk and aceita_capital is False:
            possui_movimentacoes = (
                Recebimento.objects.filter(
                    fonte=self.instance,
                    categoria='C'
                ).exists()
                or Despesa.objects.filter(
                    fonte=self.instance,
                    categoria='C'
                ).exists()
                or Compra.objects.filter(
                    fonte=self.instance,
                    categoria='C'
                ).exists()
            )

            if possui_movimentacoes:
                self.add_error(
                    'aceita_capital',
                    'Não é possível desativar Capital porque esta fonte já possui movimentações dessa categoria.'
                )

        # Protege o histórico de Custeio.
        if self.instance.pk and aceita_custeio is False:
            possui_movimentacoes = (
                Recebimento.objects.filter(
                    fonte=self.instance,
                    categoria='U'
                ).exists()
                or Despesa.objects.filter(
                    fonte=self.instance,
                    categoria='U'
                ).exists()
                or Compra.objects.filter(
                    fonte=self.instance,
                    categoria='U'
                ).exists()
            )

            if possui_movimentacoes:
                self.add_error(
                    'aceita_custeio',
                    'Não é possível desativar Custeio porque esta fonte já possui movimentações dessa categoria.'
                )

        return cleaned_data


# =====================================================
#               PESQUISAS DE PREÇOS
# =====================================================

class ProdutoPesquisaSelect(forms.Select):

    def create_option(
        self, name, value, label, selected,
        index, subindex=None, attrs=None
    ):
        option = super().create_option(
            name,
            value,
            label,
            selected,
            index,
            subindex=subindex,
            attrs=attrs
        )

        produto = getattr(value, 'instance', None)

        if produto:
            ofertas = (
                Oferta.objects
                .filter(
                    produto=produto,
                    empresa__situacao='A'
                )
                .select_related('empresa')
                .order_by('empresa__nome')
            )

            empresas = []
            cnpjs = {}

            for oferta in ofertas:
                empresa_id = str(oferta.empresa_id)

                empresas.append(empresa_id)

                cnpjs[empresa_id] = (
                    oferta.empresa.cnpj or ''
                )

            option['attrs']['data-empresas'] = ','.join(empresas)

            option['attrs']['data-cnpjs'] = json.dumps(
                cnpjs,
                ensure_ascii=False
            )

        return option
# =======================================
#             CRIAR PESQUISA
# =======================================

class CriarPesquisaForm(forms.ModelForm):

    empresas = forms.ModelMultipleChoiceField(
        queryset=Empresa.objects.none(),
        label='Empresas participantes',
        required=True,
        widget=forms.SelectMultiple(attrs={
            'class': 'form-control'
        })
    )

    class Meta:
        model = PesquisaPreco
        fields = (
            'produto',
            'observacoes',
        )

        widgets = {
            'produto': ProdutoPesquisaSelect(attrs={
            'class': 'form-control'
            }),

            'observacoes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Observações sobre a pesquisa...'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['empresas'].queryset = (
            Empresa.objects
            .filter(situacao='A')
            .order_by('nome')
        )

    def clean_empresas(self):
        empresas = self.cleaned_data.get('empresas')

        if not empresas or empresas.count() < 3:
            raise forms.ValidationError(
                'Selecione pelo menos três empresas.'
            )

        produto = self.cleaned_data.get('produto')

        if produto:
            empresas_sem_oferta = empresas.exclude(
                ofertas__produto=produto
            )

            if empresas_sem_oferta.exists():
                nomes = ', '.join(
                    empresas_sem_oferta.values_list('nome', flat=True)
                )

                raise forms.ValidationError(
                    f'Estas empresas não possuem oferta para o produto: {nomes}.'
                )

        return empresas


# =======================================
#            ADICIONAR PROPOSTA
# =======================================

class AdicionarPropostaForm(forms.Form):

    empresa = forms.ModelChoiceField(
        queryset=Empresa.objects.none(),
        label='Empresa',
        widget=forms.Select(attrs={
            'class': 'form-control'
        })
    )

    def __init__(self, *args, pesquisa=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.pesquisa = pesquisa

        if pesquisa:
            self.fields['empresa'].queryset = (
                Empresa.objects
                .filter(
                    situacao='A',
                    ofertas__produto=pesquisa.produto
                )
                .exclude(
                    propostas_pesquisa__pesquisa=pesquisa
                )
                .distinct()
                .order_by('nome')
            )


# =======================================
#             ALTERAR PREÇO
# =======================================

class AlterarPrecoPropostaForm(forms.Form):

    novo_preco = forms.DecimalField(
        label='Novo preço',
        min_value=Decimal('0.01'),
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01'
        })
    )

    justificativa = forms.CharField(
        label='Justificativa da alteração',
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Explique o motivo da alteração do preço...'
        })
    )

    def clean_justificativa(self):
        justificativa = self.cleaned_data.get('justificativa', '')

        if not justificativa.strip():
            raise forms.ValidationError(
                'A justificativa é obrigatória.'
            )

        return justificativa.strip()


# =======================================
#             CONCLUIR PESQUISA
# =======================================

class ConcluirPesquisaForm(forms.Form):

    vencedor = forms.ModelChoiceField(
        queryset=PropostaPesquisa.objects.none(),
        label='Empresa vencedora',
        widget=forms.Select(attrs={
            'class': 'form-control'
        })
    )

    justificativa = forms.CharField(
        label='Justificativa (quando necessária)',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Obrigatória caso escolha uma empresa que não apresentou o menor preço...'
        })
    )

    def __init__(self, *args, pesquisa=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.pesquisa = pesquisa

        if pesquisa:
            self.fields['vencedor'].queryset = (
                pesquisa.propostas
                .select_related('empresa')
                .order_by('preco', 'empresa__nome')
            )


# =======================================
#             CANCELAR PESQUISA
# =======================================

class CancelarPesquisaForm(forms.Form):

    justificativa = forms.CharField(
        label='Motivo do cancelamento',
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Explique o motivo do cancelamento...'
        })
    )

    def clean_justificativa(self):
        justificativa = self.cleaned_data.get('justificativa', '')

        if not justificativa.strip():
            raise forms.ValidationError(
                'A justificativa do cancelamento é obrigatória.'
            )

        return justificativa.strip()






class LoginForm(forms.Form):

    email = forms.EmailField(
        label='E-mail',
        widget=forms.EmailInput(attrs={
            'placeholder': 'Digite seu e-mail de usuário',
            'autocomplete': 'username',
        })
    )

    senha = forms.CharField(
        label='Senha',
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Senha',
            'autocomplete': 'current-password',
        })
    )

    def clean(self):
        cleaned_data = super().clean()

        email = cleaned_data.get('email')
        senha = cleaned_data.get('senha')

        if email and senha:

            usuarios = User.objects.filter(
                email__iexact=email.strip()
            )

            if usuarios.count() != 1:
                raise forms.ValidationError(
                    'E-mail ou senha inválidos.'
                )

            usuario = usuarios.first()

            usuario_autenticado = authenticate(
                username=usuario.username,
                password=senha
            )

            if usuario_autenticado is None:
                raise forms.ValidationError(
                    'E-mail ou senha inválidos.'
                )
            cleaned_data['usuario'] = usuario_autenticado

        return cleaned_data





class UsuarioCriacaoForm(forms.ModelForm):

    senha = forms.CharField(
        label='Senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
        })
    )

    confirmar_senha = forms.CharField(
        label='Confirmar senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
        })
    )

    grupo = forms.ChoiceField(
        label='Perfil do usuário',
        choices=[],
        widget=forms.Select(attrs={
            'class': 'form-control',
        })
    )

    class Meta:
        model = User
        fields = (
            'username',
            'first_name',
            'last_name',
            'email',
        )

        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
            }),
        }

    def __init__(self, *args, usuario_logado=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.usuario_logado = usuario_logado

        grupos = [
            (GRUPO_TI, GRUPO_TI),
            (GRUPO_DIRETOR, GRUPO_DIRETOR),
            (GRUPO_TESOUREIRA, GRUPO_TESOUREIRA),
        ]

        self.fields['grupo'].choices = [
            (nome, nome)
            for nome, _ in grupos
            if pode_atribuir_perfil(usuario_logado, nome)
        ]

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'Já existe um usuário cadastrado com este e-mail.'
            )

        return email

    def clean(self):
        cleaned_data = super().clean()

        senha = cleaned_data.get('senha')
        confirmar_senha = cleaned_data.get('confirmar_senha')
        grupo = cleaned_data.get('grupo')

        if senha and confirmar_senha and senha != confirmar_senha:
            self.add_error(
                'confirmar_senha',
                'As senhas não coincidem.'
            )

        if senha:
            try:
                validate_password(senha, user=self.instance)
            except forms.ValidationError as erro:
                self.add_error('senha', erro)

        if grupo and not pode_atribuir_perfil(
            self.usuario_logado,
            grupo
        ):
            self.add_error(
                'grupo',
                'Você não tem permissão para atribuir este perfil.'
            )

        return cleaned_data

    def save(self, commit=True):
        usuario = super().save(commit=False)

        usuario.email = self.cleaned_data['email']
        usuario.set_password(self.cleaned_data['senha'])

        if commit:
            usuario.save()

            grupo = Group.objects.get(
                name=self.cleaned_data['grupo']
            )

            usuario.groups.set([grupo])

        return usuario



class UsuarioEdicaoForm(forms.ModelForm):

    grupo = forms.ChoiceField(
        label='Perfil do usuário',
        choices=[],
        widget=forms.Select(attrs={
            'class': 'form-control',
        })
    )

    class Meta:
        model = User
        fields = (
            'first_name',
            'last_name',
            'email',
        )

        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
            }),
        }

    def __init__(self, *args, usuario_logado=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.usuario_logado = usuario_logado

        self.editando_propria_conta = (
            usuario_logado
            and self.instance.pk == usuario_logado.pk
        )

        grupos = [
            GRUPO_TI,
            GRUPO_DIRETOR,
            GRUPO_TESOUREIRA,
        ]

        if self.editando_propria_conta:
            self.fields['grupo'].choices = [
                (self.instance.groups.first().name, self.instance.groups.first().name)
            ]
            self.fields['grupo'].disabled = True

        else:
            self.fields['grupo'].choices = [
                (nome, nome)
                for nome in grupos
                if pode_atribuir_perfil(usuario_logado, nome)
            ]

        grupo_atual = self.instance.groups.first()

        if grupo_atual:
            self.fields['grupo'].initial = grupo_atual.name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip()

        duplicado = User.objects.filter(
            email__iexact=email
        ).exclude(
            pk=self.instance.pk
        )

        if duplicado.exists():
            raise forms.ValidationError(
                'Já existe outro usuário cadastrado com este e-mail.'
            )

        return email

    def clean(self):
        cleaned_data = super().clean()

        grupo = cleaned_data.get('grupo')

        if self.editando_propria_conta:
            grupo_atual = self.instance.groups.first()

            if grupo_atual:
                cleaned_data['grupo'] = grupo_atual.name

        elif grupo and not pode_atribuir_perfil(
            self.usuario_logado,
            grupo
        ):
            self.add_error(
                'grupo',
                'Você não tem permissão para atribuir este perfil.'
            )

        return cleaned_data

    def save(self, commit=True):
        usuario = super().save(commit=commit)

        if commit and not self.editando_propria_conta:
            grupo = Group.objects.get(
                name=self.cleaned_data['grupo']
            )

            usuario.groups.set([grupo])

        return usuario


class UsuarioRedefinicaoSenhaForm(forms.Form):

    senha = forms.CharField(
        label='Nova senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
        })
    )

    confirmar_senha = forms.CharField(
        label='Confirmar nova senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
        })
    )

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario

    def clean(self):
        cleaned_data = super().clean()

        senha = cleaned_data.get('senha')
        confirmar_senha = cleaned_data.get('confirmar_senha')

        if senha and confirmar_senha:
            if senha != confirmar_senha:
                self.add_error(
                    'confirmar_senha',
                    'As senhas não coincidem.'
                )
            else:
                try:
                    validate_password(senha, self.usuario)
                except ValidationError as erro:
                    self.add_error('senha', erro)

        return cleaned_data

    def save(self):
        self.usuario.set_password(
            self.cleaned_data['senha']
        )
        self.usuario.save()

        return self.usuario



class UsuarioConfiguracoesForm(forms.ModelForm):

    class Meta:
        model = User
        fields = [
            'first_name',
            'last_name',
            'email',
        ]

        labels = {
            'first_name': 'Nome',
            'last_name': 'Sobrenome',
            'email': 'E-mail',
        }

        widgets = {
            'first_name': forms.TextInput(attrs={
                'placeholder': 'Digite seu nome',
            }),
            'last_name': forms.TextInput(attrs={
                'placeholder': 'Digite seu sobrenome',
            }),
            'email': forms.EmailInput(attrs={
                'placeholder': 'Digite seu e-mail',
            }),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].strip()

        usuarios = User.objects.filter(
            email__iexact=email
        ).exclude(
            pk=self.instance.pk
        )

        if usuarios.exists():
            raise ValidationError(
                'Este e-mail já está sendo utilizado.'
            )

        return email




class UsuarioAlterarSenhaForm(forms.Form):

    senha_atual = forms.CharField(
        label='Senha atual',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'current-password',
        })
    )

    nova_senha = forms.CharField(
        label='Nova senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
        })
    )

    confirmar_senha = forms.CharField(
        label='Confirmar nova senha',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'autocomplete': 'new-password',
        })
    )

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario

    def clean_senha_atual(self):
        senha_atual = self.cleaned_data['senha_atual']

        if not self.usuario.check_password(senha_atual):
            raise ValidationError(
                'A senha atual está incorreta.'
            )

        return senha_atual

    def clean(self):
        cleaned_data = super().clean()

        nova_senha = cleaned_data.get('nova_senha')
        confirmar_senha = cleaned_data.get('confirmar_senha')

        if nova_senha and confirmar_senha:

            if nova_senha != confirmar_senha:
                self.add_error(
                    'confirmar_senha',
                    'As senhas não coincidem.'
                )
            else:
                try:
                    validate_password(
                        nova_senha,
                        self.usuario
                    )
                except ValidationError as erro:
                    self.add_error('nova_senha', erro)

        return cleaned_data

    def save(self):
        self.usuario.set_password(
            self.cleaned_data['nova_senha']
        )
        self.usuario.save()

        return self.usuario


# =======================================
#              NOTA FISCAL
# =======================================

class NotaFiscalForm(forms.ModelForm):

    class Meta:
        model = NotaFiscal
        fields = (
            'compra',
            'numero',
            'data_emissao',
            'valor',
            'arquivo',
        )

        widgets = {
            'compra': forms.Select(attrs={
                'class': 'form-control'
            }),

            'numero': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Número da nota fiscal...'
            }),

            'data_emissao': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date'
            }),

            'valor': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01'
            }),

            'arquivo': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.jpg,.jpeg,.png'
            }),
        }