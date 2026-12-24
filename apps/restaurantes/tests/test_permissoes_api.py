"""A API só deixa cada conta ver e alterar o que é do próprio estabelecimento."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from apps.pagamentos.models import Pagamento
from apps.pedidos.models import Pedido
from apps.produtos.models import Categoria, Produto
from apps.restaurantes.models import Restaurante


def nova_loja(nome):
    dono = User.objects.create_user(username=nome, password='Senha-forte-123')
    loja = Restaurante.objects.create(proprietario=dono, nome=nome, subdominio=nome)
    categoria = Categoria.objects.create(restaurante=loja, nome='Pães')
    produto = Produto.objects.create(restaurante=loja, categoria=categoria, nome='Pão', preco='10.00')
    pedido = Pedido.objects.create(
        restaurante=loja, cliente_nome='Cliente Fictício', cliente_telefone='11999990000',
        endereco_entrega='Rua Fictícia, 1', status='recebido', pago=True,
        subtotal='10', taxa_entrega='0', imposto='0', total='10',
    )
    pagamento = Pagamento.objects.create(pedido=pedido, gateway='pix_manual', valor='10')
    return dono, loja, categoria, produto, pedido, pagamento


def cliente_api(usuario=None):
    client = APIClient()
    if usuario:
        client.force_authenticate(usuario)
    return client


class Base(TestCase):
    def setUp(self):
        (self.dono, self.loja, self.categoria, self.produto,
         self.pedido, self.pagamento) = nova_loja('loja-a')
        (self.rival, self.loja_rival, self.categoria_rival, self.produto_rival,
         self.pedido_rival, self.pagamento_rival) = nova_loja('loja-b')
        self.anonimo = cliente_api()
        self.como_dono = cliente_api(self.dono)


class PedidosApiTests(Base):
    def test_sem_login_nao_ve_nem_altera_pedidos(self):
        url = f'/api/pedidos/{self.pedido.id}/'
        respostas = [
            self.anonimo.get('/api/pedidos/'),
            self.anonimo.get(url),
            self.anonimo.patch(url, {'cliente_nome': 'x'}, format='json'),
            self.anonimo.patch(url + 'status/', {'status': 'preparo'}, format='json'),
            self.anonimo.delete(url),
        ]

        self.assertEqual([r.status_code for r in respostas], [401] * 5)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, 'recebido')

    def test_dono_ve_so_os_proprios_pedidos(self):
        dados = self.como_dono.get('/api/pedidos/').json()

        self.assertEqual([p['id'] for p in dados['results']], [self.pedido.id])

    def test_dono_nao_alcanca_pedido_de_outra_loja(self):
        url = f'/api/pedidos/{self.pedido_rival.id}/'

        self.assertEqual(self.como_dono.get(url).status_code, 404)
        self.assertEqual(self.como_dono.delete(url).status_code, 404)
        self.assertTrue(Pedido.objects.filter(id=self.pedido_rival.id).exists())

    def test_dono_muda_status_do_proprio_pedido(self):
        resposta = self.como_dono.patch(
            f'/api/pedidos/{self.pedido.id}/status/', {'status': 'preparo'}, format='json')

        self.assertEqual(resposta.status_code, 200)

    def test_dono_nao_move_pedido_para_outra_loja(self):
        resposta = self.como_dono.patch(
            f'/api/pedidos/{self.pedido.id}/', {'restaurante': self.loja_rival.id}, format='json')

        self.assertEqual(resposta.status_code, 403)


class FaturamentoEPagamentosApiTests(Base):
    def test_faturamento_so_para_o_dono(self):
        url = f'/api/restaurantes/{self.loja.id}/metricas/'

        self.assertEqual(self.anonimo.get(url).status_code, 401)
        self.assertEqual(cliente_api(self.rival).get(url).status_code, 403)
        self.assertEqual(self.como_dono.get(url).status_code, 200)

    def test_pagamentos_so_para_o_dono(self):
        self.assertEqual(self.anonimo.get('/api/pagamentos/').status_code, 401)
        dados = self.como_dono.get('/api/pagamentos/').json()
        self.assertEqual([p['id'] for p in dados['results']], [self.pagamento.id])
        self.assertEqual(
            self.como_dono.get(f'/api/pagamentos/{self.pagamento_rival.id}/').status_code, 404)


class CardapioApiTests(Base):
    def test_outra_conta_nao_altera_nem_apaga_produto_ou_categoria(self):
        rival = cliente_api(self.rival)
        produto = f'/api/produtos/{self.produto.id}/'
        categoria = f'/api/produtos/categorias/{self.categoria.id}/'
        respostas = [
            rival.patch(produto, {'preco': '0.01'}, format='json'),
            rival.delete(produto),
            rival.patch(categoria, {'nome': 'x'}, format='json'),
            rival.delete(categoria),
        ]

        self.assertEqual([r.status_code for r in respostas], [403] * 4)
        self.produto.refresh_from_db()
        self.assertEqual(str(self.produto.preco), '10.00')

    def test_nao_cria_em_loja_alheia(self):
        rival = cliente_api(self.rival)

        produto = rival.post('/api/produtos/', {
            'restaurante': self.loja.id, 'categoria': self.categoria.id, 'nome': 'Intruso', 'preco': '1.00',
        }, format='json')
        categoria = rival.post('/api/produtos/categorias/', {
            'restaurante': self.loja.id, 'nome': 'Intrusa',
        }, format='json')

        self.assertEqual([produto.status_code, categoria.status_code], [403, 403])

    def test_dono_nao_empurra_produto_para_outra_loja(self):
        url = f'/api/produtos/{self.produto.id}/'

        mover = self.como_dono.patch(url, {'restaurante': self.loja_rival.id}, format='json')
        categoria_alheia = self.como_dono.patch(url, {'categoria': self.categoria_rival.id}, format='json')

        self.assertEqual([mover.status_code, categoria_alheia.status_code], [403, 400])

    def test_dono_continua_editando_o_proprio_cardapio(self):
        resposta = self.como_dono.patch(f'/api/produtos/{self.produto.id}/', {'preco': '12.00'}, format='json')

        self.assertEqual(resposta.status_code, 200)

    def test_cardapio_continua_publico_para_leitura(self):
        self.assertEqual(self.anonimo.get('/api/produtos/').status_code, 200)
