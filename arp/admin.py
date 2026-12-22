from decimal import Decimal
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from django.forms import BaseInlineFormSet
from django.utils.html import format_html
from .models import (ZERO, Ata, Empenho, ItemAta, ItemEmpenho, ItemUtilizacao, Setor, Utilizacao,
                     hoje)

admin.site.site_header = "Controle de Atas e Empenhos"
admin.site.site_title = "Atas e Empenhos"
admin.site.index_title = "Painel de cadastros"


# ----------------------------------------------------------------------------- utilidades
def brl(v) -> str:
    return "R$ " + f"{Decimal(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(d) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def badge(texto, ok: bool):
    cor = "#0b8a4d" if ok else "#c62828"
    return format_html('<b style="color:{}">{}</b>', cor, texto)


def _ativos(formset):
    return [f for f in formset.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]


# ----------------------------------------------------------------------------- setores
@admin.register(Setor)
class SetorAdmin(admin.ModelAdmin):
    list_display = ("nome", "qtd_atas")
    search_fields = ("nome",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_atas=Count("atas"))

    @admin.display(description="Atas", ordering="_atas")
    def qtd_atas(self, obj):
        return obj._atas


# ----------------------------------------------------------------------------- ATA
class ItemAtaFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        ativos = _ativos(self)
        if not ativos:
            raise ValidationError("Informe ao menos um item na ata.")
        codigos = [f.cleaned_data["codigo"].strip().lower() for f in ativos]
        if len(set(codigos)) != len(codigos):
            raise ValidationError("Há códigos de produto repetidos na ata.")
        for f in self.forms:
            item = f.instance
            if not f.cleaned_data or not item.pk or not item.itens_empenho.exists():
                continue
            if f.cleaned_data.get("DELETE"):
                raise ValidationError(f"O item {item.codigo} já possui empenhos e não pode ser removido.")
            if f.cleaned_data["quantidade"] < item.quantidade_empenhada:
                raise ValidationError(f"Item {item.codigo}: a quantidade não pode ficar abaixo do já empenhado "
                                      f"({item.quantidade_empenhada}).")
            if f.cleaned_data["valor_unitario"] != f.initial.get("valor_unitario"):
                raise ValidationError(f"Item {item.codigo}: o valor unitário não pode ser alterado "
                                      f"porque o item já possui empenhos.")


class ItemAtaInline(admin.TabularInline):
    model = ItemAta
    formset = ItemAtaFormSet
    extra = 1
    fields = ("codigo", "produto", "marca", "unidade", "quantidade", "valor_unitario", "valor_decreto_br",
              "qtd_empenhada", "qtd_saldo")
    readonly_fields = ("valor_decreto_br", "qtd_empenhada", "qtd_saldo")

    @admin.display(description="Valor do decreto")
    def valor_decreto_br(self, obj):
        return brl(obj.valor_decreto) if obj.pk else "—"

    @admin.display(description="Qtd. empenhada")
    def qtd_empenhada(self, obj):
        return obj.quantidade_empenhada if obj.pk else "—"

    @admin.display(description="Saldo (qtd.)")
    def qtd_saldo(self, obj):
        return obj.saldo_quantidade if obj.pk else "—"


class StatusAtaFilter(admin.SimpleListFilter):
    title = "status"
    parameter_name = "status"

    def lookups(self, request, model_admin):
        return [("vigente", "Vigente"), ("vencida", "Vencida")]

    def queryset(self, request, qs):
        if self.value() == "vigente":
            return qs.filter(validade__gte=hoje())
        if self.value() == "vencida":
            return qs.filter(validade__lt=hoje())


class SaldoAtaFilter(admin.SimpleListFilter):
    title = "saldo a empenhar"
    parameter_name = "saldo_ata"

    def lookups(self, request, model_admin):
        return [("com", "Com saldo a empenhar"), ("zerado", "Sem saldo (totalmente empenhada)")]

    def queryset(self, request, qs):
        if self.value() == "com":
            return qs.filter(saldo_empenhar__gt=ZERO)
        if self.value() == "zerado":
            return qs.filter(saldo_empenhar__lte=ZERO)


@admin.register(Ata)
class AtaAdmin(admin.ModelAdmin):
    inlines = [ItemAtaInline]
    list_display = ("setor", "numero", "processo", "fornecedor", "inicio_vigencia", "validade", "meses",
                    "situacao", "v_total", "v_empenhado", "v_utilizado", "pct_utilizado", "v_saldo_empenhar")
    list_display_links = ("numero",)
    list_filter = (StatusAtaFilter, SaldoAtaFilter, "setor", "inicio_vigencia")
    search_fields = ("numero", "processo", "fornecedor", "objeto")
    date_hierarchy = "inicio_vigencia"
    list_select_related = ("setor",)
    save_on_top = True
    readonly_fields = ("validade_br", "situacao", "meses", "r_total", "r_empenhado", "r_utilizado",
                       "r_saldo_empenhar", "r_saldo_utilizar", "pct_utilizado")
    fieldsets = (
        ("Identificação", {"fields": (("setor", "numero", "processo"),)}),
        ("Vigência e fornecedor", {"fields": (("inicio_vigencia", "validade_br", "situacao", "meses"),
                                              ("cota", "fornecedor"), "objeto")}),
        ("Valores e utilização da ata", {"fields": (("r_total", "r_empenhado", "r_utilizado"),
                                                    ("r_saldo_empenhar", "r_saldo_utilizar", "pct_utilizado"))}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).com_totais()

    # listagem
    @admin.display(description="Meses p/ vencer")
    def meses(self, obj):
        return obj.meses_para_vencer if obj.pk else "—"

    @admin.display(description="Status", ordering="validade")
    def situacao(self, obj):
        return badge(obj.status, obj.vigente) if obj.pk else "—"

    @admin.display(description="Valor da ata", ordering="total_ata")
    def v_total(self, obj):
        return brl(obj.valor_total)

    @admin.display(description="Empenhado", ordering="total_empenhado")
    def v_empenhado(self, obj):
        return brl(obj.valor_empenhado)

    @admin.display(description="Utilizado", ordering="total_utilizado")
    def v_utilizado(self, obj):
        return brl(obj.valor_utilizado)

    @admin.display(description="% utilizado")
    def pct_utilizado(self, obj):
        return f"{str(obj.percentual_utilizado).replace('.', ',')}%" if obj.pk else "—"

    @admin.display(description="Saldo a empenhar", ordering="saldo_empenhar")
    def v_saldo_empenhar(self, obj):
        return brl(obj.saldo_a_empenhar)

    # detalhe (somente leitura)
    @admin.display(description="Validade")
    def validade_br(self, obj):
        return data_br(obj.validade) if obj.pk else "— (1 ano após o início)"

    @admin.display(description="Valor da ata")
    def r_total(self, obj):
        return brl(obj.valor_total)

    @admin.display(description="Empenhado")
    def r_empenhado(self, obj):
        return brl(obj.valor_empenhado)

    @admin.display(description="Utilizado da ata")
    def r_utilizado(self, obj):
        return brl(obj.valor_utilizado)

    @admin.display(description="Saldo a empenhar")
    def r_saldo_empenhar(self, obj):
        return brl(obj.saldo_a_empenhar)

    @admin.display(description="Saldo a utilizar da ata")
    def r_saldo_utilizar(self, obj):
        return brl(obj.saldo_a_utilizar)


# ----------------------------------------------------------------------------- EMPENHO
class ItemEmpenhoFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors) or not self.instance.ata_id:
            return
        ativos = _ativos(self)
        if not ativos:
            raise ValidationError("Informe a quantidade empenhada de ao menos um material.")
        vistos = set()
        for f in ativos:
            item, qtd = f.cleaned_data["item_ata"], f.cleaned_data["quantidade_empenhada"]
            if item.ata_id != self.instance.ata_id:
                raise ValidationError(f"O material {item.codigo} não pertence à ata selecionada.")
            if item.pk in vistos:
                raise ValidationError(f"O material {item.codigo} foi informado mais de uma vez.")
            vistos.add(item.pk)
            saldo = item.quantidade - item.empenhado_exceto(self.instance.pk)
            if qtd > saldo:
                raise ValidationError(f"Material {item.codigo}: quantidade ({qtd}) maior que o saldo da ata ({saldo}).")
            if f.instance.pk and qtd < f.instance.quantidade_utilizada:
                raise ValidationError(f"Material {item.codigo}: quantidade menor que a já utilizada "
                                      f"({f.instance.quantidade_utilizada}).")
        for f in self.forms:
            if f.cleaned_data.get("DELETE") and f.instance.pk and f.instance.itens_utilizacao.exists():
                raise ValidationError(f"O material {f.instance.item_ata.codigo} possui utilizações e não pode ser removido.")


class ItemEmpenhoInline(admin.TabularInline):
    model = ItemEmpenho
    formset = ItemEmpenhoFormSet
    extra = 1
    fields = ("item_ata", "quantidade_empenhada", "valor_unitario_br", "valor_empenhado_br", "saldo_ata_qtd")
    readonly_fields = ("valor_unitario_br", "valor_empenhado_br", "saldo_ata_qtd")

    def get_formset(self, request, obj=None, **kwargs):
        request._empenho_obj = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "item_ata":
            obj = getattr(request, "_empenho_obj", None)
            qs = ItemAta.objects.select_related("ata")
            kwargs["queryset"] = qs.filter(ata=obj.ata) if obj else qs
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    @admin.display(description="Valor unitário")
    def valor_unitario_br(self, obj):
        return brl(obj.valor_unitario) if obj.pk else "—"

    @admin.display(description="Valor empenhado")
    def valor_empenhado_br(self, obj):
        return brl(obj.valor_empenhado) if obj.pk else "—"

    @admin.display(description="Saldo atual do item na ata (qtd.)")
    def saldo_ata_qtd(self, obj):
        return obj.item_ata.saldo_quantidade if obj.pk else "—"


class SaldoEmpenhoFilter(admin.SimpleListFilter):
    title = "saldo do empenho"
    parameter_name = "saldo_emp"

    def lookups(self, request, model_admin):
        return [("com", "Com saldo"), ("zerado", "Saldo zerado")]

    def queryset(self, request, qs):
        if self.value() == "com":
            return qs.filter(saldo__gt=ZERO)
        if self.value() == "zerado":
            return qs.filter(saldo__lte=ZERO)


@admin.register(Empenho)
class EmpenhoAdmin(admin.ModelAdmin):
    inlines = [ItemEmpenhoInline]
    list_display = ("numero", "ata", "fornecedor_col", "processo", "data_emissao", "v_empenhado", "v_utilizado",
                    "v_saldo")
    list_display_links = ("numero",)
    list_filter = (SaldoEmpenhoFilter, "data_emissao", "ata__setor")
    search_fields = ("numero", "processo", "ata__numero", "ata__fornecedor")
    date_hierarchy = "data_emissao"
    list_select_related = ("ata",)
    save_on_top = True
    readonly_fields = ("ata_status", "ata_cota", "ata_objeto", "ata_validade", "ata_valor", "ata_saldo",
                       "r_empenhado", "r_utilizado", "r_saldo")
    fieldsets = (
        ("Nota de empenho", {"fields": (("numero", "ata"), ("processo", "data_emissao"))}),
        ("Dados da ata", {"fields": (("ata_cota", "ata_validade", "ata_status"), "ata_objeto",
                                     ("ata_valor", "ata_saldo"))}),
        ("Valores do empenho", {"fields": (("r_empenhado", "r_utilizado", "r_saldo"),)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).com_totais()

    def get_readonly_fields(self, request, obj=None):
        base = super().get_readonly_fields(request, obj)
        return base + ("numero", "ata") if obj else base  # número e ata ficam travados após criar

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "ata":  # só atas com valor a empenhar (vencidas inclusive)
            kwargs["queryset"] = Ata.objects.disponiveis_para_empenho().select_related("setor")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # listagem
    @admin.display(description="Fornecedor", ordering="ata__fornecedor")
    def fornecedor_col(self, obj):
        return obj.ata.fornecedor

    @admin.display(description="Empenhado", ordering="total_empenho")
    def v_empenhado(self, obj):
        return brl(obj.valor_empenhado)

    @admin.display(description="Utilizado", ordering="total_usado")
    def v_utilizado(self, obj):
        return brl(obj.valor_utilizado)

    @admin.display(description="Saldo do empenho", ordering="saldo")
    def v_saldo(self, obj):
        return brl(obj.saldo)

    # detalhe: informações da ata vinculada
    @admin.display(description="Cota")
    def ata_cota(self, obj):
        return (obj.ata.cota or "—") if obj and obj.ata_id else "—"

    @admin.display(description="Objeto")
    def ata_objeto(self, obj):
        return obj.ata.objeto if obj and obj.ata_id else "—"

    @admin.display(description="Validade da ata")
    def ata_validade(self, obj):
        return data_br(obj.ata.validade) if obj and obj.ata_id else "—"

    @admin.display(description="Status da ata")
    def ata_status(self, obj):
        return badge(obj.ata.status, obj.ata.vigente) if obj and obj.ata_id else "—"

    @admin.display(description="Valor da ata")
    def ata_valor(self, obj):
        return brl(obj.ata.valor_total) if obj and obj.ata_id else "—"

    @admin.display(description="Saldo a empenhar da ata")
    def ata_saldo(self, obj):
        return brl(obj.ata.saldo_a_empenhar) if obj and obj.ata_id else "—"

    @admin.display(description="Valor empenhado")
    def r_empenhado(self, obj):
        return brl(obj.valor_empenhado)

    @admin.display(description="Utilizado")
    def r_utilizado(self, obj):
        return brl(obj.valor_utilizado)

    @admin.display(description="Saldo do empenho")
    def r_saldo(self, obj):
        return brl(obj.saldo)


# ----------------------------------------------------------------------------- UTILIZAÇÃO
class ItemUtilizacaoFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors) or not self.instance.empenho_id:
            return
        ativos = _ativos(self)
        if not ativos:
            raise ValidationError("Informe a quantidade utilizada de ao menos um material.")
        vistos = set()
        for f in ativos:
            item, qtd = f.cleaned_data["item_empenho"], f.cleaned_data["quantidade_utilizada"]
            codigo = item.item_ata.codigo
            if item.empenho_id != self.instance.empenho_id:
                raise ValidationError(f"O material {codigo} não pertence ao empenho selecionado.")
            if item.pk in vistos:
                raise ValidationError(f"O material {codigo} foi informado mais de uma vez.")
            vistos.add(item.pk)
            saldo = item.quantidade_empenhada - item.utilizado_exceto(self.instance.pk)
            if qtd > saldo:
                raise ValidationError(f"Material {codigo}: quantidade ({qtd}) maior que o saldo do empenho ({saldo}).")


class ItemUtilizacaoInline(admin.TabularInline):
    model = ItemUtilizacao
    formset = ItemUtilizacaoFormSet
    extra = 1
    fields = ("item_empenho", "quantidade_utilizada", "valor_unitario_br", "valor_utilizado_br", "saldo_item")
    readonly_fields = ("valor_unitario_br", "valor_utilizado_br", "saldo_item")

    def get_formset(self, request, obj=None, **kwargs):
        request._utilizacao_obj = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "item_empenho":
            obj = getattr(request, "_utilizacao_obj", None)
            qs = ItemEmpenho.objects.select_related("empenho", "item_ata")
            kwargs["queryset"] = qs.filter(empenho=obj.empenho) if obj else qs
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    @admin.display(description="Valor unitário")
    def valor_unitario_br(self, obj):
        return brl(obj.valor_unitario) if obj.pk else "—"

    @admin.display(description="Valor utilizado")
    def valor_utilizado_br(self, obj):
        return brl(obj.valor_utilizado) if obj.pk else "—"

    @admin.display(description="Saldo atual do item no empenho (qtd.)")
    def saldo_item(self, obj):
        return obj.item_empenho.saldo_quantidade if obj.pk else "—"



@admin.register(Utilizacao)
class UtilizacaoAdmin(admin.ModelAdmin):
    inlines = [ItemUtilizacaoInline]
    list_display = (
        "id",
        "empenho",
        "ata_col",
        "fornecedor_col",
        "data_utilizacao",
        "nota_fiscal",
        "data_nota_fiscal",
        "processo",
        "nota_liquidacao",
        "situacao",
        "v_utilizado",
    )
    list_display_links = ("id", "empenho")
    list_filter = ("situacao", "data_utilizacao", "data_nota_fiscal", "empenho__ata__setor")
    search_fields = (
        "nota_fiscal",
        "processo",
        "nota_liquidacao",
        "empenho__numero",
        "empenho__ata__numero",
        "empenho__ata__fornecedor",
    )
    date_hierarchy = "data_utilizacao"
    list_select_related = ("empenho__ata",)
    save_on_top = True
    readonly_fields = (
        "i_ata",
        "i_validade",
        "i_cota",
        "i_proc_ata",
        "i_valor_empenho",
        "i_proc_empenho",
        "i_fornecedor",
        "i_saldo_empenho",
    )
    fieldsets = (
        (
            "Utilização",
            {
                "fields": (
                    ("empenho", "data_utilizacao"),
                    ("nota_fiscal", "data_nota_fiscal", "processo"),
                    ("situacao", "nota_liquidacao"),
                )
            },
        ),
        (
            "Dados do empenho e da ata",
            {
                "fields": (
                    ("i_ata", "i_validade", "i_cota"),
                    ("i_proc_ata", "i_valor_empenho", "i_proc_empenho"),
                    ("i_fornecedor", "i_saldo_empenho"),
                )
            },
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_total=Coalesce(Sum("itens__valor_utilizado"), ZERO))

    def get_readonly_fields(self, request, obj=None):
        base = super().get_readonly_fields(request, obj)
        return base + ("empenho",) if obj else base

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "empenho":  # só empenhos que ainda têm saldo
            kwargs["queryset"] = Empenho.objects.com_totais().filter(saldo__gt=ZERO).select_related("ata")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    # listagem
    @admin.display(description="Ata", ordering="empenho__ata__numero")
    def ata_col(self, obj):
        return obj.empenho.ata.numero

    @admin.display(description="Fornecedor", ordering="empenho__ata__fornecedor")
    def fornecedor_col(self, obj):
        return obj.empenho.ata.fornecedor

    @admin.display(description="Valor utilizado", ordering="_total")
    def v_utilizado(self, obj):
        return brl(obj._total)

    # detalhe: dados do empenho selecionado
    def _e(self, obj):
        return obj.empenho if obj and obj.empenho_id else None

    @admin.display(description="Nº da ata")
    def i_ata(self, obj):
        e = self._e(obj)
        return e.ata.numero if e else "—"

    @admin.display(description="Validade da ata")
    def i_validade(self, obj):
        e = self._e(obj)
        return data_br(e.ata.validade) if e else "—"

    @admin.display(description="Cota")
    def i_cota(self, obj):
        e = self._e(obj)
        return (e.ata.cota or "—") if e else "—"

    @admin.display(description="Processo da ata")
    def i_proc_ata(self, obj):
        e = self._e(obj)
        return e.ata.processo if e else "—"

    @admin.display(description="Valor do empenho")
    def i_valor_empenho(self, obj):
        e = self._e(obj)
        return brl(e.valor_empenhado) if e else "—"

    @admin.display(description="Processo do empenho")
    def i_proc_empenho(self, obj):
        e = self._e(obj)
        return (e.processo or "—") if e else "—"

    @admin.display(description="Fornecedor")
    def i_fornecedor(self, obj):
        e = self._e(obj)
        return e.ata.fornecedor if e else "—"

    @admin.display(description="Saldo do empenho")
    def i_saldo_empenho(self, obj):
        e = self._e(obj)
        return brl(e.saldo) if e else "—"