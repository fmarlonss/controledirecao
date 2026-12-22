from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from .models import (
    Ata,
    Empenho,
    ItemAta,
    ItemEmpenho,
    ItemUtilizacao,
    Setor,
    Utilizacao,
)

User = get_user_model()

MENSAGEM_REGISTRO_SUCESSO = "Registro realizado com sucesso!"


def registrar_sucesso(request, mensagem: str = MENSAGEM_REGISTRO_SUCESSO):
    if request is not None:
        messages.success(request, mensagem)


class SetorForm(forms.ModelForm):
    mensagem_sucesso = "Setor registrado com sucesso!"

    class Meta:
        model = Setor
        fields = ["nome"]

    def clean_nome(self):
        return self.cleaned_data["nome"].strip().upper()


class UsuarioCreateForm(UserCreationForm):
    mensagem_sucesso = "Usuário registrado com sucesso!"

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_staff", "is_active"]


class AtaForm(forms.ModelForm):
    mensagem_sucesso = "Ata de registro de preço registrada com sucesso!"

    class Meta:
        model = Ata
        fields = [
            "setor",
            "numero",
            "processo",
            "inicio_vigencia",
            "cota",
            "fornecedor",
            "objeto",
        ]
        widgets = {
            "inicio_vigencia": forms.DateInput(attrs={"type": "date"}),
        }


class ItemAtaForm(forms.ModelForm):
    mensagem_sucesso = "Item da ata registrado com sucesso!"

    class Meta:
        model = ItemAta
        fields = [
            "codigo",
            "produto",
            "marca",
            "unidade",
            "quantidade",
            "valor_unitario",
        ]


ItemAtaFormSet = inlineformset_factory(
    Ata,
    ItemAta,
    form=ItemAtaForm,
    extra=1,
    can_delete=True,
)


class EmpenhoForm(forms.ModelForm):
    mensagem_sucesso = "Empenho registrado com sucesso!"

    class Meta:
        model = Empenho
        fields = [
            "numero",
            "ata",
            "processo",
            "data_emissao",
        ]
        widgets = {
            "data_emissao": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["numero"].disabled = True
            self.fields["ata"].disabled = True
        else:
            self.fields["ata"].queryset = Ata.objects.disponiveis_para_empenho().select_related("setor")


class ItemEmpenhoForm(forms.ModelForm):
    mensagem_sucesso = "Item do empenho registrado com sucesso!"
    quantidade_empenhada = forms.IntegerField(
        label="Quantidade empenhada",
        min_value=0,
        required=False,
    )

    class Meta:
        model = ItemEmpenho
        fields = [
            "item_ata",
            "quantidade_empenhada",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        empenho = getattr(self.instance, "empenho", None)
        qs = ItemAta.objects.select_related("ata").only(
            "id", "ata_id", "ata__numero", "codigo", "produto", "quantidade", "valor_unitario"
        )
        if empenho and empenho.ata_id:
            qs = qs.filter(ata_id=empenho.ata_id)
        self.fields["item_ata"].queryset = qs


ItemEmpenhoFormSet = inlineformset_factory(
    Empenho,
    ItemEmpenho,
    form=ItemEmpenhoForm,
    extra=0,
    can_delete=True,
)


class UtilizacaoForm(forms.ModelForm):
    mensagem_sucesso = "Utilização registrada com sucesso!"

    class Meta:
        model = Utilizacao
        fields = [
            "empenho",
            "data_utilizacao",
            "nota_fiscal",
            "data_nota_fiscal",
            "processo",
            "situacao",
            "nota_liquidacao",
        ]
        widgets = {
            "data_utilizacao": forms.DateInput(attrs={"type": "date"}),
            "data_nota_fiscal": forms.DateInput(attrs={"type": "date"}),
            "processo": forms.TextInput(attrs={"placeholder": "Opcional · Ex.: 2026/00123"}),
            "nota_liquidacao": forms.TextInput(attrs={"placeholder": "Ex.: 2026NL0001"}),
        }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["empenho"].disabled = True
        else:
            self.fields["empenho"].queryset = (
                Empenho.objects.com_totais().filter(saldo_empenho__gt=0).select_related("ata")
            )


class ItemUtilizacaoForm(forms.ModelForm):
    mensagem_sucesso = "Item da utilização registrado com sucesso!"
    quantidade_utilizada = forms.IntegerField(
        label="Quantidade utilizada",
        min_value=0,
        required=False,
    )

    class Meta:
        model = ItemUtilizacao
        fields = [
            "item_empenho",
            "quantidade_utilizada",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        utilizacao = getattr(self.instance, "utilizacao", None)
        qs = ItemEmpenho.objects.select_related("empenho", "item_ata").only(
            "id",
            "empenho_id",
            "empenho__numero",
            "item_ata_id",
            "item_ata__codigo",
            "item_ata__produto",
            "quantidade_empenhada",
        )
        if utilizacao and utilizacao.empenho_id:
            qs = qs.filter(empenho_id=utilizacao.empenho_id)
        self.fields["item_empenho"].queryset = qs


ItemUtilizacaoFormSet = inlineformset_factory(
    Utilizacao,
    ItemUtilizacao,
    form=ItemUtilizacaoForm,
    extra=0,
    can_delete=True,
)


VIGENCIA_CHOICES = [
    ("", "Todas"),
    ("vigente", "Vigente"),
    ("vencida", "Vencida"),
]

SITUACAO_FILTRO_CHOICES = [
    ("", "Todas"),
    *Utilizacao.Situacao.choices,
]


class PainelFiltroForm(forms.Form):
    setor = forms.ModelChoiceField(
        label="Setor",
        queryset=Setor.objects.order_by("nome"),
        required=False,
        empty_label="Todos os setores",
    )
    vigencia = forms.ChoiceField(label="Vigência das atas", choices=VIGENCIA_CHOICES, required=False)
    inicio_de = forms.DateField(
        label="Início da ata (de)",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    inicio_ate = forms.DateField(
        label="Início da ata (até)",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class AtaFiltroForm(forms.Form):
    setor = forms.ModelChoiceField(
        label="Setor",
        queryset=Setor.objects.order_by("nome"),
        required=False,
        empty_label="Todos os setores",
    )
    numero = forms.CharField(label="Número da ata", required=False)
    fornecedor = forms.CharField(label="Fornecedor", required=False)
    objeto = forms.CharField(label="Objeto", required=False)
    vigencia = forms.ChoiceField(label="Vigência", choices=VIGENCIA_CHOICES, required=False)
    elaboracao_de = forms.DateField(
        label="Elaboração (de)",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    elaboracao_ate = forms.DateField(
        label="Elaboração (até)",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class ItemAtaFiltroForm(forms.Form):
    numero_ata = forms.CharField(label="Número da ata", required=False)
    objeto = forms.CharField(label="Objeto", required=False)
    fornecedor = forms.CharField(label="Fornecedor", required=False)


class EmpenhoFiltroForm(forms.Form):
    setor = forms.ModelChoiceField(
        label="Setor",
        queryset=Setor.objects.order_by("nome"),
        required=False,
        empty_label="Todos os setores",
    )
    numero_empenho = forms.CharField(label="Número do empenho", required=False)
    fornecedor = forms.CharField(label="Fornecedor", required=False)
    objeto = forms.CharField(label="Objeto", required=False)


def validar_itens_ata(formset):
    if formset.is_bound and any(formset.errors):
        return
    ativos = [f for f in formset.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
    if not ativos:
        raise ValidationError("Informe ao menos um item na ata.")
    codigos = [f.cleaned_data["codigo"].strip().upper() for f in ativos]
    if len(set(codigos)) != len(codigos):
        raise ValidationError("Há códigos de produto repetidos na ata.")
    for f in formset.forms:
        item = f.instance
        if not f.cleaned_data or not item.pk or not item.itens_empenho.exists():
            continue
        if f.cleaned_data.get("DELETE"):
            raise ValidationError(f"O item {item.codigo} já possui empenhos e não pode ser removido.")
        if f.cleaned_data["quantidade"] < item.quantidade_empenhada:
            raise ValidationError(
                f"Item {item.codigo}: a quantidade não pode ficar abaixo do já empenhado "
                f"({item.quantidade_empenhada})."
            )
        if f.cleaned_data["valor_unitario"] != f.initial.get("valor_unitario"):
            raise ValidationError(
                f"Item {item.codigo}: o valor unitário não pode ser alterado "
                f"porque o item já possui empenhos."
            )


def validar_itens_empenho(formset, ata_id):
    if formset.is_bound and any(formset.errors):
        return
    ativos = []
    for f in formset.forms:
        if not f.cleaned_data:
            continue
        qtd = f.cleaned_data.get("quantidade_empenhada")
        if f.cleaned_data.get("DELETE") or not qtd or qtd <= 0:
            f.cleaned_data["DELETE"] = True
            continue
        ativos.append(f)

    if not ativos:
        raise ValidationError("Informe a quantidade empenhada de ao menos um material.")
    vistos = set()
    for f in ativos:
        item, qtd = f.cleaned_data["item_ata"], f.cleaned_data["quantidade_empenhada"]
        if ata_id and item.ata_id != ata_id:
            raise ValidationError(f"O material {item.codigo} não pertence à ata selecionada.")
        if item.pk in vistos:
            raise ValidationError(f"O material {item.codigo} foi informado mais de uma vez.")
        vistos.add(item.pk)
        saldo = item.quantidade - item.empenhado_exceto(formset.instance.pk)
        if qtd > saldo:
            raise ValidationError(
                f"Material {item.codigo}: quantidade ({qtd}) maior que o saldo da ata ({saldo})."
            )
        if f.instance.pk and qtd < f.instance.quantidade_utilizada:
            raise ValidationError(
                f"Material {item.codigo}: quantidade menor que a já utilizada "
                f"({f.instance.quantidade_utilizada})."
            )
    for f in formset.forms:
        if f.cleaned_data.get("DELETE") and f.instance.pk and f.instance.itens_utilizacao.exists():
            raise ValidationError(
                f"O material {f.instance.item_ata.codigo} possui utilizações e não pode ser removido."
            )


def validar_itens_utilizacao(formset, empenho_id):
    if formset.is_bound and any(formset.errors):
        return
    ativos = []
    for f in formset.forms:
        if not f.cleaned_data:
            continue
        qtd = f.cleaned_data.get("quantidade_utilizada")
        if f.cleaned_data.get("DELETE") or not qtd or qtd <= 0:
            f.cleaned_data["DELETE"] = True
            continue
        ativos.append(f)

    if not ativos:
        raise ValidationError("Informe a quantidade utilizada de ao menos um material.")
    vistos = set()
    for f in ativos:
        item, qtd = f.cleaned_data["item_empenho"], f.cleaned_data["quantidade_utilizada"]
        codigo = item.item_ata.codigo
        if empenho_id and item.empenho_id != empenho_id:
            raise ValidationError(f"O material {codigo} não pertence ao empenho selecionado.")
        if item.pk in vistos:
            raise ValidationError(f"O material {codigo} foi informado mais de uma vez.")
        vistos.add(item.pk)
        saldo = item.quantidade_empenhada - item.utilizado_exceto(formset.instance.pk)
        if qtd > saldo:
            raise ValidationError(
                f"Material {codigo}: quantidade ({qtd}) maior que o saldo do empenho ({saldo})."
            )


class UtilizacaoFiltroForm(forms.Form):
    setor = forms.ModelChoiceField(
        label="Setor",
        queryset=Setor.objects.order_by("nome"),
        required=False,
        empty_label="Todos os setores",
    )
    numero_empenho = forms.CharField(label="Número do empenho", required=False)
    objeto = forms.CharField(label="Objeto", required=False)
    nota_fiscal = forms.CharField(label="Nota fiscal", required=False)
    processo = forms.CharField(label="Processo", required=False)
    nota_liquidacao = forms.CharField(label="Nota de liquidação", required=False)
    situacao = forms.ChoiceField(label="Situação", choices=SITUACAO_FILTRO_CHOICES, required=False)