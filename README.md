# 🎒 SchoolStore

A full-stack school e-commerce web application built with **Flask**, **MariaDB**, and vanilla **HTML/CSS/JS**.

---

## Project Structure

```
schoolstore/
├── app/
│   ├── __init__.py          # App factory
│   ├── extensions.py        # Shared Flask extensions (db, login, migrate, csrf)
│   ├── forms.py             # WTForms definitions
│   ├── models/
│   │   ├── user.py          # User model
│   │   ├── product.py       # Product model + retained legacy review records
│   │   └── order.py         # Order, OrderItem + status history models
│   ├── routes/
│   │   ├── auth.py          # /auth/* – staff login and logout
│   │   ├── shop.py          # / and /product/<id>
│   │   ├── cart.py          # /cart/* – view, add, update, remove
│   │   ├── orders.py        # /orders/* – checkout, confirmation, history
│   │   └── admin.py         # /admin/* – role-specific staff panels
│   ├── static/
│   │   ├── css/main.css
│   │   ├── js/cart.js
│   │   ├── js/main.js
│   │   └── images/          # Includes a branded SVG product fallback
│   └── templates/
│       ├── base.html
│       ├── shop/            # index, product_detail, cart, checkout, confirmation, order_history
│       ├── auth/            # staff login
│       └── admin/           # stock, finance, orders, staff passwords, and QRIS panels
├── config.py                # Environment-based configuration
├── run.py                   # Entry point
├── seed.py                  # Database seeder
├── requirements.txt
├── .env                     # Secret keys & DB URL (not committed)
└── .flaskenv                # FLASK_APP / FLASK_DEBUG
```

---

## Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.10+ |
| MariaDB | 10.11+ |
| pip | latest |

---

## Step-by-Step Setup

### 1. Clone / navigate to the project

```bash
cd /path/to/schoolstore
```

### 2. Create and activate a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 4. Create the MariaDB database and user

```bash
# Connect to MariaDB
mariadb -u root -p

# Inside the MariaDB shell:
CREATE DATABASE schoolstore CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'schoolstore'@'localhost' IDENTIFIED BY 'replace-with-a-strong-password';
GRANT ALL PRIVILEGES ON schoolstore.* TO 'schoolstore'@'localhost';
EXIT;
```

### 5. Configure environment variables

Open `.env` and update the values:

```env
FLASK_APP=run.py
FLASK_ENV=development
SECRET_KEY=replace-with-a-long-random-string
DB_HOST=localhost
DB_PORT=3306
DB_NAME=schoolstore
DB_USER=schoolstore
DB_PASSWORD=replace-with-a-strong-password
```

> Generate a strong secret key with:
> ```bash
> python -c "import secrets; print(secrets.token_hex(32))"
> ```

### 6. Apply database migrations

```bash
flask db upgrade
```

The repository includes the initial schema and migrations for the store
features, staff roles, QRIS settings, refund requests, idempotent checkout
submissions, and WhatsApp receipt delivery. After pulling schema changes, run `flask db upgrade`. Do not run
`flask db init`; generate a new migration only after making additional model
changes.

### 7. Seed sample data

```bash
python seed.py
```

This creates:
- **20 sample products** across Stationery, Snacks, Merch, Books, Electronics, and Sports

Product cards use the included `app/static/images/placeholder.svg` when no
product image is available. The seed script only creates sample database data.

### 8. Start the development server

```bash
flask run
```

The app will be available at **http://127.0.0.1:5000**

---

## Key URLs

| URL | Description |
|-----|-------------|
| `/` | Homepage – product catalogue |
| `/product/<id>` | Product detail page |
| `/cart/` | Shopping cart |
| `/orders/checkout` | Guest checkout (no buyer account required) |
| `/orders/history` | Order history for the current browser session |
| `/orders/<id>/refund` | Separate QRIS cancellation and refund request form |
| `/auth/login` | Staff login |
| `/admin/` | Role-specific staff home |
| `/admin/products` | Manage products and stock (admin only) |
| `/admin/orders` | Receive orders and verify payments (cashier only) |
| `/admin/payment-settings` | Upload the store's QRIS code (admin or manager) |
| `/admin/staff` | Change staff passwords (admin only) |

## WhatsApp payment receipts

QRIS continues to use the store's configured QR image and cashier verification.
To send a digital WhatsApp receipt automatically when a cashier marks an order
paid, configure Fonnte (also passed through by Docker Compose):

```env
FONNTE_TOKEN=your-fonnte-token
FONNTE_API_URL=https://api.fonnte.com/send
```

The receipt includes the order number, purchased items, total, and paid status.
If delivery fails, the order remains paid and a cashier can retry sending the
receipt from the orders page after correcting the Fonnte configuration.

---

## Staff Roles and Account Setup

Public account registration is disabled. Buyers can shop and check out as
guests; only staff accounts can log in. The application does **not** create a
default admin account or set a preset password. Create the first admin account
from the Flask shell after running migrations; the example uses username
`admin` and email `admin@schoolstore.local`, and prompts you to choose its
password:

```bash
flask shell
```

```python
from getpass import getpass
from app.extensions import db
from app.models.user import User

staff = User(
    username='admin',
    email='admin@schoolstore.local',
    role=User.ROLE_ADMIN,
)
staff.set_password(getpass('Set staff password: '))
db.session.add(staff)
db.session.commit()
```

For other staff accounts, use `User.ROLE_MANAGER` for the finance manager or
treasurer, and `User.ROLE_CASHIER` for the cashier. Use a unique username and
email for each staff member, and choose a strong password. For example, replace
the role, username, and email in the code above to create a manager or cashier.
An admin can later open **Panel Staf → Akun Staf** to set a new password for
any staff account. Passwords must be at least 8 characters and are never shown
on the staff page. Give the new password directly to that staff member.

| Role | Access |
|------|--------|
| Admin | Manage products, prices, stock, availability, and the store QRIS image |
| Manager / Treasurer | View financial reports and upload the store's QRIS code |
| Cashier | Receive orders, update order status, view QRIS proof, and verify/reject payments |

Legacy accounts are not automatically granted staff access: previous admins
remain admins, while previous customer accounts are kept as non-login customer
records.

## Checkout and QRIS refunds

Product cards and product details offer **Add to Cart** and **Beli Sekarang**.
The latter starts a product-only checkout and leaves any existing cart contents
untouched. From that checkout page, buyers can change quantities or add and
remove products without losing their contact details or QRIS proof selection.
Both purchase actions show an in-page toast; checkout still validates stock
and records the order before confirming it.

Buyers can view COD and QRIS purchases in **Riwayat Pesanan**. For an eligible
QRIS order, **Batalkan pesanan** opens a separate form for the refund account
holder, bank/e-wallet, account number, and cancellation reason. The order
history and order detail show whether the manual refund is waiting, has not
been sent, or has been completed. After the cashier transfers the money, the
cashier marks the refund complete in **Panel Staf → Pesanan**; this updates the
customer-visible status to **Sudah Direfund**.

## QRIS, COD, and Refund Flow

QRIS proof remains pending until a cashier verifies it. If the cashier rejects
an order (including a COD order with invalid details), the order is canceled
without a refund. Buyers can cancel pending COD orders directly. Canceling a
COD order before shipment does not require refund details. Canceling a QRIS
order before shipment always requires the buyer to submit the account holder,
bank or e-wallet, destination account number, and cancellation reason,
including while proof is waiting for verification. The order then appears as
**refund pending** in the cashier's order panel. After transferring the refund
manually, the cashier marks it complete there. A cashier-rejected QRIS proof
is canceled directly and does not create a refund request.

Checkout orders are saved with their payment method and guest ownership token.
The history page queries both customer-owned orders and guest orders associated
with the current browser session. This application currently supports guest
checkout rather than customer logins, so guest history is browser/session
specific.

Admins and managers can replace the QRIS PNG from **Panel Staf → QRIS**. Each
upload is stored under a new filename and its active filename is saved in
`store_settings`, so checkout uses the latest image without relying on a
browser cache refresh.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3, Flask 3 |
| ORM / Migrations | Flask-SQLAlchemy, Flask-Migrate (Alembic) |
| Auth | Flask-Login, Werkzeug password hashing |
| Forms & CSRF | Flask-WTF, WTForms |
| Database | MySQL 8.4 (PyMySQL) |
| Frontend | HTML5, CSS3 (custom, no framework), Vanilla JS |
| Fonts | Inter (Google Fonts) |

---

## Features

- **Product catalogue** with category filtering, search, and pagination
- **Product detail** page with quantity picker and related products
- **Session-based shopping cart** with AJAX add / update / remove
- **Guest-only customer checkout** with buyer contact details; no customer accounts
- **COD and QRIS payments** – QRIS is offered after an admin uploads the store code; proof upload and admin verification required
- **Free class delivery** or pickup at the school's sales location
- **Order history**, fulfillment/payment status tracking, and confirmation pages
- **Role-based staff access** – admin for products/stock, manager for finances, cashier for orders
- **Admin stock dashboard** – low-stock and inactive-product summaries
- **Manager sales dashboard** – paid revenue, last-seven-day revenue, and best sellers
- **Admin product CRUD** – create, edit, soft-delete with live image preview
- **Cashier order management** – filter by order status, update order status, and verify/reject payments
- **Responsive design** – works on desktop, tablet, and mobile
- **Navy/blue colour scheme** with clean product cards
- **SchoolStore-branded SVG fallback** for products without an image

---

## Production Checklist

- [ ] Set `FLASK_ENV=production` in `.env`
- [ ] Use a strong, unique `SECRET_KEY`
- [ ] Serve via **gunicorn**: `gunicorn "run:app" -w 4 -b 0.0.0.0:8000`
- [ ] Put **Nginx** or a CDN in front for static files
- [ ] Use **SSL/TLS** (e.g. Let's Encrypt)
- [ ] Move `SESSION_COOKIE_SECURE = True` and `SESSION_COOKIE_HTTPONLY = True` into `ProductionConfig`
- [ ] Set up **database backups**
- [ ] Persist and back up `app/static/images/uploads/` (product images and QRIS code)
- [ ] Persist and back up `instance/payment-proofs/` (private QRIS payment evidence)
- [ ] Never commit `.env` to version control

## Deploy with Docker Compose

Docker Compose runs MariaDB and the web application. Create a `.env` file
beside `docker-compose.yml` on the deployment server:

```env
MARIADB_ROOT_PASSWORD=replace-with-a-long-random-password
DB_USER=schoolstore
DB_PASSWORD=replace-with-a-long-random-password
DB_NAME=schoolstore
SECRET_KEY=replace-with-a-long-random-string
FONNTE_TOKEN=
FONNTE_API_URL=https://api.fonnte.com/send
WEB_PORT=80
```

Start the stack:

```bash
docker compose up -d --build
docker compose logs -f web
```

Compose waits for MariaDB to become healthy, applies database migrations,
and starts Gunicorn. The web service listens on `${WEB_BIND_ADDRESS}` (default
`0.0.0.0`) at port `${WEB_PORT}` (default `80`). Allow that TCP port in the
server firewall and cloud security group, then access
`http://SERVER_PUBLIC_IP`. MariaDB is intentionally not published outside
Docker Compose.

For HTTPS or port `80`/`443`, place Nginx or another reverse proxy in front of
the web service and use a domain with a valid SSL certificate.

Database and uploaded-file data are kept in Docker volumes. MariaDB uses a new
`mariadb_data` volume and does not reuse an existing MySQL data volume. Back up
and migrate existing data separately before switching. Keep `.env` private
and never commit or share it. Password and secret values should contain no
spaces; URL-safe values avoid Compose interpolation issues. Do not run
`docker compose down -v` unless you intentionally want to delete all data.
Switching from MySQL or PostgreSQL does not automatically migrate existing
database data.

## Payments and Fulfillment

After applying migrations with `flask db upgrade`, an admin can upload the shop's
PNG QRIS code from **Panel Staf → QRIS**. Until this code is uploaded, checkout
only offers COD. QRIS orders require a payment-proof image and remain pending
verification until a cashier approves or rejects the proof. Buyers can replace
rejected proof by placing a new order. COD orders are recorded as unpaid until
a cashier marks them paid.

At checkout, buyers can choose free delivery to a class (with a class/location
note) or pickup at the school's sales location. Customers do not need an
account; only staff can log in. Product reviews are disabled.
