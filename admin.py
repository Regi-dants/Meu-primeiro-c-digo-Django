
from django.contrib import admin
from .models import Empresa, Produto, Oferta,FonteRecurso, Recebimento,Despesa



@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'nome',
        'responsavel',
        'cnpj',
        'email',
        'situacao',
    )


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'nome',
        'categoria',
        'unidade_de_medida',
        'quantidade',
    )


@admin.register(Oferta)
class OfertaAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'empresa',
        'produto',
        'preco',
    )

admin.site.register(FonteRecurso)
admin.site.register(Recebimento)
admin.site.register(Despesa)