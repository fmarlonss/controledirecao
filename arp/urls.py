from django.urls import path

from . import views

app_name = "arp"

urlpatterns = [
    # Painel Geral
    path("", views.PainelGeralView.as_view(), name="painel"),

    # Endpoints JSON para carregamento automático de itens
    path("api/ata/<int:ata_id>/itens/", views.itens_ata_json, name="itens_ata_json"),
    path("api/empenho/<int:empenho_id>/itens/", views.itens_empenho_json, name="itens_empenho_json"),

    # Atas de Registro de Preço
    path("atas/", views.AtaListView.as_view(), name="ata_list"),
    path("atas/nova/", views.AtaCreateView.as_view(), name="ata_create"),
    path("atas/<int:pk>/", views.AtaDetailView.as_view(), name="ata_detail"),
    path("atas/<int:pk>/editar/", views.AtaUpdateView.as_view(), name="ata_update"),
    path("atas/<int:pk>/excluir/", views.AtaDeleteView.as_view(), name="ata_delete"),

    # Empenhos
    path("empenhos/", views.EmpenhoListView.as_view(), name="empenho_list"),
    path("empenhos/novo/", views.EmpenhoCreateView.as_view(), name="empenho_create"),
    path("empenhos/<int:pk>/", views.EmpenhoDetailView.as_view(), name="empenho_detail"),
    path("empenhos/<int:pk>/editar/", views.EmpenhoUpdateView.as_view(), name="empenho_update"),
    path("empenhos/<int:pk>/excluir/", views.EmpenhoDeleteView.as_view(), name="empenho_delete"),

    # Utilizações
    path("utilizacoes/", views.UtilizacaoListView.as_view(), name="utilizacao_list"),
    path("utilizacoes/nova/", views.UtilizacaoCreateView.as_view(), name="utilizacao_create"),
    path("utilizacoes/<int:pk>/", views.UtilizacaoDetailView.as_view(), name="utilizacao_detail"),
    path("utilizacoes/<int:pk>/editar/", views.UtilizacaoUpdateView.as_view(), name="utilizacao_update"),
    path("utilizacoes/<int:pk>/excluir/", views.UtilizacaoDeleteView.as_view(), name="utilizacao_delete"),

    # Setores
    path("setores/", views.SetorListView.as_view(), name="setor_list"),
    path("setores/novo/", views.SetorCreateView.as_view(), name="setor_create"),
    path("setores/<int:pk>/editar/", views.SetorUpdateView.as_view(), name="setor_update"),
    path("setores/<int:pk>/excluir/", views.SetorDeleteView.as_view(), name="setor_delete"),

    # Usuários
    path("usuarios/", views.UsuarioListView.as_view(), name="usuario_list"),
    path("usuarios/novo/", views.UsuarioCreateView.as_view(), name="usuario_create"),
    path("usuarios/<int:pk>/editar/", views.UsuarioUpdateView.as_view(), name="usuario_update"),
    path("usuarios/<int:pk>/excluir/", views.UsuarioDeleteView.as_view(), name="usuario_delete"),

    # Rotas auxiliares de itens (caso ainda sejam acessadas diretamente)
    path("itens-ata/", views.ItemAtaListView.as_view(), name="item_ata_list"),
    path("itens-ata/novo/", views.ItemAtaCreateView.as_view(), name="item_ata_create"),
    path("itens-ata/<int:pk>/", views.ItemAtaDetailView.as_view(), name="item_ata_detail"),
    path("itens-ata/<int:pk>/editar/", views.ItemAtaUpdateView.as_view(), name="item_ata_update"),
    path("itens-ata/<int:pk>/excluir/", views.ItemAtaDeleteView.as_view(), name="item_ata_delete"),

    path("itens-empenho/", views.ItemEmpenhoListView.as_view(), name="item_empenho_list"),
    path("itens-empenho/novo/", views.ItemEmpenhoCreateView.as_view(), name="item_empenho_create"),
    path("itens-empenho/<int:pk>/", views.ItemEmpenhoDetailView.as_view(), name="item_empenho_detail"),
    path("itens-empenho/<int:pk>/editar/", views.ItemEmpenhoUpdateView.as_view(), name="item_empenho_update"),
    path("itens-empenho/<int:pk>/excluir/", views.ItemEmpenhoDeleteView.as_view(), name="item_empenho_delete"),

    path("itens-utilizacao/", views.ItemUtilizacaoListView.as_view(), name="item_utilizacao_list"),
    path("itens-utilizacao/novo/", views.ItemUtilizacaoCreateView.as_view(), name="item_utilizacao_create"),
    path("itens-utilizacao/<int:pk>/", views.ItemUtilizacaoDetailView.as_view(), name="item_utilizacao_detail"),
    path("itens-utilizacao/<int:pk>/editar/", views.ItemUtilizacaoUpdateView.as_view(), name="item_utilizacao_update"),
    path("itens-utilizacao/<int:pk>/excluir/", views.ItemUtilizacaoDeleteView.as_view(), name="item_utilizacao_delete"),
    path("relatorios/csv/", views.RelatorioCsvView.as_view(), name="relatorio_csv"),
]
