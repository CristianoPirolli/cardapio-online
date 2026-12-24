"""
Quem pode ver a página de um pedido.

O número do pedido é sequencial, então ele sozinho não basta. Entra quem fez o
pedido (sessão), quem recebeu o link assinado ou o dono do estabelecimento.
"""
from django.core import signing
from django.http import Http404
from django.utils.crypto import constant_time_compare

from apps.core.permissions import eh_dono

PARAMETRO = 't'


def _assinatura(pedido_id) -> str:
    return signing.Signer(salt='acesso-ao-pedido').signature(str(pedido_id))


def url_acompanhar(pedido_id) -> str:
    return f'/pedidos/{pedido_id}/acompanhar/?{PARAMETRO}={_assinatura(pedido_id)}'


def com_assinatura(url: str, pedido_id) -> str:
    return f'{url}?{PARAMETRO}={_assinatura(pedido_id)}'


def pode_ver_pedido(request, pedido) -> bool:
    pedidos_cliente = request.session.get('pedidos_cliente', [])
    if pedido.id in pedidos_cliente:
        return True
    if constant_time_compare(request.GET.get(PARAMETRO, ''), _assinatura(pedido.id)):
        # Guarda na sessão para a consulta de status e o envio do comprovante
        request.session['pedidos_cliente'] = [*pedidos_cliente, pedido.id]
        return True
    return eh_dono(request.user, pedido.restaurante)


def exigir_acesso(request, pedido) -> None:
    if not pode_ver_pedido(request, pedido):
        raise Http404('Pedido não encontrado')
