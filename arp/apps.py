import os
from django.apps import AppConfig
from django.db.utils import OperationalError, ProgrammingError


class CadastrosConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "cadastros"

    def ready(self):
        # Evita rodar em comandos de gestão fora do servidor/migrate
        if os.environ.get("RUN_MAIN") == "false":
            return

        email = os.getenv("EMAIL_ADMIN")
        senha = os.getenv("SENHA_ADMIN")
        if not email or not senha:
            return

        try:
            from django.contrib.auth import get_user_model

            Usuario = get_user_model()
            username_field = Usuario.USERNAME_FIELD

            lookup = {username_field: email}
            if Usuario.objects.filter(**lookup).exists():
                return

            extra_fields = {"email": email} if username_field != "email" else {}
            Usuario.objects.create_superuser(**lookup, password=senha, **extra_fields)
            print("Superusuário criado com sucesso via apps.py!")
        except (OperationalError, ProgrammingError):
            # Tabelas ainda não existem antes do migrate
            pass