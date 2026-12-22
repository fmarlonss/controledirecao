from decimal import ROUND_HALF_UP, Decimal
from math import floor

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import DecimalField, F, OuterRef, Subquery, Sum, UniqueConstraint, Value
from django.db.models.functions import Coalesce, Lower
from django.utils import timezone

ZERO = Decimal("0.00")
DEC = DecimalField(max_digits=16, decimal_places=2)


def dinheiro(valor) -> Decimal:
    return Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def maiuscula(valor):
    return valor.strip().upper() if isinstance(valor, str) else valor


def hoje():
    return timezone.localdate()


def somar_um_ano(d):
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29/02
        return d.replace(year=d.year + 1, day=28)


def _soma(qs, campo, grupo):
    """Subquery de soma agrupada (evita duplicar linhas em joins)."""
    sub = qs.order_by().values(grupo).annotate(t=Sum(campo)).values("t")
    return Coalesce(Subquery(sub, output_field=DEC), Value(ZERO, output_field=DEC))


def _soma_int(qs, campo) -> int:
    return qs.aggregate(t=Sum(campo))["t"] or 0


class _Totais:
    """Lê o total anotado (listagens) ou calcula sob demanda (objeto avulso)."""

    def _anotado(self, nome):
        if self.pk is None:
            return ZERO
        if not hasattr(self, nome):
            return getattr(type(self).objects.com_totais().get(pk=self.pk), nome)
        return getattr(self, nome)


# ----------------------------------------------------------------------------- setores
class Setor(models.Model):
    nome = models.CharField("setor", max_length=120)

    class Meta:
        verbose_name = "setor"
        verbose_name_plural = "setores"
        ordering = ["nome"]
        constraints = [UniqueConstraint(Lower("nome"), name="setor_nome_unico_ci",
                                        violation_error_message="Este setor já está cadastrado.")]

    def __str__(self):
        return self.nome

    def save(self, *args, **kwargs):
        self.nome = maiuscula(self.nome)
        super().save(*args, **kwargs)


# ----------------------------------------------------------------------------- ata de registro de preço
class AtaQuerySet(models.QuerySet):
    def com_totais(self):
        return self.annotate(
            total_ata=_soma(ItemAta.objects.filter(ata=OuterRef("pk")), "valor_decreto", "ata"),
            total_empenhado=_soma(ItemEmpenho.objects.filter(empenho__ata=OuterRef("pk")),
                                  "valor_empenhado", "empenho__ata"),
            total_utilizado=_soma(ItemUtilizacao.objects.filter(utilizacao__empenho__ata=OuterRef("pk")),
                                  "valor_utilizado", "utilizacao__empenho__ata"),
        ).annotate(saldo_empenhar=F("total_ata") - F("total_empenhado"),
                   saldo_utilizar=F("total_ata") - F("total_utilizado"))

    def disponiveis_para_empenho(self):
        """Atas (inclusive vencidas) que ainda têm valor a empenhar."""
        return self.com_totais().filter(saldo_empenhar__gt=ZERO)


class Ata(_Totais, models.Model):
    setor = models.ForeignKey(Setor, verbose_name="setor responsável pela elaboração", on_delete=models.PROTECT,
                              related_name="atas")
    numero = models.CharField("número da ata", max_length=50)
    processo = models.CharField("número do processo", max_length=50)
    inicio_vigencia = models.DateField("início de vigência")
    cota = models.CharField("cota", max_length=80, blank=True)
    fornecedor = models.CharField("fornecedor", max_length=200)
    objeto = models.CharField("objeto", max_length=200)
    validade = models.DateField("validade (1 ano após o início)", editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    objects = AtaQuerySet.as_manager()

    class Meta:
        verbose_name = "ata de registro de preço"
        verbose_name_plural = "atas de registro de preço"
        ordering = ["-inicio_vigencia", "numero"]
        constraints = [UniqueConstraint(Lower("numero"), name="ata_numero_unico_ci",
                                        violation_error_message="Já existe uma ata com este número.")]

    def __str__(self):
        return f"Ata {self.numero}"

    def save(self, *args, **kwargs):
        self.numero = maiuscula(self.numero)
        self.processo = maiuscula(self.processo)
        self.cota = maiuscula(self.cota)
        self.fornecedor = maiuscula(self.fornecedor)
        self.objeto = maiuscula(self.objeto)
        self.validade = somar_um_ano(self.inicio_vigencia)
        super().save(*args, **kwargs)

    # situação
    @property
    def vigente(self) -> bool:
        return hoje() <= self.validade

    @property
    def status(self) -> str:
        return "Vigente" if self.vigente else "Vencida"

    @property
    def meses_para_vencer(self) -> int:
        """Meses inteiros (arredondados) até a validade; 0 se já venceu."""
        return max(0, floor((self.validade - hoje()).days / 30.4375 + 0.5))

    # valores
    @property
    def valor_total(self) -> Decimal:
        return self._anotado("total_ata")

    @property
    def valor_empenhado(self) -> Decimal:
        return self._anotado("total_empenhado")

    @property
    def valor_utilizado(self) -> Decimal:
        return self._anotado("total_utilizado")

    @property
    def saldo_a_empenhar(self) -> Decimal:
        return self._anotado("saldo_empenhar")

    @property
    def saldo_a_utilizar(self) -> Decimal:
        return self._anotado("saldo_utilizar")

    @property
    def percentual_utilizado(self) -> Decimal:
        return dinheiro(self.valor_utilizado * 100 / self.valor_total) if self.valor_total else ZERO


class ItemAta(models.Model):
    ata = models.ForeignKey(Ata, on_delete=models.CASCADE, related_name="itens")
    codigo = models.CharField("código", max_length=50)
    produto = models.CharField("produto", max_length=200)
    marca = models.CharField("marca", max_length=100, blank=True)
    unidade = models.CharField("unidade de medida", max_length=20)
    quantidade = models.PositiveIntegerField("quantidade", validators=[MinValueValidator(1)])
    valor_unitario = models.DecimalField("valor unitário", max_digits=14, decimal_places=2,
                                         validators=[MinValueValidator(Decimal("0.01"))])
    valor_decreto = models.DecimalField("valor do decreto", max_digits=16, decimal_places=2, default=ZERO,
                                        editable=False)

    class Meta:
        verbose_name = "item da ata"
        verbose_name_plural = "itens da ata"
        ordering = ["ata", "id"]
        constraints = [UniqueConstraint(fields=["ata", "codigo"], name="item_ata_codigo_unico")]

    def __str__(self):
        return f"{self.ata.numero} · {self.codigo} · {self.produto} ({self.unidade})"

    def save(self, *args, **kwargs):
        self.codigo = maiuscula(self.codigo)
        self.produto = maiuscula(self.produto)
        self.marca = maiuscula(self.marca)
        self.unidade = maiuscula(self.unidade)
        self.valor_decreto = dinheiro(self.quantidade * self.valor_unitario)
        super().save(*args, **kwargs)

    def empenhado_exceto(self, empenho_pk=None) -> int:
        qs = self.itens_empenho.all()
        if empenho_pk:
            qs = qs.exclude(empenho_id=empenho_pk)
        return _soma_int(qs, "quantidade_empenhada")

    @property
    def quantidade_empenhada(self) -> int:
        return self.empenhado_exceto()

    @property
    def saldo_quantidade(self) -> int:
        return self.quantidade - self.quantidade_empenhada


# ----------------------------------------------------------------------------- nota de empenho
class EmpenhoQuerySet(models.QuerySet):
    def com_totais(self):
        return self.annotate(
            total_empenho=_soma(ItemEmpenho.objects.filter(empenho=OuterRef("pk")), "valor_empenhado", "empenho"),
            total_usado=_soma(ItemUtilizacao.objects.filter(utilizacao__empenho=OuterRef("pk")),
                              "valor_utilizado", "utilizacao__empenho"),
        ).annotate(saldo_empenho=F("total_empenho") - F("total_usado"))


class Empenho(_Totais, models.Model):
    numero = models.CharField("nota de empenho", max_length=50)
    ata = models.ForeignKey(Ata, verbose_name="ata", on_delete=models.PROTECT, related_name="empenhos")
    processo = models.CharField("processo (opcional)", max_length=50, blank=True)
    data_emissao = models.DateField("data de emissão")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    objects = EmpenhoQuerySet.as_manager()

    class Meta:
        verbose_name = "nota de empenho"
        verbose_name_plural = "notas de empenho"
        ordering = ["-data_emissao", "numero"]
        constraints = [UniqueConstraint(Lower("numero"), name="empenho_numero_unico_ci",
                                        violation_error_message="Já existe um empenho com este número.")]

    def __str__(self):
        return f"Empenho {self.numero}"

    def save(self, *args, **kwargs):
        self.numero = maiuscula(self.numero)
        self.processo = maiuscula(self.processo)
        super().save(*args, **kwargs)

    @property
    def fornecedor(self) -> str:
        return self.ata.fornecedor

    @property
    def valor_empenhado(self) -> Decimal:
        return self._anotado("total_empenho")

    @property
    def valor_utilizado(self) -> Decimal:
        return self._anotado("total_usado")

    @property
    def saldo(self) -> Decimal:
        return self._anotado("saldo_empenho")


class ItemEmpenho(models.Model):
    empenho = models.ForeignKey(Empenho, on_delete=models.CASCADE, related_name="itens")
    item_ata = models.ForeignKey(ItemAta, verbose_name="material (item da ata)", on_delete=models.PROTECT,
                                 related_name="itens_empenho")
    quantidade_empenhada = models.PositiveIntegerField("quantidade empenhada", validators=[MinValueValidator(1)])
    valor_unitario = models.DecimalField("valor unitário", max_digits=14, decimal_places=2, default=ZERO,
                                         editable=False)
    valor_empenhado = models.DecimalField("valor empenhado", max_digits=16, decimal_places=2, default=ZERO,
                                          editable=False)

    class Meta:
        verbose_name = "item do empenho"
        verbose_name_plural = "itens do empenho"
        ordering = ["empenho", "id"]
        constraints = [UniqueConstraint(fields=["empenho", "item_ata"], name="item_empenho_unico")]

    def __str__(self):
        return f"{self.empenho.numero} · {self.item_ata.codigo} · {self.quantidade_empenhada}"

    def save(self, *args, **kwargs):
        self.valor_unitario = self.item_ata.valor_unitario
        self.valor_empenhado = dinheiro(self.quantidade_empenhada * self.valor_unitario)
        super().save(*args, **kwargs)

    def utilizado_exceto(self, utilizacao_pk=None) -> int:
        qs = self.itens_utilizacao.all()
        if utilizacao_pk:
            qs = qs.exclude(utilizacao_id=utilizacao_pk)
        return _soma_int(qs, "quantidade_utilizada")

    @property
    def quantidade_utilizada(self) -> int:
        return self.utilizado_exceto()

    @property
    def saldo_quantidade(self) -> int:
        return self.quantidade_empenhada - self.quantidade_utilizada

    @property
    def saldo_valor(self) -> Decimal:
        return dinheiro(self.saldo_quantidade * self.valor_unitario)


# ----------------------------------------------------------------------------- utilização do empenho
class Utilizacao(models.Model):
    class Situacao(models.TextChoices):
        ANDAMENTO = "ANDAMENTO", "ANDAMENTO"
        SOLICITADO = "SOLICITADO", "SOLICITADO"
        CANCELADO = "CANCELADO", "CANCELADO"
        FINALIZADO = "FINALIZADO", "FINALIZADO"

    empenho = models.ForeignKey(
        Empenho,
        verbose_name="número do empenho",
        on_delete=models.PROTECT,
        related_name="utilizacoes",
    )
    data_utilizacao = models.DateField("data da utilização")
    nota_fiscal = models.CharField("nota fiscal", max_length=50)
    data_nota_fiscal = models.DateField("data da nota fiscal")
    processo = models.CharField("processo", max_length=100, blank=True, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    situacao = models.CharField(
        "situação",
        max_length=20,
        choices=Situacao.choices,
        default=Situacao.SOLICITADO,
    )
    nota_liquidacao = models.CharField(
        "nota de liquidação",
        max_length=100,
        blank=True,
        null=True,
    )

    class Meta:
        verbose_name = "utilização"
        verbose_name_plural = "utilizações"
        ordering = ["-data_utilizacao", "-id"]

    def __str__(self):
        return f"Utilização #{self.pk or 'nova'} · {self.empenho.numero} · NF {self.nota_fiscal}"

    def save(self, *args, **kwargs):
        self.nota_fiscal = maiuscula(self.nota_fiscal)
        if self.processo:
            self.processo = maiuscula(self.processo)
        if self.nota_liquidacao:
            self.nota_liquidacao = maiuscula(self.nota_liquidacao)
        super().save(*args, **kwargs)

    @property
    def ata(self) -> Ata:
        return self.empenho.ata

    @property
    def fornecedor(self) -> str:
        return self.empenho.ata.fornecedor

    @property
    def valor_utilizado(self) -> Decimal:
        return self.itens.aggregate(t=Sum("valor_utilizado"))["t"] or ZERO


class ItemUtilizacao(models.Model):
    utilizacao = models.ForeignKey(Utilizacao, on_delete=models.CASCADE, related_name="itens")
    item_empenho = models.ForeignKey(ItemEmpenho, verbose_name="material (item do empenho)",
                                     on_delete=models.PROTECT, related_name="itens_utilizacao")
    quantidade_utilizada = models.PositiveIntegerField("quantidade utilizada", validators=[MinValueValidator(1)])
    valor_unitario = models.DecimalField("valor unitário", max_digits=14, decimal_places=2, default=ZERO,
                                         editable=False)
    valor_utilizado = models.DecimalField("valor utilizado", max_digits=16, decimal_places=2, default=ZERO,
                                          editable=False)

    class Meta:
        verbose_name = "item da utilização"
        verbose_name_plural = "itens da utilização"
        ordering = ["utilizacao", "id"]
        constraints = [UniqueConstraint(fields=["utilizacao", "item_empenho"], name="item_utilizacao_unico")]

    def __str__(self):
        return f"{self.item_empenho.item_ata.codigo} · {self.quantidade_utilizada}"

    def save(self, *args, **kwargs):
        self.valor_unitario = self.item_empenho.valor_unitario
        self.valor_utilizado = dinheiro(self.quantidade_utilizada * self.valor_unitario)
        super().save(*args, **kwargs)
