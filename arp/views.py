from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect
import csv
from decimal import Decimal
from django.http import HttpResponse
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)
from .forms import (
    MENSAGEM_REGISTRO_SUCESSO,
    AtaFiltroForm,
    AtaForm,
    EmpenhoFiltroForm,
    EmpenhoForm,
    ItemAtaFiltroForm,
    ItemAtaFormSet,
    ItemEmpenhoFormSet,
    ItemUtilizacaoFormSet,
    PainelFiltroForm,
    SetorForm,
    UsuarioCreateForm,
    UtilizacaoForm,
    registrar_sucesso,
    validar_itens_ata,
    validar_itens_empenho,
    validar_itens_utilizacao,
    UtilizacaoFiltroForm
)
from .models import (
    ZERO,
    Ata,
    Empenho,
    ItemAta,
    ItemEmpenho,
    ItemUtilizacao,
    Setor,
    Utilizacao,
    hoje,
)

User = get_user_model()
PAGINACAO_PADRAO = 8


class MensagemSucessoMixin:
    mensagem_sucesso = MENSAGEM_REGISTRO_SUCESSO

    def _notificar_sucesso(self, form=None):
        msg = getattr(form, "mensagem_sucesso", None) or self.mensagem_sucesso
        registrar_sucesso(self.request, msg)

    def form_valid(self, form):
        response = super().form_valid(form)
        self._notificar_sucesso(form)
        return response

    def form_invalid(self, form):
        return super().form_invalid(form)

    def form_valid_delete(self, request, *args, **kwargs):
        response = super().delete(request, *args, **kwargs)
        messages.success(request, self.mensagem_sucesso)
        return response

    def delete(self, request, *args, **kwargs):
        return self.form_valid_delete(request, *args, **kwargs)


class PainelGeralView(LoginRequiredMixin, TemplateView):
    template_name = "arp/painel.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filtro_form = PainelFiltroForm(self.request.GET)
        atas_qs = Ata.objects.com_totais().select_related("setor")
        data_hoje = hoje()

        if filtro_form.is_valid():
            setor = filtro_form.cleaned_data.get("setor")
            vigencia = filtro_form.cleaned_data.get("vigencia")
            inicio_de = filtro_form.cleaned_data.get("inicio_de")
            inicio_ate = filtro_form.cleaned_data.get("inicio_ate")

            if setor:
                atas_qs = atas_qs.filter(setor=setor)
            if vigencia == "vigente":
                atas_qs = atas_qs.filter(validade__gte=data_hoje)
            elif vigencia == "vencida":
                atas_qs = atas_qs.filter(validade__lt=data_hoje)

            if inicio_de:
                atas_qs = atas_qs.filter(inicio_vigencia__gte=inicio_de)
            if inicio_ate:
                atas_qs = atas_qs.filter(inicio_vigencia__lte=inicio_ate)

        atas = list(atas_qs)
        ata_ids = [a.pk for a in atas]

        ha_filtro_ativo = bool(
            self.request.GET
            and filtro_form.is_valid()
            and (
                filtro_form.cleaned_data.get("setor")
                or filtro_form.cleaned_data.get("vigencia")
                or filtro_form.cleaned_data.get("inicio_de")
                or filtro_form.cleaned_data.get("inicio_ate")
            )
        )

        if ha_filtro_ativo:
            empenhos = list(Empenho.objects.com_totais().filter(ata_id__in=ata_ids).select_related("ata"))
        else:
            empenhos = list(Empenho.objects.com_totais().select_related("ata"))

        valor_geral_atas = sum((a.valor_total for a in atas), ZERO)
        saldo_geral_atas_empenhar = sum((a.saldo_a_empenhar for a in atas), ZERO)
        saldo_geral_atas_utilizar = sum((a.saldo_a_utilizar for a in atas), ZERO)

        valor_geral_empenhos = sum((e.valor_empenhado for e in empenhos), ZERO)
        valor_geral_utilizado = sum((e.valor_utilizado for e in empenhos), ZERO)
        saldo_geral_empenhos = sum((e.saldo for e in empenhos), ZERO)

        context.update(
            {
                "filtro_form": filtro_form,
                "sidebar_bg": "#417690",
                "total_atas": len(atas),
                "total_empenhos": len(empenhos),
                "total_setores": Setor.objects.count(),
                "total_usuarios": User.objects.count(),
                "valor_geral_atas": valor_geral_atas,
                "saldo_geral_atas_empenhar": saldo_geral_atas_empenhar,
                "saldo_geral_atas_utilizar": saldo_geral_atas_utilizar,
                "valor_geral_empenhos": valor_geral_empenhos,
                "valor_geral_utilizado": valor_geral_utilizado,
                "saldo_geral_empenhos": saldo_geral_empenhos,
                "valor_geral": valor_geral_atas,
            }
        )
        return context


class SetorListView(LoginRequiredMixin, ListView):
    model = Setor
    template_name = "arp/setor_list.html"
    context_object_name = "setores"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        return super().get_queryset().annotate(total_atas=Count("atas"))


class SetorCreateView(LoginRequiredMixin, MensagemSucessoMixin, CreateView):
    model = Setor
    form_class = SetorForm
    template_name = "arp/setor_form.html"
    success_url = reverse_lazy("arp:setor_list")


class SetorUpdateView(LoginRequiredMixin, MensagemSucessoMixin, UpdateView):
    model = Setor
    form_class = SetorForm
    template_name = "arp/setor_form.html"
    success_url = reverse_lazy("arp:setor_list")


class SetorDeleteView(LoginRequiredMixin, MensagemSucessoMixin, DeleteView):
    model = Setor
    template_name = "arp/setor_confirm_delete.html"
    success_url = reverse_lazy("arp:setor_list")
    mensagem_sucesso = "Setor excluído com sucesso!"


# ----------------------------------------------------------------------------- USUÁRIO
class UsuarioListView(LoginRequiredMixin, ListView):
    model = User
    template_name = "arp/usuario_list.html"
    context_object_name = "usuarios"
    ordering = ["username"]
    paginate_by = PAGINACAO_PADRAO


class UsuarioCreateView(LoginRequiredMixin, MensagemSucessoMixin, CreateView):
    model = User
    form_class = UsuarioCreateForm
    template_name = "arp/usuario_form.html"
    success_url = reverse_lazy("arp:usuario_list")


class UsuarioUpdateView(LoginRequiredMixin, MensagemSucessoMixin, UpdateView):
    model = User
    fields = ["username", "first_name", "last_name", "email", "is_staff", "is_active"]
    template_name = "arp/usuario_form.html"
    success_url = reverse_lazy("arp:usuario_list")
    mensagem_sucesso = "Usuário registrado com sucesso!"


class UsuarioDeleteView(LoginRequiredMixin, MensagemSucessoMixin, DeleteView):
    model = User
    template_name = "arp/usuario_confirm_delete.html"
    success_url = reverse_lazy("arp:usuario_list")
    mensagem_sucesso = "Usuário excluído com sucesso!"


# ----------------------------------------------------------------------------- ATA DE REGISTRO DE PREÇO
class AtaListView(LoginRequiredMixin, ListView):
    model = Ata
    template_name = "arp/ata_list.html"
    context_object_name = "atas"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        qs = super().get_queryset().com_totais().select_related("setor")
        form = AtaFiltroForm(self.request.GET)
        data_hoje = hoje()
        if form.is_valid():
            setor = form.cleaned_data.get("setor")
            numero = form.cleaned_data.get("numero")
            fornecedor = form.cleaned_data.get("fornecedor")
            objeto = form.cleaned_data.get("objeto")
            vigencia = form.cleaned_data.get("vigencia")
            elaboracao_de = form.cleaned_data.get("elaboracao_de")
            elaboracao_ate = form.cleaned_data.get("elaboracao_ate")

            if setor:
                qs = qs.filter(setor=setor)
            if numero:
                qs = qs.filter(numero__icontains=numero.strip())
            if fornecedor:
                qs = qs.filter(fornecedor__icontains=fornecedor.strip())
            if objeto:
                qs = qs.filter(objeto__icontains=objeto.strip())
            if vigencia == "vigente":
                qs = qs.filter(validade__gte=data_hoje)
            elif vigencia == "vencida":
                qs = qs.filter(validade__lt=data_hoje)
            if elaboracao_de:
                qs = qs.filter(inicio_vigencia__gte=elaboracao_de)
            if elaboracao_ate:
                qs = qs.filter(inicio_vigencia__lte=elaboracao_ate)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        atas = list(self.object_list)
        context["filtro_form"] = AtaFiltroForm(self.request.GET)
        context["numeros_ata"] = list(
            Ata.objects.order_by("numero").values_list("numero", flat=True).distinct()
        )
        context["valor_geral_ata"] = sum((a.valor_total for a in atas), ZERO)
        context["valor_geral_empenhado"] = sum((a.valor_empenhado for a in atas), ZERO)
        context["saldo_geral_ata"] = sum((a.saldo_a_empenhar for a in atas), ZERO)
        context["valor_geral"] = context["valor_geral_ata"]
        return context

class AtaDetailView(LoginRequiredMixin, DetailView):
    model = Ata
    template_name = "arp/ata_detail.html"
    context_object_name = "ata"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .com_totais()
            .select_related("setor")
            .prefetch_related(
                Prefetch(
                    "itens",
                    queryset=ItemAta.objects.order_by("id").prefetch_related(
                        "itens_empenho__itens_utilizacao"
                    ),
                ),
                "empenhos",
            )
        )

class AtaCreateView(LoginRequiredMixin, MensagemSucessoMixin, CreateView):
    model = Ata
    form_class = AtaForm
    template_name = "arp/ata_form.html"
    success_url = reverse_lazy("arp:ata_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["itens_formset"] = ItemAtaFormSet(self.request.POST, instance=self.object)
        else:
            context["itens_formset"] = ItemAtaFormSet(instance=self.object)
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["itens_formset"]
        try:
            if not formset.is_valid():
                return self.render_to_response(context)
            formset.instance = form.instance
            validar_itens_ata(formset)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.render_to_response(context)

        self.object = form.save()
        formset.instance = self.object
        formset.save()
        self._notificar_sucesso(form)
        return redirect(self.get_success_url())


class AtaUpdateView(LoginRequiredMixin, MensagemSucessoMixin, UpdateView):
    model = Ata
    form_class = AtaForm
    template_name = "arp/ata_form.html"
    success_url = reverse_lazy("arp:ata_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["itens_formset"] = ItemAtaFormSet(self.request.POST, instance=self.object)
        else:
            context["itens_formset"] = ItemAtaFormSet(instance=self.object)
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["itens_formset"]
        try:
            if not formset.is_valid():
                return self.render_to_response(context)
            formset.instance = form.instance
            validar_itens_ata(formset)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.render_to_response(context)

        self.object = form.save()
        formset.instance = self.object
        formset.save()
        self._notificar_sucesso(form)
        return redirect(self.get_success_url())


class AtaDeleteView(LoginRequiredMixin, MensagemSucessoMixin, DeleteView):
    model = Ata
    template_name = "arp/ata_confirm_delete.html"
    success_url = reverse_lazy("arp:ata_list")
    mensagem_sucesso = "Ata excluída com sucesso!"


# ----------------------------------------------------------------------------- ITENS DA ATA
class ItemAtaListView(ListView):
    model = ItemAta
    template_name = "arp/item_ata_list.html"
    context_object_name = "itens"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        qs = super().get_queryset().select_related("ata", "ata__setor")
        form = ItemAtaFiltroForm(self.request.GET)
        if form.is_valid():
            numero_ata = form.cleaned_data.get("numero_ata")
            objeto = form.cleaned_data.get("objeto")
            fornecedor = form.cleaned_data.get("fornecedor")
            if numero_ata:
                qs = qs.filter(ata__numero__icontains=numero_ata.strip())
            if objeto:
                qs = qs.filter(ata__objeto__icontains=objeto.strip())
            if fornecedor:
                qs = qs.filter(ata__fornecedor__icontains=fornecedor.strip())
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        itens = list(self.object_list)
        context["filtro_form"] = ItemAtaFiltroForm(self.request.GET)
        context["total_itens"] = len(itens)
        context["valor_geral_itens"] = sum((i.valor_decreto for i in itens), ZERO)
        context["valor_geral"] = context["valor_geral_itens"]
        return context


class ItemAtaDetailView(DetailView):
    model = ItemAta
    template_name = "arp/item_ata_detail.html"
    context_object_name = "item"

    def get_queryset(self):
        return super().get_queryset().select_related("ata", "ata__setor")


class ItemAtaCreateView(MensagemSucessoMixin, CreateView):
    model = ItemAta
    fields = ["ata", "codigo", "produto", "marca", "unidade", "quantidade", "valor_unitario"]
    template_name = "arp/item_ata_form.html"
    success_url = reverse_lazy("arp:item_ata_list")
    mensagem_sucesso = "Item da ata registrado com sucesso!"


class ItemAtaUpdateView(MensagemSucessoMixin, UpdateView):
    model = ItemAta
    fields = ["ata", "codigo", "produto", "marca", "unidade", "quantidade", "valor_unitario"]
    template_name = "arp/item_ata_form.html"
    success_url = reverse_lazy("arp:item_ata_list")
    mensagem_sucesso = "Item da ata registrado com sucesso!"


class ItemAtaDeleteView(MensagemSucessoMixin, DeleteView):
    model = ItemAta
    template_name = "arp/item_ata_confirm_delete.html"
    success_url = reverse_lazy("arp:item_ata_list")
    mensagem_sucesso = "Item da ata excluído com sucesso!"


# ----------------------------------------------------------------------------- EMPENHO
class EmpenhoListView(LoginRequiredMixin, ListView):
    model = Empenho
    template_name = "arp/empenho_list.html"
    context_object_name = "empenhos"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        qs = super().get_queryset().com_totais().select_related("ata", "ata__setor")
        form = EmpenhoFiltroForm(self.request.GET)
        if form.is_valid():
            setor = form.cleaned_data.get("setor")
            numero_empenho = form.cleaned_data.get("numero_empenho")
            fornecedor = form.cleaned_data.get("fornecedor")
            objeto = form.cleaned_data.get("objeto")
            if setor:
                qs = qs.filter(ata__setor=setor)
            if numero_empenho:
                qs = qs.filter(numero__icontains=numero_empenho.strip())
            if fornecedor:
                qs = qs.filter(ata__fornecedor__icontains=fornecedor.strip())
            if objeto:
                qs = qs.filter(ata__objeto__icontains=objeto.strip())
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        empenhos = list(self.object_list)
        context["filtro_form"] = EmpenhoFiltroForm(self.request.GET)
        context["valor_geral_empenhado"] = sum((e.valor_empenhado for e in empenhos), ZERO)
        context["valor_geral_utilizado"] = sum((e.valor_utilizado for e in empenhos), ZERO)
        context["saldo_geral_empenho"] = sum((e.saldo for e in empenhos), ZERO)
        context["valor_geral"] = context["valor_geral_empenhado"]
        return context


class EmpenhoDetailView(LoginRequiredMixin, DetailView):
    model = Empenho
    template_name = "arp/empenho_detail.html"
    context_object_name = "empenho"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .com_totais()
            .select_related("ata", "ata__setor")
            .prefetch_related(
                Prefetch(
                    "itens",
                    queryset=ItemEmpenho.objects.order_by("id").select_related("item_ata").prefetch_related(
                        "itens_utilizacao"
                    ),
                )
            )
        )


class EmpenhoCreateView(LoginRequiredMixin, MensagemSucessoMixin, CreateView):
    model = Empenho
    form_class = EmpenhoForm
    template_name = "arp/empenho_form.html"
    success_url = reverse_lazy("arp:empenho_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["itens_formset"] = ItemEmpenhoFormSet(self.request.POST, instance=self.object)
        else:
            context["itens_formset"] = ItemEmpenhoFormSet(instance=self.object)
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["itens_formset"]
        ata = form.cleaned_data.get("ata")
        if ata:
            form.instance.ata = ata
        try:
            if not formset.is_valid():
                return self.render_to_response(context)
            formset.instance = form.instance
            validar_itens_empenho(formset, ata.pk if ata else None)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.render_to_response(context)

        self.object = form.save()
        formset.instance = self.object
        formset.save()
        self._notificar_sucesso(form)
        return redirect(self.get_success_url())


class EmpenhoUpdateView(LoginRequiredMixin, MensagemSucessoMixin, UpdateView):
    model = Empenho
    form_class = EmpenhoForm
    template_name = "arp/empenho_form.html"
    success_url = reverse_lazy("arp:empenho_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["itens_formset"] = ItemEmpenhoFormSet(self.request.POST, instance=self.object)
        else:
            context["itens_formset"] = ItemEmpenhoFormSet(instance=self.object)
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["itens_formset"]
        try:
            if not formset.is_valid():
                return self.render_to_response(context)
            formset.instance = form.instance
            validar_itens_empenho(formset, self.object.ata_id)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.render_to_response(context)

        self.object = form.save()
        formset.instance = self.object
        formset.save()
        self._notificar_sucesso(form)
        return redirect(self.get_success_url())


class EmpenhoDeleteView(LoginRequiredMixin, MensagemSucessoMixin, DeleteView):
    model = Empenho
    template_name = "arp/empenho_confirm_delete.html"
    success_url = reverse_lazy("arp:empenho_list")
    mensagem_sucesso = "Empenho excluído com sucesso!"


# ----------------------------------------------------------------------------- ITENS DO EMPENHO
class ItemEmpenhoListView(ListView):
    model = ItemEmpenho
    template_name = "arp/item_empenho_list.html"
    context_object_name = "itens"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        return super().get_queryset().select_related("empenho", "empenho__ata", "item_ata")


class ItemEmpenhoDetailView(DetailView):
    model = ItemEmpenho
    template_name = "arp/item_empenho_detail.html"
    context_object_name = "item"

    def get_queryset(self):
        return super().get_queryset().select_related("empenho", "empenho__ata", "item_ata")


class ItemEmpenhoCreateView(MensagemSucessoMixin, CreateView):
    model = ItemEmpenho
    fields = ["empenho", "item_ata", "quantidade_empenhada"]
    template_name = "arp/item_empenho_form.html"
    success_url = reverse_lazy("arp:item_empenho_list")
    mensagem_sucesso = "Item do empenho registrado com sucesso!"


class ItemEmpenhoUpdateView(MensagemSucessoMixin, UpdateView):
    model = ItemEmpenho
    fields = ["empenho", "item_ata", "quantidade_empenhada"]
    template_name = "arp/item_empenho_form.html"
    success_url = reverse_lazy("arp:item_empenho_list")
    mensagem_sucesso = "Item do empenho registrado com sucesso!"


class ItemEmpenhoDeleteView(MensagemSucessoMixin, DeleteView):
    model = ItemEmpenho
    template_name = "arp/item_empenho_confirm_delete.html"
    success_url = reverse_lazy("arp:item_empenho_list")
    mensagem_sucesso = "Item do empenho excluído com sucesso!"


class UtilizacaoListView(LoginRequiredMixin, ListView):
    model = Utilizacao
    template_name = "arp/utilizacao_list.html"
    context_object_name = "utilizacoes"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("empenho", "empenho__ata", "empenho__ata__setor")
            .annotate(total_utilizado=Coalesce(Sum("itens__valor_utilizado"), ZERO))
        )
        form = UtilizacaoFiltroForm(self.request.GET)
        if form.is_valid():
            setor = form.cleaned_data.get("setor")
            numero_empenho = form.cleaned_data.get("numero_empenho")
            objeto = form.cleaned_data.get("objeto")
            nota_fiscal = form.cleaned_data.get("nota_fiscal")
            processo = form.cleaned_data.get("processo")
            nota_liquidacao = form.cleaned_data.get("nota_liquidacao")
            situacao = form.cleaned_data.get("situacao")

            if setor:
                qs = qs.filter(empenho__ata__setor=setor)
            if numero_empenho:
                qs = qs.filter(empenho__numero__icontains=numero_empenho.strip())
            if objeto:
                qs = qs.filter(empenho__ata__objeto__icontains=objeto.strip())
            if nota_fiscal:
                qs = qs.filter(nota_fiscal__icontains=nota_fiscal.strip())
            if nota_liquidacao:
                qs = qs.filter(nota_liquidacao__icontains=nota_liquidacao.strip())
            if situacao:
                qs = qs.filter(situacao=situacao)
            if nota_fiscal:
                qs = qs.filter(nota_fiscal__icontains=nota_fiscal.strip())
            if processo:
                qs = qs.filter(processo__icontains=processo.strip())
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        utilizacoes = list(self.object_list)
        context["filtro_form"] = UtilizacaoFiltroForm(self.request.GET)
        context["valor_geral_utilizado"] = sum((u.total_utilizado for u in utilizacoes), ZERO)
        return context


class UtilizacaoDetailView(LoginRequiredMixin, DetailView):
    model = Utilizacao
    template_name = "arp/utilizacao_detail.html"
    context_object_name = "utilizacao"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("empenho", "empenho__ata", "empenho__ata__setor")
            .prefetch_related("itens__item_empenho__item_ata")
        )


class UtilizacaoCreateView(LoginRequiredMixin, MensagemSucessoMixin, CreateView):
    model = Utilizacao
    form_class = UtilizacaoForm
    template_name = "arp/utilizacao_form.html"
    success_url = reverse_lazy("arp:utilizacao_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["itens_formset"] = ItemUtilizacaoFormSet(self.request.POST, instance=self.object)
        else:
            context["itens_formset"] = ItemUtilizacaoFormSet(instance=self.object)
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["itens_formset"]
        empenho = form.cleaned_data.get("empenho")
        if empenho:
            form.instance.empenho = empenho
        try:
            if not formset.is_valid():
                return self.render_to_response(context)
            formset.instance = form.instance
            validar_itens_utilizacao(formset, empenho.pk if empenho else None)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.render_to_response(context)

        self.object = form.save()
        formset.instance = self.object
        formset.save()
        self._notificar_sucesso(form)
        return redirect(self.get_success_url())


class UtilizacaoUpdateView(LoginRequiredMixin, MensagemSucessoMixin, UpdateView):
    model = Utilizacao
    form_class = UtilizacaoForm
    template_name = "arp/utilizacao_form.html"
    success_url = reverse_lazy("arp:utilizacao_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.POST:
            context["itens_formset"] = ItemUtilizacaoFormSet(self.request.POST, instance=self.object)
        else:
            context["itens_formset"] = ItemUtilizacaoFormSet(instance=self.object)
        return context

    def form_valid(self, form):
        context = self.get_context_data()
        formset = context["itens_formset"]
        try:
            if not formset.is_valid():
                return self.render_to_response(context)
            formset.instance = form.instance
            validar_itens_utilizacao(formset, self.object.empenho_id)
        except ValidationError as exc:
            form.add_error(None, exc)
            return self.render_to_response(context)

        self.object = form.save()
        formset.instance = self.object
        formset.save()
        self._notificar_sucesso(form)
        return redirect(self.get_success_url())


class UtilizacaoDeleteView(LoginRequiredMixin, MensagemSucessoMixin, DeleteView):
    model = Utilizacao
    template_name = "arp/utilizacao_confirm_delete.html"
    success_url = reverse_lazy("arp:utilizacao_list")
    mensagem_sucesso = "Utilização excluída com sucesso!"


# ----------------------------------------------------------------------------- ITENS DA UTILIZAÇÃO
class ItemUtilizacaoListView(ListView):
    model = ItemUtilizacao
    template_name = "arp/item_utilizacao_list.html"
    context_object_name = "itens"
    paginate_by = PAGINACAO_PADRAO

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("utilizacao", "utilizacao__empenho", "item_empenho", "item_empenho__item_ata")
        )


class ItemUtilizacaoDetailView(DetailView):
    model = ItemUtilizacao
    template_name = "arp/item_utilizacao_detail.html"
    context_object_name = "item"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("utilizacao", "utilizacao__empenho", "item_empenho", "item_empenho__item_ata")
        )


class ItemUtilizacaoCreateView(MensagemSucessoMixin, CreateView):
    model = ItemUtilizacao
    fields = ["utilizacao", "item_empenho", "quantidade_utilizada"]
    template_name = "arp/item_utilizacao_form.html"
    success_url = reverse_lazy("arp:item_utilizacao_list")
    mensagem_sucesso = "Item da utilização registrado com sucesso!"


class ItemUtilizacaoUpdateView(MensagemSucessoMixin, UpdateView):
    model = ItemUtilizacao
    fields = ["utilizacao", "item_empenho", "quantidade_utilizada"]
    template_name = "arp/item_utilizacao_form.html"
    success_url = reverse_lazy("arp:item_utilizacao_list")
    mensagem_sucesso = "Item da utilização registrado com sucesso!"


class ItemUtilizacaoDeleteView(MensagemSucessoMixin, DeleteView):
    model = ItemUtilizacao
    template_name = "arp/item_utilizacao_confirm_delete.html"
    success_url = reverse_lazy("arp:item_utilizacao_list")
    mensagem_sucesso = "Item da utilização excluído com sucesso!"


def itens_ata_json(request, ata_id):
    ata = get_object_or_404(Ata, pk=ata_id)
    itens = ata.itens.all().order_by("id")
    dados = []
    for item in itens:
        saldo = item.saldo_quantidade
        dados.append({
            "id": item.pk,
            "codigo": item.codigo,
            "produto": item.produto,
            "unidade": item.unidade,
            "saldo": saldo,
            "valor_unitario": str(item.valor_unitario),
            "label": f"{item.codigo} · {item.produto} ({item.unidade}) — Saldo ARP: {saldo}",
        })
    return JsonResponse({"itens": dados})


def itens_empenho_json(request, empenho_id):
    empenho = get_object_or_404(Empenho, pk=empenho_id)
    itens = empenho.itens.select_related("item_ata").order_by("id")
    dados = []
    for item in itens:
        saldo = item.saldo_quantidade
        dados.append({
            "id": item.pk,
            "codigo": item.item_ata.codigo,
            "produto": item.item_ata.produto,
            "unidade": item.item_ata.unidade,
            "saldo": saldo,
            "valor_unitario": str(item.valor_unitario),
            "label": f"{item.item_ata.codigo} · {item.item_ata.produto} ({item.item_ata.unidade}) — Saldo Empenho: {saldo}",
        })
    return JsonResponse({"itens": dados})


class RelatorioCsvView(TemplateView):
    template_name = "arp/relatorio_csv.html"

    TIPOS_RELATORIO = {
        "atas": "Atas de Registro de Preço",
        "itens_ata": "Itens das Atas",
        "empenhos": "Empenhos",
        "itens_empenho": "Itens dos Empenhos",
        "utilizacoes": "Utilizações",
        "itens_utilizacao": "Itens das Utilizações",
    }

    @staticmethod
    def _fmt_moeda(valor):
        if valor is None:
            valor = ZERO
        return f"{Decimal(valor):.2f}".replace(".", ",")

    @staticmethod
    def _upper(valor):
        return str(valor).strip().upper() if valor is not None else ""

    def get(self, request, *args, **kwargs):
        tipo = request.GET.get("tipo")
        if tipo in self.TIPOS_RELATORIO:
            return self._gerar_csv(request, tipo)
        return super().get(request, *args, **kwargs)

    def _gerar_csv(self, request, tipo):
        data_hoje = hoje()
        response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"] = f'attachment; filename="relatorio_{tipo}_{data_hoje:%Y%m%d}.csv"'

        writer = csv.writer(response, delimiter=";", lineterminator="\n")

        if tipo == "atas":
            writer.writerow([
                "NÚMERO DA ATA",
                "PROCESSO",
                "SETOR",
                "FORNECEDOR",
                "OBJETO",
                "COTA",
                "INÍCIO VIGÊNCIA",
                "VALIDADE",
                "SITUAÇÃO",
                "MESES P/ VENCER",
                "VALOR TOTAL (R$)",
                "VALOR EMPENHADO (R$)",
                "SALDO A EMPENHAR (R$)",
                "VALOR UTILIZADO (R$)",
                "SALDO A UTILIZAR (R$)",
            ])
            qs = Ata.objects.com_totais().select_related("setor").order_by("numero")
            for a in qs:
                writer.writerow([
                    self._upper(a.numero),
                    self._upper(a.processo),
                    self._upper(a.setor.nome),
                    self._upper(a.fornecedor),
                    self._upper(a.objeto),
                    self._upper(a.cota),
                    a.inicio_vigencia.strftime("%d/%m/%Y") if a.inicio_vigencia else "",
                    a.validade.strftime("%d/%m/%Y") if a.validade else "",
                    self._upper(a.status),
                    a.meses_para_vencer,
                    self._fmt_moeda(a.valor_total),
                    self._fmt_moeda(a.valor_empenhado),
                    self._fmt_moeda(a.saldo_a_empenhar),
                    self._fmt_moeda(a.valor_utilizado),
                    self._fmt_moeda(a.saldo_a_utilizar),
                ])

        elif tipo == "itens_ata":
            writer.writerow([
                "NÚMERO DA ATA",
                "FORNECEDOR",
                "OBJETO",
                "CÓDIGO",
                "PRODUTO",
                "MARCA",
                "UNIDADE",
                "QUANTIDADE ATA",
                "QUANTIDADE EMPENHADA",
                "SALDO QUANTIDADE",
                "VALOR UNITÁRIO (R$)",
                "VALOR TOTAL ITEM (R$)",
            ])
            qs = ItemAta.objects.select_related("ata", "ata__setor").order_by("ata__numero", "id")
            for item in qs:
                writer.writerow([
                    self._upper(item.ata.numero),
                    self._upper(item.ata.fornecedor),
                    self._upper(item.ata.objeto),
                    self._upper(item.codigo),
                    self._upper(item.produto),
                    self._upper(item.marca),
                    self._upper(item.unidade),
                    item.quantidade,
                    item.quantidade_empenhada,
                    item.saldo_quantidade,
                    self._fmt_moeda(item.valor_unitario),
                    self._fmt_moeda(item.valor_decreto),
                ])

        elif tipo == "empenhos":
            writer.writerow([
                "NÚMERO DO EMPENHO",
                "NÚMERO DA ATA",
                "FORNECEDOR",
                "OBJETO",
                "PROCESSO",
                "DATA EMISSÃO",
                "VALOR EMPENHADO (R$)",
                "VALOR UTILIZADO (R$)",
                "SALDO DO EMPENHO (R$)",
            ])
            qs = Empenho.objects.com_totais().select_related("ata", "ata__setor").order_by("-data_emissao", "numero")
            for e in qs:
                writer.writerow([
                    self._upper(e.numero),
                    self._upper(e.ata.numero),
                    self._upper(e.ata.fornecedor),
                    self._upper(e.ata.objeto),
                    self._upper(e.processo),
                    e.data_emissao.strftime("%d/%m/%Y") if e.data_emissao else "",
                    self._fmt_moeda(e.valor_empenhado),
                    self._fmt_moeda(e.valor_utilizado),
                    self._fmt_moeda(e.saldo),
                ])

        elif tipo == "itens_empenho":
            writer.writerow([
                "NÚMERO DO EMPENHO",
                "NÚMERO DA ATA",
                "FORNECEDOR",
                "CÓDIGO",
                "PRODUTO",
                "UNIDADE",
                "QUANTIDADE EMPENHADA",
                "QUANTIDADE UTILIZADA",
                "SALDO QUANTIDADE",
                "VALOR UNITÁRIO (R$)",
                "VALOR EMPENHADO (R$)",
                "SALDO VALOR (R$)",
            ])
            qs = (
                ItemEmpenho.objects.select_related("empenho", "empenho__ata", "item_ata")
                .order_by("empenho__numero", "id")
            )
            for item in qs:
                writer.writerow([
                    self._upper(item.empenho.numero),
                    self._upper(item.empenho.ata.numero),
                    self._upper(item.empenho.ata.fornecedor),
                    self._upper(item.item_ata.codigo),
                    self._upper(item.item_ata.produto),
                    self._upper(item.item_ata.unidade),
                    item.quantidade_empenhada,
                    item.quantidade_utilizada,
                    item.saldo_quantidade,
                    self._fmt_moeda(item.valor_unitario),
                    self._fmt_moeda(item.valor_empenhado),
                    self._fmt_moeda(item.saldo_valor),
                ])

        elif tipo == "utilizacoes":
            writer.writerow([
                "ID UTILIZAÇÃO",
                "NÚMERO DO EMPENHO",
                "NÚMERO DA ATA",
                "FORNECEDOR",
                "DATA UTILIZAÇÃO",
                "NOTA FISCAL",
                "DATA NOTA FISCAL",
                "PROCESSO",
                "NOTA DE LIQUIDAÇÃO",
                "SITUAÇÃO",
                "VALOR UTILIZADO (R$)",
            ])
            qs = (
                Utilizacao.objects.select_related("empenho", "empenho__ata", "empenho__ata__setor")
                .annotate(total_utilizado=Coalesce(Sum("itens__valor_utilizado"), ZERO))
                .order_by("-data_utilizacao", "-id")
            )
            for u in qs:
                writer.writerow([
                    u.id,
                    self._upper(u.empenho.numero),
                    self._upper(u.empenho.ata.numero),
                    self._upper(u.empenho.ata.fornecedor),
                    u.data_utilizacao.strftime("%d/%m/%Y") if u.data_utilizacao else "",
                    self._upper(u.nota_fiscal),
                    u.data_nota_fiscal.strftime("%d/%m/%Y") if u.data_nota_fiscal else "",
                    self._upper(u.processo),
                    self._upper(u.nota_liquidacao),
                    self._upper(u.situacao),
                    self._fmt_moeda(u.total_utilizado),
                ])

        elif tipo == "itens_utilizacao":
            writer.writerow([
                "ID UTILIZAÇÃO",
                "NOTA FISCAL",
                "PROCESSO",
                "NOTA DE LIQUIDAÇÃO",
                "SITUAÇÃO",
                "NÚMERO DO EMPENHO",
                "NÚMERO DA ATA",
                "CÓDIGO",
                "PRODUTO",
                "UNIDADE",
                "QUANTIDADE UTILIZADA",
                "VALOR UNITÁRIO (R$)",
                "VALOR UTILIZADO (R$)",
            ])
            qs = (
                ItemUtilizacao.objects.select_related(
                    "utilizacao", "utilizacao__empenho", "utilizacao__empenho__ata",
                    "item_empenho", "item_empenho__item_ata"
                )
                .order_by("-utilizacao__data_utilizacao", "id")
            )
            for item in qs:
                writer.writerow([
                    item.utilizacao.id,
                    self._upper(item.utilizacao.nota_fiscal),
                    self._upper(item.utilizacao.processo),
                    self._upper(item.utilizacao.nota_liquidacao),
                    self._upper(item.utilizacao.situacao),
                    self._upper(item.utilizacao.empenho.numero),
                    self._upper(item.utilizacao.empenho.ata.numero),
                    self._upper(item.item_empenho.item_ata.codigo),
                    self._upper(item.item_empenho.item_ata.produto),
                    self._upper(item.item_empenho.item_ata.unidade),
                    item.quantidade_utilizada,
                    self._fmt_moeda(item.valor_unitario),
                    self._fmt_moeda(item.valor_utilizado),
                ])

        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["contagens"] = {
            "atas": Ata.objects.count(),
            "itens_ata": ItemAta.objects.count(),
            "empenhos": Empenho.objects.count(),
            "itens_empenho": ItemEmpenho.objects.count(),
            "utilizacoes": Utilizacao.objects.count(),
            "itens_utilizacao": ItemUtilizacao.objects.count(),
        }
        return context