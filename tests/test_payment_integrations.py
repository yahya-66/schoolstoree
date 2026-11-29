import json
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from app import create_app
from app.extensions import db
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User
from app.services.whatsapp import WhatsAppDeliveryError, send_whatsapp_receipt


class WhatsAppReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app('testing')
        self.app.config.update(
            TESTING=True,
            WTF_CSRF_ENABLED=False,
            UPLOAD_FOLDER=os.path.join(self.temp_dir.name, 'uploads'),
            PAYMENT_PROOF_FOLDER=os.path.join(self.temp_dir.name, 'proofs'),
            FONNTE_TOKEN='fonnte-test-token',
        )
        os.makedirs(self.app.config['UPLOAD_FOLDER'])
        os.makedirs(self.app.config['PAYMENT_PROOF_FOLDER'])
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        self.temp_dir.cleanup()

    def _create_order(self, paid=False):
        product = Product(
            name='Buku Tulis',
            price=25000,
            stock=1,
            is_active=True,
        )
        cashier = User(
            username='cashier',
            email='cashier@example.test',
            role=User.ROLE_CASHIER,
        )
        cashier.set_password('valid-password')
        db.session.add_all([product, cashier])
        db.session.flush()
        order = Order(
            guest_token='guest-token',
            total_amount=50000,
            status=Order.STATUS_PENDING,
            payment_method=Order.PAYMENT_QRIS,
            payment_status=(
                Order.PAYMENT_PAID if paid else Order.PAYMENT_PENDING_VERIFICATION
            ),
            full_name='Pembeli',
            phone='08123456789',
        )
        db.session.add(order)
        db.session.flush()
        db.session.add(OrderItem(
            order_id=order.id,
            product_id=product.id,
            quantity=2,
            price=25000,
        ))
        db.session.commit()
        return order.id, cashier.id

    def _authenticate(self, user_id):
        with self.client.session_transaction() as session:
            session['_user_id'] = str(user_id)
            session['_fresh'] = True

    def test_receipt_contains_order_items_total_and_paid_status(self):
        with self.app.app_context():
            order_id, _ = self._create_order(paid=True)

            class FakeResponse:
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self):
                    return json.dumps({'status': True}).encode('utf-8')

            with patch(
                'app.services.whatsapp.urlopen',
                return_value=FakeResponse(),
            ) as open_url:
                send_whatsapp_receipt(db.session.get(Order, order_id))

            payload = parse_qs(open_url.call_args.args[0].data.decode('utf-8'))
            message = payload['message'][0]
            self.assertEqual(payload['target'], ['628123456789'])
            self.assertIn(f'#{order_id}', message)
            self.assertIn('Buku Tulis x 2', message)
            self.assertIn('Total bayar: Rp 50.000', message)
            self.assertIn('Status: LUNAS', message)

    def test_approving_payment_sends_receipt_and_is_idempotent(self):
        with self.app.app_context():
            order_id, cashier_id = self._create_order()
        self._authenticate(cashier_id)

        with patch('app.services.whatsapp.send_whatsapp_receipt') as send_receipt:
            response = self.client.post(
                f'/admin/orders/{order_id}/payment',
                data={'action': 'approve'},
            )
            duplicate = self.client.post(
                f'/admin/orders/{order_id}/payment',
                data={'action': 'approve'},
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(duplicate.status_code, 302)
        send_receipt.assert_called_once()
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.payment_status, Order.PAYMENT_PAID)
            self.assertIsNotNone(order.whatsapp_receipt_sent_at)

    def test_failed_send_keeps_order_paid_and_can_be_retried(self):
        with self.app.app_context():
            order_id, cashier_id = self._create_order()
        self._authenticate(cashier_id)

        with patch(
            'app.services.whatsapp.send_whatsapp_receipt',
            side_effect=[WhatsAppDeliveryError('Provider unavailable'), None],
        ) as send_receipt:
            self.client.post(
                f'/admin/orders/{order_id}/payment',
                data={'action': 'approve'},
            )
            with self.app.app_context():
                order = db.session.get(Order, order_id)
                self.assertEqual(order.payment_status, Order.PAYMENT_PAID)
                self.assertIsNone(order.whatsapp_receipt_sent_at)

            retry = self.client.post(
                f'/admin/orders/{order_id}/payment',
                data={'action': 'send_receipt'},
            )

        self.assertEqual(retry.status_code, 302)
        self.assertEqual(send_receipt.call_count, 2)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertIsNotNone(order.whatsapp_receipt_sent_at)


if __name__ == '__main__':
    unittest.main()
