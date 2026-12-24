"""Trocar o número no endereço não pode mostrar o pedido de outra pessoa."""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from apps.pedidos.access import url_acompanhar
from apps.pedidos.models import Pedido
from apps.pedidos.notifications import NotificationService
from apps.restaurantes.models import Restaurante


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class AcessoAoPedidoTests(TestCase):
    def setUp(self):
        self.dono = User.objects.create_user(username='dono', password='x')
        self.loja = Restaurante.objects.create(proprietario=self.dono, nome='Loja')
        self.pedido = Pedido.objects.create(
            restaurante=self.loja, cliente_nome='Cliente Fictício', cliente_telefone='11999990000',
            endereco_entrega='Rua Fictícia, 1', status='recebido', pago=False,
            subtotal='10', taxa_entrega='0', imposto='0', total='10',
        )
        self.pagina = f'/pedidos/{self.pedido.id}/acompanhar/'
        self.status = f'/pedidos/{self.pedido.id}/status/'

    def test_estranho_nao_ve_o_pedido(self):
        self.assertEqual(self.client.get(self.pagina).status_code, 404)
        self.assertEqual(self.client.get(self.status).status_code, 404)

    def test_quem_fez_o_pedido_continua_vendo(self):
        session = self.client.session
        session['pedidos_cliente'] = [self.pedido.id]
        session.save()

        self.assertContains(self.client.get(self.pagina), 'Rua Fictícia')
        self.assertEqual(self.client.get(self.status).status_code, 200)

    def test_link_assinado_abre_em_outro_aparelho_e_libera_o_acompanhamento(self):
        self.assertContains(self.client.get(url_acompanhar(self.pedido.id)), 'Rua Fictícia')
        self.assertEqual(self.client.get(self.status).status_code, 200)

    def test_assinatura_de_um_pedido_nao_vale_para_outro(self):
        outra = url_acompanhar(self.pedido.id + 1).split('?')[1]

        self.assertEqual(self.client.get(f'{self.pagina}?{outra}').status_code, 404)

    def test_dono_da_loja_ve(self):
        self.client.force_login(self.dono)

        self.assertEqual(self.client.get(self.pagina).status_code, 200)

    def test_pagina_de_pagamento_nao_entrega_o_link_assinado_a_estranhos(self):
        resposta = self.client.get(f'/pagamentos/{self.pedido.id}/')

        self.assertNotIn('?t=', resposta.context['pedido_url'])
        self.assertEqual(self.client.get(self.pagina).status_code, 404)

    def test_link_salvo_por_quem_comprou_leva_a_assinatura(self):
        session = self.client.session
        session['pedidos_cliente'] = [self.pedido.id]
        session.save()
        link = self.client.get(f'/pagamentos/{self.pedido.id}/').context['pedido_url']

        outro_aparelho = self.client_class()
        outro_aparelho.get(link)

        self.assertEqual(outro_aparelho.get(self.pagina).status_code, 200)

    @override_settings(SITE_URL='https://exemplo.test')
    def test_mensagem_de_whatsapp_leva_o_link_assinado(self):
        self.pedido.status = 'entrega'
        with patch('apps.pedidos.notifications.get_whatsapp_adapter') as adapter:
            NotificationService.status_mudou(self.pedido, 'preparo')

        self.assertIn(f'https://exemplo.test{url_acompanhar(self.pedido.id)}', str(adapter.return_value.send.call_args))
