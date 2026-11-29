from flask import Blueprint, render_template, abort, request, current_app
from app.models.product import Product

shop_bp = Blueprint('shop', __name__)


@shop_bp.route('/')
def index():
    """Homepage – featured products and category highlights."""
    page = request.args.get('page', 1, type=int)
    category = request.args.get('category', '')
    search = request.args.get('q', '').strip()
    per_page = current_app.config.get('PRODUCTS_PER_PAGE', 12)

    query = Product.query.filter_by(is_active=True)

    if category:
        query = query.filter_by(category=category)

    if search:
        query = query.filter(Product.name.ilike(f'%{search}%'))

    pagination = query.order_by(Product.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    products = pagination.items

    # Featured: newest 4 active products (for the hero strip on page 1)
    featured = (
        Product.query.filter_by(is_active=True)
        .order_by(Product.created_at.desc())
        .limit(4)
        .all()
        if page == 1 and not category and not search
        else []
    )

    return render_template(
        'shop/index.html',
        products=products,
        pagination=pagination,
        featured=featured,
        active_category=category,
        search_query=search,
        title='School Store',
    )


@shop_bp.route('/product/<int:product_id>')
def product_detail(product_id):
    """Individual product page."""
    product = Product.query.filter_by(id=product_id, is_active=True).first_or_404()

    # Related products: same category, excluding current
    related = (
        Product.query.filter(
            Product.category == product.category,
            Product.id != product.id,
            Product.is_active == True,
        )
        .limit(4)
        .all()
    )
    return render_template(
        'shop/product_detail.html',
        product=product,
        related=related,
        title=product.name,
    )
