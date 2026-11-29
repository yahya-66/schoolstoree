from flask import (
    Blueprint, render_template, redirect, url_for,
    flash, session, request, jsonify,
)
from app.models.product import Product

cart_bp = Blueprint('cart', __name__, url_prefix='/cart')

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_cart() -> dict:
    """Return the cart dict stored in the session, creating it if absent."""
    if 'cart' not in session:
        session['cart'] = {}
    return session['cart']


def _save_cart(cart: dict) -> None:
    """Persist the cart dict back to the session."""
    session['cart'] = cart
    session.modified = True


def _cart_total(cart: dict) -> float:
    """Compute the grand total from the cart dict."""
    return sum(float(item['price']) * item['quantity'] for item in cart.values())


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@cart_bp.route('/')
def view_cart():
    cart = _get_cart()
    total = _cart_total(cart)
    return render_template('shop/cart.html', cart=cart, total=total, title='Your Cart')


@cart_bp.route('/add/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()
    try:
        quantity = int(request.form.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        quantity = 1

    if product.stock < 1:
        message = f'"{product.name}" is out of stock.'
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': message})
        flash(message, 'warning')
        return redirect(request.referrer or url_for('shop.index'))

    cart = _get_cart()
    key = str(product_id)

    if key in cart:
        new_qty = cart[key]['quantity'] + quantity
        # Cap at available stock
        cart[key]['quantity'] = min(new_qty, product.stock)
    else:
        cart[key] = {
            'product_id': product.id,
            'name': product.name,
            'price': float(product.price),
            'image': product.image,
            'quantity': min(quantity, product.stock),
        }

    _save_cart(cart)
    message = f'"{product.name}" berhasil ditambahkan ke keranjang.'

    # If the request came via fetch (AJAX), return JSON
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        total_items = sum(i['quantity'] for i in cart.values())
        return jsonify({
            'success': True,
            'cart_count': total_items,
            'message': message,
        })

    flash(message, 'success')
    return redirect(request.referrer or url_for('shop.index'))


@cart_bp.route('/update/<int:product_id>', methods=['POST'])
def update_cart(product_id):
    quantity = int(request.form.get('quantity', 1))
    cart = _get_cart()
    key = str(product_id)

    if key in cart:
        if quantity <= 0:
            del cart[key]
            flash('Item removed from cart.', 'info')
        else:
            product = Product.query.get(product_id)
            if product:
                cart[key]['quantity'] = min(quantity, product.stock)
            else:
                cart[key]['quantity'] = quantity
            flash('Cart updated.', 'success')

    _save_cart(cart)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        total = _cart_total(cart)
        total_items = sum(i['quantity'] for i in cart.values())
        return jsonify({
            'success': True,
            'cart_count': total_items,
            'item_total': float(cart[key]['price']) * quantity if key in cart else 0,
            'grand_total': total,
        })

    return redirect(url_for('cart.view_cart'))


@cart_bp.route('/remove/<int:product_id>', methods=['POST'])
def remove_from_cart(product_id):
    cart = _get_cart()
    key = str(product_id)

    if key in cart:
        name = cart[key]['name']
        del cart[key]
        _save_cart(cart)
        flash(f'"{name}" removed from cart.', 'info')

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        total = _cart_total(cart)
        total_items = sum(i['quantity'] for i in cart.values())
        return jsonify({'success': True, 'cart_count': total_items, 'grand_total': total})

    return redirect(url_for('cart.view_cart'))


@cart_bp.route('/clear', methods=['POST'])
def clear_cart():
    session.pop('cart', None)
    flash('Cart cleared.', 'info')
    return redirect(url_for('cart.view_cart'))
