from io import BytesIO
import os
import re
import tempfile
import unittest
import uuid

from app import create_app
from app.extensions import db
from app.models.order import Order, RefundRequest
from app.models.payment import StoreSettings
from app.models.product import Product
from app.models.user import User


class PaymentFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app('testing')
        static_folder = os.path.join(self.temp_dir.name, 'static')
        self.app.static_folder = static_folder
        self.app.config.update(
            TESTING=True,
            WTF_CSRF_ENABLED=False,
            UPLOAD_FOLDER=os.path.join(static_folder, 'images', 'uploads'),
            PAYMENT_PROOF_FOLDER=os.path.join(self.temp_dir.name, 'payment-proofs'),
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

    def _create_order(self, payment_method, payment_status):
        order = Order(
            guest_token='guest-token',
            total_amount=25000,
            status=Order.STATUS_PENDING,
            payment_method=payment_method,
            payment_status=payment_status,
            full_name='Pembeli',
            phone='08123456789',
        )
        db.session.add(order)
        db.session.commit()
        return order.id

    def _create_staff(self, role):
        staff = User(
            username=f'{role}-user',
            email=f'{role}@example.test',
            role=role,
        )
        staff.set_password('valid-password')
        db.session.add(staff)
        db.session.commit()
        return staff.id

    def _authenticate(self, user_id):
        with self.client.session_transaction() as session:
            session['_user_id'] = str(user_id)
            session['_fresh'] = True

    def _set_guest_order_access(self):
        with self.client.session_transaction() as session:
            session['guest_token'] = 'guest-token'

    def _submit_checkout(self, payment_method):
        with self.app.app_context():
            product = Product(
                name='Produk Uji',
                price=25000,
                stock=5,
                is_active=True,
            )
            db.session.add(product)
            db.session.commit()
            product_id = product.id

        with open(os.path.join(self.app.config['UPLOAD_FOLDER'], 'qris.png'), 'wb') as image:
            image.write(b'\x89PNG\r\n\x1a\nqris-image')
        with self.client.session_transaction() as session:
            session['cart'] = {
                str(product_id): {
                    'product_id': product_id,
                    'name': 'Produk Uji',
                    'price': 25000,
                    'quantity': 1,
                }
            }

        data = {
            'checkout_token': str(uuid.uuid4()),
            'full_name': 'Pembeli Uji',
            'fulfillment_method': 'pickup',
            'address': '',
            'phone': '08123456789',
            'payment_method': payment_method,
        }
        if payment_method == Order.PAYMENT_QRIS:
            data['payment_proof'] = (
                BytesIO(b'\x89PNG\r\n\x1a\npayment-proof'),
                'proof.png',
            )
        return self.client.post(
            '/orders/checkout',
            data=data,
            content_type='multipart/form-data',
        )

    def test_cashier_rejection_cancels_cod_without_refund(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_COD, Order.PAYMENT_UNPAID)
            cashier_id = self._create_staff(User.ROLE_CASHIER)
        self._authenticate(cashier_id)

        response = self.client.post(
            f'/admin/orders/{order_id}/payment',
            data={'action': 'reject'},
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_CANCELLED)
            self.assertEqual(order.payment_status, Order.PAYMENT_REJECTED)
            self.assertIsNone(order.refund_request)

    def test_cashier_rejection_cancels_qris_without_refund(self):
        with self.app.app_context():
            order_id = self._create_order(
                Order.PAYMENT_QRIS,
                Order.PAYMENT_PENDING_VERIFICATION,
            )
            cashier_id = self._create_staff(User.ROLE_CASHIER)
        self._authenticate(cashier_id)

        response = self.client.post(
            f'/admin/orders/{order_id}/payment',
            data={'action': 'reject'},
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_CANCELLED)
            self.assertEqual(order.payment_status, Order.PAYMENT_REJECTED)
            self.assertIsNone(order.refund_request)

    def test_cashier_cannot_bypass_verified_qris_refund_flow(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_QRIS, Order.PAYMENT_PAID)
            cashier_id = self._create_staff(User.ROLE_CASHIER)
        self._authenticate(cashier_id)

        response = self.client.post(
            f'/admin/orders/{order_id}/status',
            data={'status': Order.STATUS_CANCELLED},
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_PENDING)
            self.assertIsNone(order.refund_request)

    def test_buyer_can_cancel_pending_cod_directly(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_COD, Order.PAYMENT_PAID)
            db.session.get(Order, order_id).status = Order.STATUS_PAID
            db.session.commit()
        self._set_guest_order_access()

        response = self.client.post(f'/orders/{order_id}/cancel')

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_CANCELLED)
            self.assertEqual(order.payment_status, Order.PAYMENT_CANCELLED)
            self.assertIsNone(order.refund_request)

    def test_buyer_cannot_cancel_an_order_after_shipment(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_COD, Order.PAYMENT_UNPAID)
            db.session.get(Order, order_id).status = Order.STATUS_SHIPPED
            db.session.commit()
        self._set_guest_order_access()

        response = self.client.post(f'/orders/{order_id}/cancel')

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(
                db.session.get(Order, order_id).status,
                Order.STATUS_SHIPPED,
            )

    def test_verified_qris_cancellation_requires_and_saves_refund_details(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_QRIS, Order.PAYMENT_PAID)
        self._set_guest_order_access()

        missing_data = self.client.post(f'/orders/{order_id}/cancel')
        self.assertEqual(missing_data.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_PENDING)
            self.assertIsNone(order.refund_request)

        response = self.client.post(
            f'/orders/{order_id}/cancel',
            data={
                'account_holder': 'Nama Pembeli',
                'provider': 'DANA',
                'account_number': '08123456789',
                'reason': 'Pesanan tidak jadi dibutuhkan',
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_REFUND_PENDING)
            self.assertEqual(order.payment_status, Order.PAYMENT_REFUND_PENDING)
            self.assertEqual(order.refund_request.provider, 'DANA')
            self.assertEqual(
                order.refund_request.status,
                RefundRequest.STATUS_PENDING,
            )

    def test_pending_verification_qris_cancellation_requires_refund_details(self):
        with self.app.app_context():
            order_id = self._create_order(
                Order.PAYMENT_QRIS,
                Order.PAYMENT_PENDING_VERIFICATION,
            )
        self._set_guest_order_access()

        confirmation = self.client.get(f'/orders/confirmation/{order_id}')
        self.assertIn(b'Batalkan pesanan', confirmation.data)
        self.assertNotIn(b'name="account_holder"', confirmation.data)

        refund_page = self.client.get(f'/orders/{order_id}/refund')
        self.assertEqual(refund_page.status_code, 200)
        self.assertIn(b'Nama pemilik rekening/e-wallet', refund_page.data)
        missing_data = self.client.post(f'/orders/{order_id}/refund', data={})
        self.assertEqual(missing_data.status_code, 200)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_PENDING)
            self.assertEqual(order.payment_status, Order.PAYMENT_PENDING_VERIFICATION)
            self.assertIsNone(order.refund_request)

        response = self.client.post(
            f'/orders/{order_id}/refund',
            data={
                'account_holder': 'Nama Pembeli',
                'provider': 'OVO',
                'account_number': '08123456789',
                'reason': 'Membatalkan pesanan',
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_REFUND_PENDING)
            self.assertEqual(order.payment_status, Order.PAYMENT_REFUND_PENDING)
            self.assertEqual(order.refund_request.provider, 'OVO')
        history_response = self.client.get('/orders/history')
        self.assertIn('Menunggu Refund'.encode(), history_response.data)

    def test_cashier_can_finish_manual_refund(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_QRIS, Order.PAYMENT_PAID)
            db.session.add(RefundRequest(
                order_id=order_id,
                account_holder='Nama Pembeli',
                provider='BCA',
                account_number='12345678',
                reason='Pesanan dibatalkan',
            ))
            order = db.session.get(Order, order_id)
            order.status = Order.STATUS_REFUND_PENDING
            order.payment_status = Order.PAYMENT_REFUND_PENDING
            cashier_id = self._create_staff(User.ROLE_CASHIER)
            db.session.commit()
        self._authenticate(cashier_id)

        response = self.client.post(f'/admin/orders/{order_id}/refund')

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = db.session.get(Order, order_id)
            self.assertEqual(order.status, Order.STATUS_CANCELLED)
            self.assertEqual(order.payment_status, Order.PAYMENT_REFUNDED)
            self.assertEqual(
                order.refund_request.status,
                RefundRequest.STATUS_COMPLETED,
            )
        self._set_guest_order_access()
        history_response = self.client.get('/orders/history')
        self.assertIn('Sudah Direfund'.encode(), history_response.data)

    def test_manager_upload_updates_the_active_qris_url(self):
        with self.app.app_context():
            manager_id = self._create_staff(User.ROLE_MANAGER)
        self._authenticate(manager_id)

        settings_page = self.client.get('/admin/payment-settings')
        self.assertEqual(settings_page.status_code, 200)
        response = self.client.post(
            '/admin/payment-settings',
            data={'qris_image': (BytesIO(b'\x89PNG\r\n\x1a\nimage-data'), 'qris.png')},
            content_type='multipart/form-data',
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            settings = db.session.get(StoreSettings, 1)
            filename = settings.qris_image_filename
            self.assertTrue(filename.startswith('qris-'))
        image_response = self.client.get('/orders/qris-image')
        self.assertEqual(image_response.status_code, 200)
        self.assertIn(filename, image_response.json['qris_image_url'])
        self.assertEqual(image_response.headers['Cache-Control'], 'no-store')
        stored_image = self.client.get(image_response.json['qris_image_url'])
        self.assertEqual(stored_image.data, b'\x89PNG\r\n\x1a\nimage-data')
        stored_image.close()
        with self.client.session_transaction() as session:
            session['cart'] = {
                '1': {'product_id': 1, 'name': 'Produk', 'price': '25000', 'quantity': 1}
            }
        checkout_page = self.client.get('/orders/checkout')
        self.assertEqual(checkout_page.status_code, 200)
        self.assertIn(b'/orders/qris-image', checkout_page.data)

    def test_confirmation_and_cashier_queue_render_refund_details(self):
        with self.app.app_context():
            order_id = self._create_order(Order.PAYMENT_QRIS, Order.PAYMENT_REFUND_PENDING)
            order = db.session.get(Order, order_id)
            order.status = Order.STATUS_REFUND_PENDING
            db.session.add(RefundRequest(
                order_id=order_id,
                account_holder='Nama Pembeli',
                provider='DANA',
                account_number='08123456789',
                reason='Tidak jadi membeli',
            ))
            cashier_id = self._create_staff(User.ROLE_CASHIER)
            db.session.commit()
        self._set_guest_order_access()

        confirmation = self.client.get(f'/orders/confirmation/{order_id}')
        self.assertEqual(confirmation.status_code, 200)
        self.assertIn(b'Nama Pembeli', confirmation.data)
        self.assertIn('Menunggu Refund'.encode(), confirmation.data)
        self._authenticate(cashier_id)
        cashier_queue = self.client.get('/admin/orders')
        self.assertEqual(cashier_queue.status_code, 200)
        self.assertIn(b'Tandai transfer refund selesai', cashier_queue.data)

    def test_checkout_persists_and_lists_both_qris_and_cod_orders(self):
        cod_response = self._submit_checkout(Order.PAYMENT_COD)
        self.assertEqual(cod_response.status_code, 302)
        qris_response = self._submit_checkout(Order.PAYMENT_QRIS)
        self.assertEqual(qris_response.status_code, 302)

        with self.app.app_context():
            orders = Order.query.order_by(Order.id.asc()).all()
            self.assertEqual(len(orders), 2)
            self.assertEqual(
                [order.payment_method for order in orders],
                [Order.PAYMENT_COD, Order.PAYMENT_QRIS],
            )
            self.assertTrue(all(order.guest_token for order in orders))
            self.assertEqual(orders[0].guest_token, orders[1].guest_token)
            self.assertEqual(
                [event.status for order in orders for event in order.status_history],
                [Order.STATUS_PENDING, Order.STATUS_PENDING],
            )
            self.assertTrue(all(order.items for order in orders))

        history_response = self.client.get('/orders/history')
        self.assertEqual(history_response.status_code, 200)
        self.assertIn(b'COD', history_response.data)
        self.assertIn(b'QRIS', history_response.data)
        self.assertIn(b'Produk Uji', history_response.data)

    def test_authenticated_checkout_qris_is_owned_and_listed_for_user(self):
        with self.app.app_context():
            cashier_id = self._create_staff(User.ROLE_CASHIER)
        self._authenticate(cashier_id)

        response = self._submit_checkout(Order.PAYMENT_QRIS)

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            order = Order.query.one()
            self.assertEqual(order.user_id, cashier_id)
            self.assertIsNone(order.guest_token)
            self.assertEqual(order.payment_method, Order.PAYMENT_QRIS)
        history_response = self.client.get('/orders/history')
        self.assertEqual(history_response.status_code, 200)
        self.assertIn(b'QRIS', history_response.data)
        self.assertIn(b'Produk Uji', history_response.data)

    def test_buy_now_checkout_can_change_quantity_and_add_another_product(self):
        with self.app.app_context():
            direct_product = Product(
                name='Produk Langsung',
                price=30000,
                stock=4,
                is_active=True,
            )
            cart_product = Product(
                name='Produk Keranjang',
                price=12000,
                stock=3,
                is_active=True,
            )
            db.session.add_all([direct_product, cart_product])
            db.session.commit()
            direct_product_id = direct_product.id
            cart_product_id = cart_product.id

        with self.client.session_transaction() as session:
            session['cart'] = {
                str(cart_product_id): {
                    'product_id': cart_product_id,
                    'name': 'Produk Keranjang',
                    'price': 12000,
                    'quantity': 1,
                }
            }

        response = self.client.post(
            f'/orders/buy-now/{direct_product_id}',
            data={'quantity': '2'},
            headers={'X-Requested-With': 'XMLHttpRequest'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['success'])
        self.assertEqual(response.json['checkout_url'], '/orders/checkout?direct=1')

        checkout_page = self.client.get(response.json['checkout_url'])
        self.assertIn(b'Produk Langsung', checkout_page.data)
        self.assertNotIn(
            f'id="checkout-quantity-{cart_product_id}"'.encode(),
            checkout_page.data,
        )
        self.assertIn(b'Tambah produk lain', checkout_page.data)
        self.assertIn(b'name="quantity"', checkout_page.data)
        self.assertIn(b"fetch(form.getAttribute('action')", checkout_page.data)
        self.assertNotIn(b'fetch(form.action', checkout_page.data)

        quantity_response = self.client.post(
            '/orders/checkout/items?direct=1',
            data={
                'action': 'update',
                'product_id': str(direct_product_id),
                'quantity': '3',
            },
            headers={'X-Requested-With': 'XMLHttpRequest'},
        )
        self.assertEqual(quantity_response.status_code, 200)
        self.assertTrue(quantity_response.json['success'])
        self.assertEqual(quantity_response.json['grand_total'], 'Rp 90.000')

        add_product_response = self.client.post(
            '/orders/checkout/items?direct=1',
            data={
                'action': 'add',
                'product_id': str(cart_product_id),
                'quantity': '2',
            },
            headers={'X-Requested-With': 'XMLHttpRequest'},
        )
        self.assertEqual(add_product_response.status_code, 200)
        self.assertTrue(add_product_response.json['success'])
        self.assertIn('Produk Keranjang', add_product_response.json['items_html'])
        self.assertEqual(add_product_response.json['grand_total'], 'Rp 114.000')

        checkout_page = self.client.get('/orders/checkout?direct=1')
        self.assertIn(b'Produk Langsung', checkout_page.data)
        self.assertIn(b'Produk Keranjang', checkout_page.data)
        token_match = re.search(
            rb'name="checkout_token"[^>]*value="([0-9a-f-]{36})"',
            checkout_page.data,
        )
        self.assertIsNotNone(token_match)

        response = self.client.post('/orders/checkout?direct=1', data={
            'checkout_token': token_match.group(1).decode(),
            'full_name': 'Pembeli',
            'fulfillment_method': 'pickup',
            'phone': '08123456789',
            'payment_method': Order.PAYMENT_COD,
        })
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            order = Order.query.one()
            items_by_product = {item.product_id: item for item in order.items}
            self.assertEqual(len(items_by_product), 2)
            self.assertEqual(items_by_product[direct_product_id].quantity, 3)
            self.assertEqual(items_by_product[cart_product_id].quantity, 2)
            self.assertEqual(order.total_amount, 114000)
        with self.client.session_transaction() as session:
            self.assertIn(str(cart_product_id), session['cart'])
            self.assertNotIn('direct_checkout', session)

    def test_removing_last_direct_checkout_item_returns_to_catalog(self):
        with self.app.app_context():
            product = Product(
                name='Produk dihapus',
                price=10000,
                stock=2,
                is_active=True,
            )
            db.session.add(product)
            db.session.commit()
            product_id = product.id

        with self.client.session_transaction() as session:
            session['direct_checkout'] = {'items': {str(product_id): 1}}
            session['cart'] = {'other': {'quantity': 1, 'price': 5000}}

        response = self.client.post(
            '/orders/checkout/items?direct=1',
            data={
                'action': 'remove',
                'product_id': str(product_id),
            },
            headers={'X-Requested-With': 'XMLHttpRequest'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['redirect_url'], '/')
        with self.client.session_transaction() as session:
            self.assertNotIn('direct_checkout', session)
            self.assertIn('other', session['cart'])

    def test_ajax_add_to_cart_returns_a_toast_message(self):
        with self.app.app_context():
            product = Product(
                name='Produk Toast',
                price=15000,
                stock=2,
                is_active=True,
            )
            db.session.add(product)
            db.session.commit()
            product_id = product.id

        catalog_page = self.client.get('/')
        self.assertIn(b'Details', catalog_page.data)
        self.assertIn(b'Add to Cart', catalog_page.data)
        self.assertIn(b'Beli Sekarang', catalog_page.data)
        self.assertIn(b'id="toast-container"', catalog_page.data)

        response = self.client.post(
            f'/cart/add/{product_id}',
            data={'quantity': '1'},
            headers={'X-Requested-With': 'XMLHttpRequest'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['success'])
        self.assertIn('berhasil ditambahkan', response.json['message'])

    def test_duplicate_checkout_submission_creates_one_order_and_reserves_stock_once(self):
        with self.app.app_context():
            product = Product(
                name='Produk Idempoten',
                price=10000,
                stock=5,
                is_active=True,
            )
            db.session.add(product)
            db.session.commit()
            product_id = product.id

        with self.client.session_transaction() as session:
            session['cart'] = {
                str(product_id): {
                    'product_id': product_id,
                    'name': 'Produk Idempoten',
                    'price': 10000,
                    'quantity': 2,
                }
            }

        checkout_page = self.client.get('/orders/checkout')
        token_match = re.search(
            rb'name="checkout_token"[^>]*value="([0-9a-f-]{36})"',
            checkout_page.data,
        )
        self.assertIsNotNone(token_match)
        with self.client.session_transaction() as session:
            guest_token = session['guest_token']
        checkout_token = token_match.group(1).decode()
        payload = {
            'checkout_token': checkout_token,
            'full_name': 'Pembeli Uji',
            'fulfillment_method': 'pickup',
            'address': '',
            'phone': '08123456789',
            'payment_method': Order.PAYMENT_COD,
        }

        first_response = self.client.post('/orders/checkout', data=payload)
        second_response = self.client.post('/orders/checkout', data=payload)
        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(first_response.location, second_response.location)

        with self.app.app_context():
            self.assertEqual(Order.query.count(), 1)
            order = Order.query.one()
            self.assertEqual(order.checkout_token, checkout_token)
            self.assertEqual(order.guest_token, guest_token)
            product = db.session.get(Product, product_id)
            self.assertEqual(product.stock, 3)

    def test_checkout_stock_reservation_rolls_back_all_items_if_any_item_is_short(self):
        with self.app.app_context():
            available_product = Product(
                name='Stok Cukup',
                price=10000,
                stock=4,
                is_active=True,
            )
            short_product = Product(
                name='Stok Kurang',
                price=20000,
                stock=1,
                is_active=True,
            )
            db.session.add_all([available_product, short_product])
            db.session.commit()
            available_id = available_product.id
            short_id = short_product.id

        with self.client.session_transaction() as session:
            session['cart'] = {
                str(available_id): {
                    'product_id': available_id,
                    'name': 'Stok Cukup',
                    'price': 10000,
                    'quantity': 2,
                },
                str(short_id): {
                    'product_id': short_id,
                    'name': 'Stok Kurang',
                    'price': 20000,
                    'quantity': 2,
                },
            }

        response = self.client.post('/orders/checkout', data={
            'checkout_token': str(uuid.uuid4()),
            'full_name': 'Pembeli Uji',
            'fulfillment_method': 'pickup',
            'address': '',
            'phone': '08123456789',
            'payment_method': Order.PAYMENT_COD,
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/cart/')
        with self.app.app_context():
            self.assertEqual(Order.query.count(), 0)
            self.assertEqual(db.session.get(Product, available_id).stock, 4)
            self.assertEqual(db.session.get(Product, short_id).stock, 1)


if __name__ == '__main__':
    unittest.main()
