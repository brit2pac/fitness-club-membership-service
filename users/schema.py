from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.openapi import AutoSchema


class AuthorizeHeaderScheme(OpenApiAuthenticationExtension):
    target_class = "users.authentication.AuthorizeHeaderJWTAuthentication"
    name = "authorizeJwt"

    def get_security_definition(self, auto_schema: AutoSchema) -> dict[str, str]:
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorize",
            "description": "Введите: Bearer <access-токен>",
        }
