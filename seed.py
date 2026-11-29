"""
seed.py – Populate the database with sample products.

Usage:
    python seed.py

Run AFTER flask db upgrade has been executed. Staff accounts are created
separately through the Flask shell.
The script is idempotent: re-running it will not create duplicate products.
"""

import os
from app import create_app
from app.extensions import db
from app.models.product import Product

app = create_app(os.environ.get('FLASK_ENV', 'development'))

# ---------------------------------------------------------------------------
# Sample product catalogue — Snack & Minuman
# ---------------------------------------------------------------------------
PRODUCTS = [
    # ── Minuman ────────────────────────────────────────────────────────────
    {
        'name': 'Teh Botol Sosro 350ml',
        'description': 'Teh manis segar dalam botol plastik. Cocok untuk teman makan siang.',
        'price': 5000,
        'stock': 100,
        'category': 'Minuman',
        'image_url': 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?w=400&q=80',
    },
    {
        'name': 'Air Mineral Aqua 600ml',
        'description': 'Air mineral murni dalam kemasan botol 600ml.',
        'price': 4000,
        'stock': 200,
        'category': 'Minuman',
        'image_url': 'https://images.unsplash.com/photo-1548839140-29a749e1cf4d?w=400&q=80',
    },
    {
        'name': 'Pocari Sweat 500ml',
        'description': 'Minuman isotonik pengganti ion tubuh. Cocok setelah olahraga.',
        'price': 8000,
        'stock': 80,
        'category': 'Minuman',
        'image_url': 'https://images.unsplash.com/photo-1622543925917-763c34d1a86e?w=400&q=80',
    },
    {
        'name': 'Minute Maid Pulpy Orange 300ml',
        'description': 'Jus jeruk segar dengan potongan buah asli di dalamnya.',
        'price': 7000,
        'stock': 60,
        'category': 'Minuman',
        'image_url': 'https://images.unsplash.com/photo-1600271886742-f049cd451bba?w=400&q=80',
    },
    {
        'name': 'Susu Ultra Milk Full Cream 250ml',
        'description': 'Susu UHT full cream bergizi tinggi dalam kemasan tetrapack.',
        'price': 6000,
        'stock': 120,
        'category': 'Minuman',
        'image_url': 'https://images.unsplash.com/photo-1563636619-e9143da7973b?w=400&q=80',
    },
    {
        'name': 'Kopi Good Day Cappuccino',
        'description': 'Kopi sachet cappuccino siap seduh dengan cita rasa creamy.',
        'price': 3000,
        'stock': 150,
        'category': 'Minuman',
        'image_url': 'https://images.unsplash.com/photo-1509042239860-f550ce710b93?w=400&q=80',
    },

    # ── Snack ──────────────────────────────────────────────────────────────
    {
        'name': 'Chitato Rasa Sapi Panggang 68g',
        'description': 'Keripik kentang renyah dengan bumbu sapi panggang khas Indonesia.',
        'price': 10000,
        'stock': 90,
        'category': 'Snack',
        'image_url': 'https://images.unsplash.com/photo-1600952841320-db92ec4047ca?w=400&q=80',
    },
    {
        'name': 'Indomie Goreng Rebus Cup',
        'description': 'Mie instan cup praktis, tinggal seduh. Rasa goreng favorit semua orang.',
        'price': 8000,
        'stock': 200,
        'category': 'Snack',
        'image_url': 'https://images.unsplash.com/photo-1569718212165-3a8278d5f624?w=400&q=80',
    },
    {
        'name': 'Oreo Original 137g',
        'description': 'Biskuit sandwich coklat dengan krim vanilla. Enak dicocol susu.',
        'price': 12000,
        'stock': 75,
        'category': 'Snack',
        'image_url': 'https://images.unsplash.com/photo-1558961363-fa8fdf82db35?w=400&q=80',
    },
    {
        'name': 'Richeese Nabati 145g',
        'description': 'Wafer coklat berlapis krim keju. Camilan ringan rasa keju yang nagih.',
        'price': 9000,
        'stock': 110,
        'category': 'Snack',
        'image_url': 'https://images.unsplash.com/photo-1621939514649-280e2ee25f60?w=400&q=80',
    },
    {
        'name': 'Taro Net BBQ 160g',
        'description': 'Snack kentang goreng berbentuk jaring dengan bumbu BBQ.',
        'price': 11000,
        'stock': 85,
        'category': 'Snack',
        'image_url': 'https://images.unsplash.com/photo-1599490659213-e2b9527bd087?w=400&q=80',
    },
    {
        'name': 'Kacang Garuda Rasa Bawang 100g',
        'description': 'Kacang tanah goreng bumbu bawang yang gurih dan renyah.',
        'price': 7000,
        'stock': 130,
        'category': 'Snack',
        'image_url': 'https://images.unsplash.com/photo-1567892737950-30c4db37b682?w=400&q=80',
    },

    # ── Makanan Berat ──────────────────────────────────────────────────────
    {
        'name': 'Nasi Kotak Ayam Geprek',
        'description': 'Nasi putih + ayam geprek pedas + lalapan + sambal. Porsi standar.',
        'price': 18000,
        'stock': 30,
        'category': 'Makanan Berat',
        'image_url': 'https://images.unsplash.com/photo-1604908176997-125f25cc6f3d?w=400&q=80',
    },
    {
        'name': 'Sandwich Tuna Mayo',
        'description': 'Roti gandum isi tuna mayo, selada, dan tomat. Sehat dan mengenyangkan.',
        'price': 15000,
        'stock': 25,
        'category': 'Makanan Berat',
        'image_url': 'https://images.unsplash.com/photo-1528735602780-2552fd46c7af?w=400&q=80',
    },

    # ── Es & Dessert ───────────────────────────────────────────────────────
    {
        'name': 'Es Krim Walls Cornetto Coklat',
        'description': 'Es krim cone renyah dengan toping coklat dan kacang.',
        'price': 8000,
        'stock': 40,
        'category': 'Es & Dessert',
        'image_url': 'https://images.unsplash.com/photo-1501443762994-82bd5dace89a?w=400&q=80',
    },
    {
        'name': 'Pudding Susu Cup',
        'description': 'Pudding susu lembut rasa vanilla dalam cup. Dingin dan segar.',
        'price': 6000,
        'stock': 50,
        'category': 'Es & Dessert',
        'image_url': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&q=80',
    },
    {
        'name': 'Boba Brown Sugar 350ml',
        'description': 'Minuman teh susu dengan boba kenyal dan saus brown sugar.',
        'price': 15000,
        'stock': 0,   # habis — demo stok kosong
        'category': 'Es & Dessert',
        'image_url': 'https://images.unsplash.com/photo-1558857563-b371033873b8?w=400&q=80',
    },
]

def seed():
    with app.app_context():
        print('🌱  Seeding database …')

        # ── Products ────────────────────────────────────────────────────────
        created = 0
        for data in PRODUCTS:
            if not Product.query.filter_by(name=data['name']).first():
                product = Product(**data)
                db.session.add(product)
                created += 1

        db.session.commit()
        print(f'  ✔  {created} product(s) added  ({len(PRODUCTS) - created} already existed).')
        print('\n✅  Product seeding complete. Create staff accounts via `flask shell`.\n')


if __name__ == '__main__':
    seed()
