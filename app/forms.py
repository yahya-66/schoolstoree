"""
WTForms form definitions used across the application.
"""
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (
    StringField, PasswordField, SubmitField, TextAreaField,
    DecimalField, IntegerField, SelectField, BooleanField, HiddenField,
)
from wtforms.validators import (
    DataRequired, Email, EqualTo, Length, NumberRange,
    Optional, ValidationError,
)


def is_valid_payment_image(file_field) -> bool:
    """Validate both the extension and the signature of an uploaded payment image."""
    filename = (file_field.filename or '').lower()
    extension = filename.rsplit('.', 1)[-1] if '.' in filename else ''
    header = file_field.stream.read(12)
    file_field.stream.seek(0)

    if extension in {'jpg', 'jpeg'}:
        return header.startswith(b'\xff\xd8\xff')
    if extension == 'png':
        return header.startswith(b'\x89PNG\r\n\x1a\n')
    if extension == 'webp':
        return header[:4] == b'RIFF' and header[8:12] == b'WEBP'
    return False


# ------------------------------------------------------------------ #
#  Auth forms                                                          #
# ------------------------------------------------------------------ #

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Ingat Saya')
    submit = SubmitField('Masuk')


class StaffPasswordForm(FlaskForm):
    new_password = PasswordField(
        'Password baru',
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        'Konfirmasi password baru',
        validators=[
            DataRequired(),
            EqualTo('new_password', message='Konfirmasi password tidak cocok.'),
        ],
    )
    submit = SubmitField('Ubah password')


# ------------------------------------------------------------------ #
#  Checkout form                                                       #
# ------------------------------------------------------------------ #

class CheckoutForm(FlaskForm):
    checkout_token = HiddenField(
        validators=[DataRequired(), Length(min=36, max=36)],
    )
    full_name = StringField('Nama Lengkap', validators=[DataRequired(), Length(max=200)])
    fulfillment_method = SelectField(
        'Metode penerimaan',
        choices=[
            ('pickup', 'Ambil di lokasi penjualan'),
            ('class_delivery', 'Antar gratis ke kelas'),
        ],
        validators=[DataRequired()],
    )
    address = TextAreaField(
        'Kelas / lokasi antar',
        validators=[Optional(), Length(max=400)],
    )
    phone = StringField('Nomor HP', validators=[DataRequired(), Length(max=30)])
    payment_method = SelectField(
        'Metode pembayaran',
        choices=[('cod', 'Bayar di tempat (COD)'), ('qris', 'QRIS')],
        validators=[DataRequired()],
    )
    payment_proof = FileField(
        'Bukti pembayaran',
        validators=[
            Optional(),
            FileAllowed(['jpg', 'jpeg', 'png', 'webp'], 'Unggah gambar JPG, PNG, atau WEBP.'),
        ],
    )

    def validate_fulfillment_method(self, field):
        if field.data not in {'pickup', 'class_delivery'}:
            raise ValidationError('Pilih metode penerimaan yang tersedia.')

    def validate_payment_method(self, field):
        if field.data not in {'cod', 'qris'}:
            raise ValidationError('Pilih metode pembayaran yang tersedia.')

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators=extra_validators)
        if (
            self.fulfillment_method.data == 'class_delivery'
            and not (self.address.data or '').strip()
        ):
            self.address.errors.append('Isi kelas atau lokasi untuk pengantaran.')
            valid = False
        if self.payment_method.data == 'qris':
            if not (self.payment_proof.data and self.payment_proof.data.filename):
                self.payment_proof.errors.append('Unggah bukti pembayaran QRIS.')
                valid = False
            elif not is_valid_payment_image(self.payment_proof.data):
                self.payment_proof.errors.append('File bukti pembayaran bukan gambar yang valid.')
                valid = False
        return valid

    submit = SubmitField('Pesan Sekarang')


class RefundForm(FlaskForm):
    account_holder = StringField(
        'Nama pemilik rekening/e-wallet',
        filters=[lambda value: value.strip() if value else value],
        validators=[DataRequired(), Length(max=200)],
    )
    provider = SelectField(
        'Bank / e-wallet tujuan',
        choices=[
            ('', '-- Pilih bank atau e-wallet --'),
            ('GoPay', 'GoPay'),
            ('OVO', 'OVO'),
            ('DANA', 'DANA'),
            ('ShopeePay', 'ShopeePay'),
            ('LinkAja', 'LinkAja'),
            ('BCA', 'BCA'),
            ('BRI', 'BRI'),
            ('BNI', 'BNI'),
            ('Mandiri', 'Mandiri'),
        ],
        validators=[DataRequired()],
    )
    account_number = StringField(
        'Nomor akun / rekening tujuan',
        filters=[lambda value: value.strip() if value else value],
        validators=[DataRequired(), Length(max=80)],
    )
    reason = TextAreaField(
        'Alasan pembatalan',
        filters=[lambda value: value.strip() if value else value],
        validators=[DataRequired(), Length(max=500)],
    )
    submit = SubmitField('Ajukan Refund')


# ------------------------------------------------------------------ #
#  Admin – product form                                                #
# ------------------------------------------------------------------ #

CATEGORY_CHOICES = [
    ('', '-- Pilih Kategori --'),
    ('Snack', 'Snack'),
    ('Minuman', 'Minuman'),
    ('Makanan Berat', 'Makanan Berat'),
    ('Es & Dessert', 'Es & Dessert'),
    ('Lainnya', 'Lainnya'),
]

ALLOWED_IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'gif']


class ProductForm(FlaskForm):
    name = StringField('Nama Produk', validators=[DataRequired(), Length(max=200)])
    description = TextAreaField('Deskripsi', validators=[Optional()])
    price = DecimalField(
        'Harga (Rp)',
        validators=[DataRequired(), NumberRange(min=1, message='Harga harus lebih dari 0.')],
        places=0,
    )
    stock = IntegerField(
        'Stok',
        validators=[DataRequired(), NumberRange(min=0)],
        default=0,
    )
    # Option 1: upload file langsung
    image_file = FileField(
        'Upload Gambar',
        validators=[
            Optional(),
            FileAllowed(ALLOWED_IMAGE_EXTENSIONS, 'Hanya file gambar (jpg, png, webp, gif).'),
        ],
    )
    # Option 2: paste URL
    image_url = StringField('atau Paste URL Gambar', validators=[Optional(), Length(max=500)])
    category = SelectField('Kategori', choices=CATEGORY_CHOICES, validators=[Optional()])
    is_active = BooleanField('Aktif (tampil di toko)', default=True)
    submit = SubmitField('Simpan Produk')
