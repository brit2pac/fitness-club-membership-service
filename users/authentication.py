from rest_framework_simplejwt.authentication import JWTAuthentication


class AuthorizeHeaderJWTAuthentication(JWTAuthentication):
    """JWT-аутентификация по заголовку ``Authorize: Bearer <token>``.

    Имя заголовка задаётся в ``SIMPLE_JWT["AUTH_HEADER_NAME"]``. Отдельный класс
    нужен, чтобы Swagger показывал заголовок ``Authorize``, а не ``Authorization``.
    """
