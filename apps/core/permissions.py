"""Regras de acesso da API: cada conta só mexe no que é do próprio estabelecimento."""
from rest_framework import permissions, serializers
from rest_framework.exceptions import PermissionDenied


def eh_dono(user, restaurante) -> bool:
    """O proprietário do estabelecimento ou o administrador master."""
    return bool(user and user.is_authenticated and (
        user.is_superuser or restaurante.proprietario_id == user.id
    ))


def apenas_do_usuario(queryset, user, caminho='restaurante'):
    """Restringe um queryset aos estabelecimentos do usuário."""
    if user.is_superuser:
        return queryset
    return queryset.filter(**{f'{caminho}__proprietario': user})


class DonoDoEstabelecimento(permissions.IsAuthenticated):
    """Leitura e escrita só para o dono. Vale para o estabelecimento ou objetos dele."""

    def has_object_permission(self, request, view, obj):
        return eh_dono(request.user, getattr(obj, 'restaurante', obj))


class DonoEscreveTodosLeem(permissions.IsAuthenticatedOrReadOnly):
    """Cardápio: público para leitura, alterado apenas pelo dono."""

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or eh_dono(request.user, obj.restaurante)


class GravaSoNoProprioEstabelecimento:
    """Impede criar em loja alheia ou mover um registro para ela."""

    def perform_create(self, serializer):
        self._validar_destino(serializer)
        serializer.save()

    def perform_update(self, serializer):
        self._validar_destino(serializer)
        serializer.save()

    def _validar_destino(self, serializer):
        dados, atual = serializer.validated_data, serializer.instance
        restaurante = dados.get('restaurante') or atual.restaurante
        if not eh_dono(self.request.user, restaurante):
            raise PermissionDenied('Este estabelecimento não é seu.')
        categoria = dados.get('categoria') or getattr(atual, 'categoria', None)
        if categoria and categoria.restaurante_id != restaurante.id:
            raise serializers.ValidationError({'categoria': 'A categoria é de outro estabelecimento.'})
