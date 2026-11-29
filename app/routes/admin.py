import os
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import (
    Blueprint, render_template, redirect, url_for,
    flash, request, abort, current_app,
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app.extensions import db
from app.models.product import Product
from app.models.order import Order, OrderItem, OrderStatusHistory, RefundRequest
from app.models.payment import StoreSettings
from app.models.user import User
from app.forms import ProductForm, StaffPasswordForm
from app.services.whatsapp import (
    WhatsAppDeliveryError,
    deliver_whatsapp_receipt,
)

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


# ---------------------------------------------------------------------------
# Access guard
# ---------------------------------------------------------------------------

def roles_required(*roles):
    """Restrict a route to authenticated staff with one of the given roles."""
    def decorate(view):
        @wraps(view)
        @login_required
        def decorated(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return decorated
    return decorate


# ---------------------------------------------------------------------------
# Image upload helper
# ---------------------------------------------------------------------------

def _save_uploaded_image(file_field) -> str | None:
    """
    Save an uploaded image to UPLOAD_FOLDER and return its public URL path.
    Returns None if no file was uploaded.
    """
    if not file_field or not file_field.filename:
        return None

    upload_folder = current_app.config.get('UPLOAD_FOLDER', '')
    os.makedirs(upload_folder, exist_ok=True)

    # Generate a unique filename to avoid collisions
    ext = secure_filename(file_field.filename).rsplit('.', 1)[-1].lower()
    filename = f'{uuid.uuid4().hex}.{ext}'
    file_field.save(os.path.join(upload_folder, filename))

    # Return a URL relative to /static/
    return f'/static/images/uploads/{filename}'


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@admin_bp.route('/')
@login_required
def dashboard():
    if current_user.role == User.ROLE_MANAGER:
        return _render_finance_dashboard()
    if current_user.role == User.ROLE_CASHIER:
        return redirect(url_for('admin.orders'))
    if current_user.role != User.ROLE_ADMIN:
        abort(403)

    total_products = Product.query.count()
    inactive_products = Product.query.filter_by(is_active=False).count()
    low_stock = (
        Product.query.filter(Product.stock <= 5, Product.is_active == True)
        .order_by(Product.stock.asc())
        .all()
    )
    return render_template(
        'admin/dashboard.html',
        total_products=total_products,
        inactive_products=inactive_products,
        low_stock=low_stock,
        title='Ringkasan Stok',
    )


def _render_finance_dashboard():
    if current_user.role != User.ROLE_MANAGER:
        abort(403)

    total_orders = Order.query.count()
    paid_orders = Order.query.filter(
        Order.payment_status == Order.PAYMENT_PAID,
        Order.status != Order.STATUS_CANCELLED,
    ).count()
    revenue = (
        db.session.query(db.func.coalesce(db.func.sum(Order.total_amount), 0))
        .filter(
            Order.payment_status == Order.PAYMENT_PAID,
            Order.status != Order.STATUS_CANCELLED,
        )
        .scalar()
    )
    revenue_last_7_days = (
        db.session.query(db.func.coalesce(db.func.sum(Order.total_amount), 0))
        .filter(
            Order.payment_status == Order.PAYMENT_PAID,
            Order.status != Order.STATUS_CANCELLED,
            Order.created_at >= datetime.utcnow() - timedelta(days=7),
        )
        .scalar()
    )
    best_sellers = (
        db.session.query(
            Product.name,
            db.func.sum(OrderItem.quantity).label('quantity_sold'),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(
            Order.payment_status == Order.PAYMENT_PAID,
            Order.status != Order.STATUS_CANCELLED,
        )
        .group_by(Product.id, Product.name)
        .order_by(db.func.sum(OrderItem.quantity).desc())
        .limit(5)
        .all()
    )
    return render_template(
        'admin/finance_dashboard.html',
        total_orders=total_orders,
        paid_orders=paid_orders,
        revenue=revenue,
        revenue_last_7_days=revenue_last_7_days,
        best_sellers=best_sellers,
        title='Dashboard Keuangan',
    )


@admin_bp.route('/payment-settings', methods=['GET', 'POST'])
@roles_required(User.ROLE_ADMIN, User.ROLE_MANAGER)
def payment_settings():
    settings = db.session.get(StoreSettings, 1)
    qris_filename = settings.qris_image_filename if settings else None
    active_qris_filename = qris_filename or 'qris.png'
    qris_path = os.path.join(current_app.config['UPLOAD_FOLDER'], active_qris_filename)
    if request.method == 'POST':
        image = request.files.get('qris_image')
        if not image or not image.filename:
            flash('Pilih file gambar QRIS terlebih dahulu.', 'danger')
        elif not image.filename.lower().endswith('.png'):
            flash('Kode QRIS harus berupa file PNG.', 'danger')
        elif image.stream.read(8) != b'\x89PNG\r\n\x1a\n':
            image.stream.seek(0)
            flash('File yang dipilih bukan gambar PNG yang valid.', 'danger')
        else:
            image.stream.seek(0)
            os.makedirs(current_app.config['UPLOAD_FOLDER'], exist_ok=True)
            qris_filename = f'qris-{uuid.uuid4().hex}.png'
            active_qris_filename = qris_filename
            image.save(os.path.join(current_app.config['UPLOAD_FOLDER'], qris_filename))
            if settings is None:
                settings = StoreSettings(id=1)
                db.session.add(settings)
            settings.qris_image_filename = qris_filename
            db.session.commit()
            flash('Kode QRIS berhasil diperbarui.', 'success')
            return redirect(url_for('admin.payment_settings'))

    return render_template(
        'admin/payment_settings.html',
        qris_image_url=(
            url_for('static', filename=f'images/uploads/{active_qris_filename}')
            if os.path.isfile(qris_path)
            else None
        ),
        title='Pengaturan Pembayaran',
    )


@admin_bp.route('/staff')
@roles_required(User.ROLE_ADMIN)
def staff():
    staff_members = (
        User.query.filter(User.role.in_(User.STAFF_ROLES))
        .order_by(User.role, User.username)
        .all()
    )
    return render_template(
        'admin/staff.html',
        staff_members=staff_members,
        password_forms={member.id: StaffPasswordForm() for member in staff_members},
        title='Kelola Akun Staf',
    )


@admin_bp.route('/staff/<int:user_id>/password', methods=['POST'])
@roles_required(User.ROLE_ADMIN)
def change_staff_password(user_id):
    staff_member = User.query.filter(
        User.id == user_id,
        User.role.in_(User.STAFF_ROLES),
    ).first_or_404()
    form = StaffPasswordForm()

    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, 'danger')
        return redirect(url_for('admin.staff'))

    staff_member.set_password(form.new_password.data)
    db.session.commit()
    flash(f'Password staf {staff_member.username} berhasil diubah.', 'success')
    return redirect(url_for('admin.staff'))


# ---------------------------------------------------------------------------
# Product CRUD
# ---------------------------------------------------------------------------

@admin_bp.route('/products')
@roles_required(User.ROLE_ADMIN)
def products():
    page = request.args.get('page', 1, type=int)
    pagination = Product.query.order_by(Product.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    return render_template(
        'admin/products.html',
        pagination=pagination,
        products=pagination.items,
        title='Kelola Produk',
    )


@admin_bp.route('/products/new', methods=['GET', 'POST'])
@roles_required(User.ROLE_ADMIN)
def new_product():
    form = ProductForm()
    if form.validate_on_submit():
        # Image: uploaded file takes priority over URL
        image_url = _save_uploaded_image(form.image_file.data) or form.image_url.data or None

        product = Product(
            name=form.name.data,
            description=form.description.data,
            price=form.price.data,
            stock=form.stock.data,
            image_url=image_url,
            category=form.category.data or None,
            is_active=form.is_active.data,
        )
        db.session.add(product)
        db.session.commit()
        flash(f'Produk "{product.name}" berhasil ditambahkan.', 'success')
        return redirect(url_for('admin.products'))

    return render_template('admin/product_form.html', form=form, title='Tambah Produk')


@admin_bp.route('/products/<int:product_id>/edit', methods=['GET', 'POST'])
@roles_required(User.ROLE_ADMIN)
def edit_product(product_id):
    product = Product.query.get_or_404(product_id)
    form = ProductForm(obj=product)

    if form.validate_on_submit():
        # Uploaded file takes priority; fall back to URL field; keep existing if both empty
        uploaded = _save_uploaded_image(form.image_file.data)
        if uploaded:
            product.image_url = uploaded
        elif form.image_url.data:
            product.image_url = form.image_url.data
        # else: leave product.image_url unchanged

        product.name = form.name.data
        product.description = form.description.data
        product.price = form.price.data
        product.stock = form.stock.data
        product.category = form.category.data or None
        product.is_active = form.is_active.data
        db.session.commit()
        flash(f'Produk "{product.name}" berhasil diperbarui.', 'success')
        return redirect(url_for('admin.products'))

    return render_template(
        'admin/product_form.html', form=form, product=product, title='Edit Produk'
    )


@admin_bp.route('/products/<int:product_id>/delete', methods=['POST'])
@roles_required(User.ROLE_ADMIN)
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    name = product.name
    product.is_active = False
    db.session.commit()
    flash(f'Produk "{name}" telah dinonaktifkan.', 'info')
    return redirect(url_for('admin.products'))


# ---------------------------------------------------------------------------
# Order management
# ---------------------------------------------------------------------------

@admin_bp.route('/orders')
@roles_required(User.ROLE_CASHIER)
def orders():
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    query = Order.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    pagination = query.order_by(Order.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )
    return render_template(
        'admin/orders.html',
        pagination=pagination,
        orders=pagination.items,
        status_filter=status_filter,
        statuses=Order.VALID_STATUSES,
        editable_statuses=[
            status for status in Order.VALID_STATUSES
            if status not in {
                Order.STATUS_CANCELLED,
                Order.STATUS_REFUND_PENDING,
            }
        ],
        title='Kelola Pesanan',
    )


@admin_bp.route('/orders/<int:order_id>/status', methods=['POST'])
@roles_required(User.ROLE_CASHIER)
def update_order_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get('status')
    if (
        new_status in Order.VALID_STATUSES
        and new_status not in {
            Order.STATUS_CANCELLED,
            Order.STATUS_REFUND_PENDING,
        }
        and order.status not in {
            Order.STATUS_CANCELLED,
            Order.STATUS_REFUND_PENDING,
            Order.STATUS_DELIVERED,
        }
        and (order.status != Order.STATUS_SHIPPED or new_status == Order.STATUS_DELIVERED)
    ):
        if (
            new_status == Order.STATUS_PAID
            and order.payment_status != Order.PAYMENT_PAID
        ):
            flash('Verifikasi pembayaran terlebih dahulu sebelum menandai lunas.', 'danger')
            return redirect(url_for('admin.orders'))
        if order.status != new_status:
            order.status = new_status
            db.session.add(OrderStatusHistory(
                order_id=order.id,
                event_type='order',
                status=new_status,
                note=f'Status pesanan diubah menjadi {new_status}.',
                changed_by_id=current_user.id,
            ))
            db.session.commit()
            flash(f'Status pesanan #{order.id} diubah ke "{new_status}".', 'success')
        else:
            flash(f'Status pesanan #{order.id} tidak berubah.', 'info')
    else:
        flash('Status tidak valid.', 'danger')
    return redirect(url_for('admin.orders'))


@admin_bp.route('/orders/<int:order_id>/payment', methods=['POST'])
@roles_required(User.ROLE_CASHIER)
def update_payment_status(order_id):
    order = Order.query.get_or_404(order_id)
    action = request.form.get('action')

    if (
        action == 'send_receipt'
        and order.payment_status == Order.PAYMENT_PAID
        and order.whatsapp_receipt_sent_at is None
    ):
        try:
            delivered = deliver_whatsapp_receipt(order.id)
        except WhatsAppDeliveryError as exc:
            current_app.logger.error(
                'WhatsApp receipt delivery failed for order %s: %s',
                order.id,
                exc,
            )
            flash(
                'Pembayaran tetap lunas, tetapi struk WhatsApp gagal dikirim. '
                'Periksa konfigurasi dan coba lagi.',
                'danger',
            )
        else:
            flash(
                'Struk WhatsApp berhasil dikirim.'
                if delivered
                else 'Struk sudah terkirim atau sedang diproses.',
                'success' if delivered else 'info',
            )
        return redirect(url_for('admin.orders'))

    if action == 'approve' and order.status == Order.STATUS_PENDING and (
        (
            order.payment_method == Order.PAYMENT_QRIS
            and order.payment_status == Order.PAYMENT_PENDING_VERIFICATION
        )
        or (
            order.payment_method == Order.PAYMENT_COD
            and order.payment_status == Order.PAYMENT_UNPAID
        )
    ):
        order.payment_status = Order.PAYMENT_PAID
        note = 'Pembayaran diverifikasi kasir dan dinyatakan lunas.'
    elif action == 'reject' and order.status == Order.STATUS_PENDING and (
        (
            order.payment_method == Order.PAYMENT_QRIS
            and order.payment_status == Order.PAYMENT_PENDING_VERIFICATION
        )
        or (
            order.payment_method == Order.PAYMENT_COD
            and order.payment_status == Order.PAYMENT_UNPAID
        )
    ):
        order.payment_status = Order.PAYMENT_REJECTED
        order.status = Order.STATUS_CANCELLED
        note = 'Pesanan ditolak kasir; pesanan dibatalkan tanpa proses refund.'
    else:
        flash('Aksi pembayaran tidak valid untuk pesanan ini.', 'danger')
        return redirect(url_for('admin.orders'))

    db.session.add(OrderStatusHistory(
        order_id=order.id,
        event_type='payment',
        status=order.payment_status,
        note=note,
        changed_by_id=current_user.id,
    ))
    receipt_failed = False
    if action == 'reject':
        db.session.add(OrderStatusHistory(
            order_id=order.id,
            event_type='order',
            status=order.status,
            note=note,
            changed_by_id=current_user.id,
        ))
    db.session.commit()
    if action == 'approve':
        try:
            deliver_whatsapp_receipt(order.id)
        except WhatsAppDeliveryError as exc:
            current_app.logger.error(
                'WhatsApp receipt delivery failed for order %s: %s',
                order.id,
                exc,
            )
            flash(
                'Pembayaran lunas, tetapi struk WhatsApp gagal dikirim. '
                'Gunakan tombol kirim ulang setelah konfigurasi diperbaiki.',
                'warning',
            )
            receipt_failed = True
    if not receipt_failed:
        flash(f'Status pembayaran pesanan #{order.id} diperbarui.', 'success')
    return redirect(url_for('admin.orders'))


@admin_bp.route('/orders/<int:order_id>/refund', methods=['POST'])
@roles_required(User.ROLE_CASHIER)
def complete_refund(order_id):
    order = Order.query.get_or_404(order_id)
    refund_request = order.refund_request
    if (
        order.status != Order.STATUS_REFUND_PENDING
        or order.payment_status != Order.PAYMENT_REFUND_PENDING
        or not refund_request
        or refund_request.status != RefundRequest.STATUS_PENDING
    ):
        flash('Tidak ada refund yang menunggu untuk pesanan ini.', 'danger')
        return redirect(url_for('admin.orders'))

    refund_request.status = RefundRequest.STATUS_COMPLETED
    refund_request.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    refund_request.completed_by_id = current_user.id
    order.status = Order.STATUS_CANCELLED
    order.payment_status = Order.PAYMENT_REFUNDED
    db.session.add(OrderStatusHistory(
        order_id=order.id,
        event_type='refund',
        status=RefundRequest.STATUS_COMPLETED,
        note='Kasir mengonfirmasi transfer refund manual.',
        changed_by_id=current_user.id,
    ))
    db.session.add(OrderStatusHistory(
        order_id=order.id,
        event_type='order',
        status=order.status,
        note='Refund manual selesai; pesanan dibatalkan.',
        changed_by_id=current_user.id,
    ))
    db.session.commit()
    flash(f'Refund pesanan #{order.id} ditandai selesai.', 'success')
    return redirect(url_for('admin.orders'))
