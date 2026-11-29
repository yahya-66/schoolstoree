import os
import uuid
from decimal import Decimal
from flask import (
    Blueprint, render_template, redirect, url_for,
    flash, session, request, abort, current_app, send_from_directory, jsonify,
)
from flask_login import current_user
from sqlalchemy import or_, update
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename
from app.extensions import db
from app.models.order import Order, OrderItem, OrderStatusHistory
from app.models.order import RefundRequest
from app.models.payment import StoreSettings
from app.models.product import Product
from app.models.user import User
from app.forms import CheckoutForm, RefundForm

orders_bp = Blueprint('orders', __name__, url_prefix='/orders')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_guest_order_ids() -> list[int]:
    """Return the list of order IDs stored in the session for guest users."""
    return session.get('guest_order_ids', [])


def _add_guest_order_id(order_id: int) -> None:
    """Append an order ID to the guest's session list."""
    ids = session.get('guest_order_ids', [])
    if order_id not in ids:
        ids.append(order_id)
    session['guest_order_ids'] = ids
    session.modified = True


def _qris_image_url() -> str | None:
    """Return the currently active QRIS image URL."""
    settings = db.session.get(StoreSettings, 1)
    if (
        settings
        and settings.qris_image_filename
        and os.path.isfile(
            os.path.join(current_app.config['UPLOAD_FOLDER'], settings.qris_image_filename)
        )
    ):
        return url_for(
            'static',
            filename=f'images/uploads/{settings.qris_image_filename}',
        )
    if os.path.isfile(os.path.join(current_app.config['UPLOAD_FOLDER'], 'qris.png')):
        return url_for('static', filename='images/uploads/qris.png')
    return None


def _direct_checkout_quantities(direct_checkout: dict) -> dict[str, int]:
    """Read current multi-item state and support older single-product sessions."""
    items = direct_checkout.get('items')
    if isinstance(items, dict):
        quantities = {}
        for product_id, quantity in items.items():
            try:
                normalized_product_id = str(int(product_id))
            except (TypeError, ValueError):
                continue
            if (
                int(normalized_product_id) > 0
                and isinstance(quantity, int)
                and not isinstance(quantity, bool)
                and quantity > 0
            ):
                quantities[normalized_product_id] = quantity
        return quantities

    product_id = direct_checkout.get('product_id')
    quantity = direct_checkout.get('quantity')
    try:
        normalized_product_id = str(int(product_id))
    except (TypeError, ValueError):
        return {}
    if (
        int(normalized_product_id) > 0
        and isinstance(quantity, int)
        and not isinstance(quantity, bool)
        and quantity > 0
    ):
        return {normalized_product_id: quantity}
    return {}


@orders_bp.route('/qris-image')
def qris_image():
    response = jsonify(qris_image_url=_qris_image_url())
    response.headers['Cache-Control'] = 'no-store'
    return response


@orders_bp.route('/buy-now/<int:product_id>', methods=['POST'])
def buy_now(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if not product:
        message = 'Produk sudah tidak tersedia.'
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': message})
        flash(message, 'warning')
        return redirect(url_for('shop.index'))

    try:
        quantity = int(request.form.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 0

    if quantity < 1 or quantity > product.stock:
        message = 'Jumlah produk tidak valid atau stok tidak mencukupi.'
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': message})
        flash(message, 'warning')
        return redirect(url_for('shop.product_detail', product_id=product.id))

    session['direct_checkout'] = {'items': {str(product.id): quantity}}
    checkout_url = url_for('orders.checkout', direct=1)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({
            'success': True,
            'message': 'Produk siap checkout. Mengarahkan ke pembayaran...',
            'checkout_url': checkout_url,
        })

    flash('Produk siap checkout.', 'success')
    return redirect(checkout_url)


@orders_bp.route('/checkout/items', methods=['POST'])
def update_direct_checkout_items():
    if request.args.get('direct') != '1':
        abort(400)

    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    direct_checkout = session.get('direct_checkout')
    if not direct_checkout:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Sesi checkout langsung sudah berakhir.'}), 400
        flash('Sesi checkout langsung sudah berakhir. Silakan pilih produk kembali.', 'warning')
        return redirect(url_for('shop.index'))

    items = _direct_checkout_quantities(direct_checkout)

    def reject(message: str):
        if is_ajax:
            return jsonify({'success': False, 'message': message}), 400
        flash(message, 'warning')
        return redirect(url_for('orders.checkout', direct=1))

    action = request.form.get('action')
    try:
        product_id = int(request.form.get('product_id', ''))
    except (TypeError, ValueError):
        return reject('Produk tidak valid.')

    if action == 'remove':
        if str(product_id) not in items:
            return reject('Produk tidak ditemukan di pesanan ini.')
        items.pop(str(product_id), None)
        message = 'Produk dihapus dari pesanan.'
    elif action in {'add', 'update'}:
        try:
            quantity = int(request.form.get('quantity', ''))
        except (TypeError, ValueError):
            quantity = 0

        if quantity < 1:
            return reject('Jumlah harus minimal 1.')

        product = Product.query.filter_by(
            id=product_id,
            is_active=True,
        ).first()
        if not product or product.stock < 1:
            return reject('Produk tidak tersedia atau stoknya habis.')
        if action == 'add':
            new_quantity = items.get(str(product_id), 0) + quantity
            if new_quantity > product.stock:
                return reject(f'Stok {product.name} hanya {product.stock}.')
            items[str(product_id)] = new_quantity
            message = f'{product.name} ditambahkan ke pesanan.'
        elif str(product_id) not in items:
            return reject('Produk tidak ditemukan di pesanan ini.')
        elif quantity > product.stock:
            return reject(f'Stok {product.name} hanya {product.stock}.')
        else:
            items[str(product_id)] = quantity
            message = 'Jumlah produk berhasil diperbarui.'
    else:
        return reject('Aksi checkout tidak valid.')

    if not is_ajax:
        if items:
            session['direct_checkout'] = {'items': items}
        else:
            session.pop('direct_checkout', None)
            flash('Semua produk dihapus dari pesanan.', 'info')
            return redirect(url_for('shop.index'))
        flash(
            message,
            'info' if action == 'remove' else 'success',
        )
        return redirect(url_for('orders.checkout', direct=1))

    if not items:
        session.pop('direct_checkout', None)
        return jsonify({
            'success': True,
            'message': 'Semua produk dihapus dari pesanan.',
            'redirect_url': url_for('shop.index'),
        })

    session['direct_checkout'] = {'items': items}
    products = Product.query.filter(
        Product.id.in_([int(item_id) for item_id in items]),
        Product.is_active.is_(True),
    ).all()
    display_items = [
        {
            'product_id': product.id,
            'name': product.name,
            'price': product.price,
            'quantity': items[str(product.id)],
            'stock': product.stock,
            'subtotal': product.price * items[str(product.id)],
        }
        for product in products
    ]
    grand_total = sum(
        (item['subtotal'] for item in display_items),
        Decimal('0.00'),
    )
    return jsonify({
        'success': True,
        'message': message,
        'items_html': render_template(
            'shop/_checkout_item_rows.html',
            display_items=display_items,
        ),
        'grand_total': current_app.jinja_env.filters['currency'](grand_total),
    })


def _save_payment_proof(file_field) -> str:
    extension = secure_filename(file_field.filename).rsplit('.', 1)[-1].lower()
    filename = f'payment-{uuid.uuid4().hex}.{extension}'
    file_field.save(os.path.join(current_app.config['PAYMENT_PROOF_FOLDER'], filename))
    return filename


def _checkout_replay(order: Order, user_id: int | None, guest_token: str | None):
    is_owner = (
        order.user_id == user_id
        if user_id is not None
        else order.user_id is None and order.guest_token == guest_token
    )
    if not is_owner:
        abort(409)
    return redirect(url_for('orders.confirmation', order_id=order.id))


# ---------------------------------------------------------------------------
# Checkout – no login required
# ---------------------------------------------------------------------------

@orders_bp.route('/checkout', methods=['GET', 'POST'])
def checkout():
    direct_checkout = (
        session.get('direct_checkout')
        if request.args.get('direct') == '1'
        else None
    )
    if not direct_checkout:
        session.pop('direct_checkout', None)
    cart = session.get('cart', {})
    if direct_checkout:
        direct_quantities = _direct_checkout_quantities(direct_checkout)
        direct_products = Product.query.filter(
            Product.id.in_([int(product_id) for product_id in direct_quantities]),
            Product.is_active.is_(True),
        ).all()
        products_by_id = {str(product.id): product for product in direct_products}
        unavailable = set(direct_quantities) - set(products_by_id)
        for product_id in unavailable:
            direct_quantities.pop(product_id, None)
        if unavailable and request.method == 'GET':
            session['direct_checkout'] = {'items': direct_quantities}
            flash('Produk yang tidak tersedia telah dihapus dari pesanan.', 'warning')

        if not direct_quantities and request.method == 'GET':
            session.pop('direct_checkout', None)
            flash('Tidak ada produk yang tersedia untuk checkout.', 'warning')
            return redirect(url_for('shop.index'))
        checkout_items = [
            {
                'product_id': int(product_id),
                'name': product.name,
                'price': float(product.price),
                'image': product.image,
                'quantity': quantity,
                'stock': product.stock,
            }
            for product_id, quantity in direct_quantities.items()
            if (product := products_by_id.get(product_id))
        ]
    else:
        checkout_items = list(cart.values())

    if not checkout_items and request.method == 'GET':
        flash('Your cart is empty.', 'warning')
        return redirect(url_for('shop.index'))

    if (
        request.method == 'GET'
        and not current_user.is_authenticated
        and not session.get('guest_token')
    ):
        session['guest_token'] = Order.generate_guest_token()

    form = CheckoutForm()
    qris_image_url = _qris_image_url()
    if not qris_image_url:
        form.payment_method.choices = [('cod', 'Bayar di tempat (COD)')]
    if request.method == 'GET':
        form.checkout_token.data = str(uuid.uuid4())
        form.fulfillment_method.data = Order.FULFILLMENT_PICKUP
        form.payment_method.data = Order.PAYMENT_COD

    if form.validate_on_submit():
        if form.payment_method.data == Order.PAYMENT_QRIS and not qris_image_url:
            flash('Pembayaran QRIS belum tersedia. Silakan pilih COD.', 'danger')
            return redirect(
                url_for('orders.checkout', direct=1)
                if direct_checkout
                else url_for('orders.checkout')
            )

        try:
            checkout_token = str(uuid.UUID(form.checkout_token.data))
        except (TypeError, ValueError, AttributeError):
            flash('Token checkout tidak valid. Silakan coba kembali.', 'danger')
            return redirect(
                url_for('orders.checkout', direct=1)
                if direct_checkout
                else url_for('orders.checkout')
            )

        # A retry using the same form resolves to the already-created order.
        existing_order = Order.query.filter_by(checkout_token=checkout_token).first()
        user_id = current_user.id if current_user.is_authenticated else None
        guest_token = (
            None
            if current_user.is_authenticated
            else session.get('guest_token') or Order.generate_guest_token()
        )
        if existing_order:
            return _checkout_replay(existing_order, user_id, guest_token)

        if not checkout_items:
            flash('Your cart is empty.', 'warning')
            return redirect(url_for('shop.index'))

        requested_quantities = {}
        product_names = {}
        for item in checkout_items:
            try:
                product_id = int(item['product_id'])
                quantity = int(item['quantity'])
            except (KeyError, TypeError, ValueError):
                continue
            if quantity < 1:
                continue
            requested_quantities[product_id] = (
                requested_quantities.get(product_id, 0) + quantity
            )

        total = Decimal('0.00')
        line_items = []
        for product_id, quantity in requested_quantities.items():
            product = Product.query.filter_by(
                id=product_id,
                is_active=True,
            ).first()
            if not product or not product.is_active:
                flash('Salah satu produk sudah tidak tersedia.', 'warning')
                continue
            product_names[product_id] = product.name
            line_items.append((product_id, quantity, product))

        if not line_items:
            if direct_checkout:
                session.pop('direct_checkout', None)
                flash('Produk tidak lagi tersedia atau stok tidak mencukupi.', 'danger')
                return redirect(url_for('shop.index'))
            flash('No valid items in your cart.', 'danger')
            return redirect(url_for('cart.view_cart'))

        payment_method = form.payment_method.data
        order = Order(
            user_id=user_id,
            guest_token=guest_token,
            checkout_token=checkout_token,
            total_amount=Decimal('0.00'),
            status=Order.STATUS_PENDING,
            payment_method=payment_method,
            payment_status=(
                Order.PAYMENT_PENDING_VERIFICATION
                if payment_method == Order.PAYMENT_QRIS
                else Order.PAYMENT_UNPAID
            ),
            fulfillment_method=form.fulfillment_method.data,
            full_name=form.full_name.data,
            address=(
                form.address.data.strip()
                if form.fulfillment_method.data == Order.FULFILLMENT_CLASS_DELIVERY
                else None
            ),
            phone=form.phone.data,
        )
        reserved_items = []
        for product_id, quantity, product in line_items:
            result = db.session.execute(
                update(Product)
                .where(
                    Product.id == product_id,
                    Product.is_active.is_(True),
                    Product.stock >= quantity,
                )
                .values(stock=Product.stock - quantity)
                .execution_options(synchronize_session=False)
            )
            if result.rowcount != 1:
                db.session.rollback()
                existing_order = Order.query.filter_by(
                    checkout_token=checkout_token
                ).first()
                if existing_order:
                    return _checkout_replay(existing_order, user_id, guest_token)
                flash(
                    f'Stok "{product_names[product_id]}" berubah dan tidak mencukupi. '
                    'Periksa keranjang lalu coba lagi.',
                    'warning',
                )
                return redirect(
                    url_for('orders.checkout', direct=1)
                    if direct_checkout
                    else url_for('cart.view_cart')
                )

            product = db.session.get(Product, product_id, populate_existing=True)
            unit_price = product.price
            total += unit_price * quantity
            reserved_items.append((product, quantity, unit_price))

        order.total_amount = total
        payment_proof = None
        try:
            db.session.add(order)
            db.session.flush()
            db.session.add(OrderStatusHistory(
                order_id=order.id,
                event_type='order',
                status=order.status,
                note='Pesanan dibuat.',
            ))

            for product, qty, price in reserved_items:
                db.session.add(OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=qty,
                    price=price,
                ))

            if payment_method == Order.PAYMENT_QRIS:
                payment_proof = _save_payment_proof(form.payment_proof.data)
                order.payment_proof = payment_proof
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            if payment_proof:
                proof_path = os.path.join(
                    current_app.config['PAYMENT_PROOF_FOLDER'],
                    payment_proof,
                )
                if os.path.isfile(proof_path):
                    os.remove(proof_path)
            existing_order = Order.query.filter_by(checkout_token=checkout_token).first()
            if not existing_order:
                raise
            return _checkout_replay(existing_order, user_id, guest_token)

        # Persist guest ownership alongside the database order.
        if guest_token:
            session['guest_token'] = guest_token
            _add_guest_order_id(order.id)

        if direct_checkout:
            session.pop('direct_checkout', None)
        else:
            session.pop('cart', None)
        flash('Order placed successfully!', 'success')
        return redirect(url_for('orders.confirmation', order_id=order.id))

    # Build display totals for the review panel
    display_items = []
    grand_total = Decimal('0.00')
    for item in checkout_items:
        subtotal = Decimal(str(item['price'])) * item['quantity']
        grand_total += subtotal
        display_items.append({**item, 'subtotal': subtotal})

    return render_template(
        'shop/checkout.html',
        form=form,
        display_items=display_items,
        grand_total=grand_total,
        addable_products=(
            Product.query.filter(
                Product.is_active.is_(True),
                Product.stock > 0,
            ).order_by(Product.name.asc()).all()
            if direct_checkout
            else []
        ),
        qris_image_url=qris_image_url,
        direct_checkout=bool(direct_checkout),
        title='Checkout',
    )


# ---------------------------------------------------------------------------
# Order confirmation – accessible by owner (user) OR guest token in session
# ---------------------------------------------------------------------------

@orders_bp.route('/confirmation/<int:order_id>')
def confirmation(order_id):
    order = Order.query.get_or_404(order_id)

    if not _can_view_order(order):
        abort(403)

    return render_template(
        'shop/confirmation.html',
        order=order,
        title='Order Confirmed',
    )


def _can_cancel_order(order: Order) -> bool:
    return (
        order.status in {Order.STATUS_PENDING, Order.STATUS_PAID}
        and order.payment_status != Order.PAYMENT_REJECTED
    )


def _create_refund_request(order: Order, form: RefundForm) -> None:
    order.status = Order.STATUS_REFUND_PENDING
    order.payment_status = Order.PAYMENT_REFUND_PENDING
    db.session.add(RefundRequest(
        order_id=order.id,
        account_holder=form.account_holder.data,
        provider=form.provider.data,
        account_number=form.account_number.data,
        reason=form.reason.data,
    ))
    db.session.add(OrderStatusHistory(
        order_id=order.id,
        event_type='refund',
        status=RefundRequest.STATUS_PENDING,
        note='Pembeli mengajukan pembatalan dan menunggu transfer refund manual.',
    ))
    db.session.add(OrderStatusHistory(
        order_id=order.id,
        event_type='order',
        status=order.status,
        note='Pembatalan QRIS diajukan; menunggu refund manual.',
    ))


@orders_bp.route('/<int:order_id>/refund', methods=['GET', 'POST'])
def refund_form(order_id):
    order = Order.query.get_or_404(order_id)
    if not _can_view_order(order):
        abort(403)
    if (
        order.payment_method != Order.PAYMENT_QRIS
        or not _can_cancel_order(order)
        or order.refund_request
    ):
        flash('Pesanan ini tidak dapat diajukan untuk refund.', 'warning')
        return redirect(url_for('orders.confirmation', order_id=order.id))

    form = RefundForm()
    if form.validate_on_submit():
        _create_refund_request(order, form)
        db.session.commit()
        flash('Pengajuan refund terkirim dan menunggu kasir.', 'success')
        return redirect(url_for('orders.confirmation', order_id=order.id))

    return render_template(
        'shop/refund.html',
        order=order,
        form=form,
        title='Ajukan Refund',
    )


@orders_bp.route('/<int:order_id>/cancel', methods=['POST'])
def cancel_order(order_id):
    order = Order.query.get_or_404(order_id)
    if not _can_view_order(order):
        abort(403)
    if not _can_cancel_order(order):
        flash('Pesanan yang sudah dikirim atau diselesaikan tidak dapat dibatalkan.', 'danger')
        return redirect(url_for('orders.confirmation', order_id=order.id))

    if order.payment_method == Order.PAYMENT_QRIS:
        form = RefundForm()
        if not form.validate_on_submit():
            for errors in form.errors.values():
                for error in errors:
                    flash(error, 'danger')
            return redirect(url_for('orders.refund_form', order_id=order.id))
        _create_refund_request(order, form)
        flash('Pengajuan refund terkirim dan menunggu kasir.', 'success')
    elif order.payment_method == Order.PAYMENT_COD:
        order.status = Order.STATUS_CANCELLED
        order.payment_status = Order.PAYMENT_CANCELLED
        db.session.add(OrderStatusHistory(
            order_id=order.id,
            event_type='order',
            status=order.status,
            note='Pesanan dibatalkan pembeli sebelum diproses; tidak ada refund.',
        ))
        flash('Pesanan berhasil dibatalkan.', 'success')
    else:
        flash('Metode pembayaran pesanan tidak valid.', 'danger')
        return redirect(url_for('orders.confirmation', order_id=order.id))

    db.session.commit()
    return redirect(url_for('orders.confirmation', order_id=order.id))


@orders_bp.route('/<int:order_id>/payment-proof')
def payment_proof(order_id):
    order = Order.query.get_or_404(order_id)
    if not _can_view_order(order):
        abort(403)
    if not order.payment_proof:
        abort(404)
    return send_from_directory(
        current_app.config['PAYMENT_PROOF_FOLDER'],
        order.payment_proof,
        as_attachment=False,
    )


# ---------------------------------------------------------------------------
# Order history – logged-in users see all theirs; guests see session orders
# ---------------------------------------------------------------------------

@orders_bp.route('/history')
def history():
    ownership_filters = []
    if current_user.is_authenticated:
        ownership_filters.append(Order.user_id == current_user.id)
    guest_token = session.get('guest_token')
    if guest_token:
        ownership_filters.append(Order.guest_token == guest_token)
    guest_ids = _get_guest_order_ids()
    if guest_ids:
        ownership_filters.append(Order.id.in_(guest_ids))

    orders = (
        Order.query.filter(or_(*ownership_filters))
        .order_by(Order.created_at.desc())
        .all()
        if ownership_filters
        else []
    )

    return render_template('shop/order_history.html', orders=orders, title='My Orders')


# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------

def _can_view_order(order: Order) -> bool:
    """Return True if the current request is allowed to view this order."""
    # Logged-in user owns it
    if current_user.is_authenticated and order.user_id == current_user.id:
        return True
    # Admin can see everything
    if current_user.is_authenticated and current_user.role in {
        User.ROLE_ADMIN,
        User.ROLE_CASHIER,
    }:
        return True
    # Guest: token in session matches the order's guest_token
    if order.guest_token and session.get('guest_token') == order.guest_token:
        return True
    # Guest: order id is in the session list (belt-and-suspenders)
    if order.id in _get_guest_order_ids():
        return True
    return False
