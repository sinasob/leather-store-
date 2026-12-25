import os
import sqlite3
import csv
import io
import secrets
import hmac
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, jsonify, request, redirect, url_for, session, flash, g, make_response, abort
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'leatherstore.sqlite3'
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-only-change-this-before-deployment'),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
)

SEED_PRODUCTS = [
    (1, 'کیف دستی چرمی آریا', 'کیف', 3850000, 3120000, 'پرفروش', 'https://images.unsplash.com/photo-1548036328-c9fa89d128fa?w=900'),
    (2, 'کیف پول چرمی کلاسیک', 'کیف پول', 1450000, 1120000, 'جدید', 'https://images.unsplash.com/photo-1627123424574-724758594e93?w=900'),
    (3, 'کمربند چرم طبیعی', 'کمربند', 980000, 760000, '', 'https://images.unsplash.com/photo-1624222247344-550fb8f3f9b5?w=900'),
    (4, 'کیف دوشی ماهور', 'کیف', 2790000, 2240000, 'ویژه', 'https://images.unsplash.com/photo-1584917865442-de89df76afd3?w=900'),
    (5, 'کفش چرمی مردانه', 'کفش', 4250000, 3480000, '', 'https://images.unsplash.com/photo-1614252369475-531xt6e0b9c4?w=900'),
    (6, 'جاکارتی چرم دست‌دوز', 'اکسسوری', 690000, 510000, '', 'https://images.unsplash.com/photo-1622560480654-d96214fdc887?w=900'),
]

def connect_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

def init_db():
    with connect_db() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT NOT NULL,
            business TEXT DEFAULT '',
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'customer',
            wholesale_status TEXT NOT NULL DEFAULT 'none',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            retail_price INTEGER NOT NULL,
            wholesale_price INTEGER NOT NULL,
            tag TEXT DEFAULT '',
            image TEXT DEFAULT '',
            stock INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS wholesale_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        count = db.execute('SELECT COUNT(*) FROM products').fetchone()[0]
        if count == 0:
            db.executemany('''INSERT INTO products
                (id,name,category,retail_price,wholesale_price,tag,image,stock)
                VALUES (?,?,?,?,?,?,?,?)''', [(*p, 20) for p in SEED_PRODUCTS])
        admin_email = os.environ.get('ADMIN_EMAIL')
        admin_password = os.environ.get('ADMIN_PASSWORD')
        if admin_email and admin_password:
            exists = db.execute('SELECT id FROM users WHERE email=?', (admin_email.lower(),)).fetchone()
            if not exists:
                db.execute('''INSERT INTO users(name,email,phone,password_hash,role,wholesale_status)
                    VALUES(?,?,?,?, 'admin','approved')''',
                    ('مدیر سایت', admin_email.lower(), '0000000000', generate_password_hash(admin_password)))

@app.context_processor
def inject_csrf_token():
    if '_csrf_token' not in session:
        session['_csrf_token'] = secrets.token_urlsafe(32)
    return {'csrf_token': session['_csrf_token']}


@app.before_request
def protect_post_requests():
    if request.method == 'POST':
        expected = session.get('_csrf_token', '')
        supplied = request.form.get('csrf_token', '') or request.headers.get('X-CSRFToken', '')
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            abort(400, description='درخواست نامعتبر است؛ صفحه را تازه‌سازی کنید و دوباره تلاش کنید.')


@app.before_request
def load_user():
    g.user = None
    if session.get('user_id'):
        with connect_db() as db:
            g.user = db.execute('SELECT id,name,email,phone,business,role,wholesale_status FROM users WHERE id=?',
                                (session['user_id'],)).fetchone()
        if g.user is None:
            session.clear()

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.user:
            return redirect(url_for('account', next=request.path))
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.user or g.user['role'] != 'admin':
            return ('دسترسی غیرمجاز', 403)
        return fn(*args, **kwargs)
    return wrapper

def public_product(row):
    item = dict(row)
    item['price'] = item.pop('retail_price')
    item.pop('wholesale_price', None)
    item.pop('stock', None)
    item.pop('active', None)
    return item

def is_wholesale():
    return bool(g.user and (g.user['role'] == 'admin' or g.user['wholesale_status'] == 'approved'))

@app.get('/')
def home():
    with connect_db() as db:
        rows = db.execute('SELECT * FROM products WHERE active=1 ORDER BY id').fetchall()
    products = []
    for row in rows:
        item = public_product(row)
        if is_wholesale():
            item['price'] = row['wholesale_price']
            item['price_type'] = 'قیمت همکاری'
        else:
            item['price_type'] = 'قیمت خرده‌فروشی'
        products.append(item)
    return render_template('index.html', products=products, user=g.user, wholesale=is_wholesale())

@app.get('/api/products')
def api_products():
    with connect_db() as db:
        rows = db.execute('SELECT * FROM products WHERE active=1 ORDER BY id').fetchall()
    result = []
    for row in rows:
        item = public_product(row)
        if is_wholesale():
            item['price'] = row['wholesale_price']
            item['price_type'] = 'قیمت همکاری'
        else:
            item['price_type'] = 'قیمت خرده‌فروشی'
        result.append(item)
    return jsonify(result)

@app.route('/account', methods=['GET', 'POST'])
def account():
    if request.method == 'POST':
        action = request.form.get('action')
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        with connect_db() as db:
            if action == 'register':
                name = request.form.get('name', '').strip()
                phone = request.form.get('phone', '').strip()
                if not name or not phone or len(password) < 8 or '@' not in email:
                    flash('اطلاعات را کامل کنید؛ رمز عبور باید حداقل ۸ کاراکتر باشد.', 'error')
                else:
                    try:
                        cur = db.execute('''INSERT INTO users(name,email,phone,password_hash)
                            VALUES(?,?,?,?)''', (name, email, phone, generate_password_hash(password)))
                        session['user_id'] = cur.lastrowid
                        return redirect(url_for('home'))
                    except sqlite3.IntegrityError:
                        flash('این ایمیل قبلاً ثبت شده است.', 'error')
            elif action == 'login':
                user = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
                if user and check_password_hash(user['password_hash'], password):
                    session.clear()
                    session['user_id'] = user['id']
                    return redirect(request.args.get('next') or url_for('home'))
                flash('ایمیل یا رمز عبور صحیح نیست.', 'error')
    return render_template('account.html', user=g.user)

@app.get('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.post('/api/wholesale-request')
@login_required
def wholesale_request():
    data = request.get_json(silent=True) or request.form
    business = (data.get('business') or '').strip()
    if not business:
        return jsonify({'ok': False, 'message': 'نام فروشگاه یا کسب‌وکار را وارد کنید.'}), 400
    if g.user['wholesale_status'] == 'approved':
        return jsonify({'ok': True, 'message': 'حساب همکاری شما قبلاً تأیید شده است.'})
    with connect_db() as db:
        existing = db.execute("SELECT id FROM wholesale_requests WHERE user_id=? AND status='pending'", (g.user['id'],)).fetchone()
        db.execute("UPDATE users SET business=?, wholesale_status='pending' WHERE id=?", (business, g.user['id']))
        if not existing:
            db.execute("INSERT INTO wholesale_requests(user_id,status) VALUES(?, 'pending')", (g.user['id'],))
    return jsonify({'ok': True, 'message': 'درخواست همکاری ثبت شد و پس از بررسی مدیریت نتیجه اعلام می‌شود.'})

@app.get('/admin')
@admin_required
def admin_dashboard():
    with connect_db() as db:
        pending = db.execute('''SELECT u.id user_id,u.name,u.email,u.phone,u.business,wr.id request_id,wr.created_at
            FROM wholesale_requests wr JOIN users u ON u.id=wr.user_id
            WHERE wr.status='pending' ORDER BY wr.id DESC''').fetchall()
        stats = {
            'users': db.execute('SELECT COUNT(*) FROM users').fetchone()[0],
            'products': db.execute('SELECT COUNT(*) FROM products').fetchone()[0],
            'pending': len(pending),
        }
    return render_template('admin.html', pending=pending, stats=stats, user=g.user)

@app.post('/admin/wholesale/<int:request_id>/<decision>')
@admin_required
def decide_wholesale(request_id, decision):
    if decision not in ('approve', 'reject'):
        return ('درخواست نامعتبر', 400)
    status = 'approved' if decision == 'approve' else 'rejected'
    with connect_db() as db:
        req = db.execute('SELECT user_id FROM wholesale_requests WHERE id=?', (request_id,)).fetchone()
        if not req:
            return ('درخواست پیدا نشد', 404)
        db.execute('UPDATE wholesale_requests SET status=? WHERE id=?', (status, request_id))
        db.execute('UPDATE users SET wholesale_status=? WHERE id=?', (status, req['user_id']))
    flash('وضعیت درخواست همکاری تغییر کرد.', 'success')
    return redirect(url_for('admin_dashboard'))



@app.get('/admin/products')
@admin_required
def admin_products():
    with connect_db() as db:
        products = db.execute('SELECT * FROM products ORDER BY id DESC').fetchall()
    return render_template('admin_products.html', products=products, user=g.user)


def product_form_values():
    data = request.form
    name = data.get('name', '').strip()
    category = data.get('category', '').strip()
    image = data.get('image', '').strip()
    tag = data.get('tag', '').strip()
    try:
        retail = int(data.get('retail_price', '0'))
        wholesale = int(data.get('wholesale_price', '0'))
        stock = int(data.get('stock', '0'))
    except (TypeError, ValueError):
        raise ValueError('قیمت و موجودی باید عدد صحیح باشند.')
    if not name or not category:
        raise ValueError('نام محصول و دسته‌بندی الزامی است.')
    if retail < 0 or wholesale < 0 or stock < 0:
        raise ValueError('قیمت و موجودی نمی‌توانند منفی باشند.')
    if image and not image.startswith(('https://', 'http://', '/static/')):
        raise ValueError('آدرس تصویر باید با http، https یا /static/ شروع شود.')
    return (name, category, retail, wholesale, tag, image, stock, 1 if data.get('active') == 'on' else 0)


@app.post('/admin/products')
@admin_required
def add_product():
    try:
        values = product_form_values()
        with connect_db() as db:
            db.execute('''INSERT INTO products(name,category,retail_price,wholesale_price,tag,image,stock,active)
                          VALUES(?,?,?,?,?,?,?,?)''', values)
        flash('محصول جدید با موفقیت اضافه شد.', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('admin_products'))


@app.post('/admin/products/<int:product_id>/edit')
@admin_required
def edit_product(product_id):
    try:
        values = product_form_values()
        with connect_db() as db:
            cur = db.execute('''UPDATE products SET name=?,category=?,retail_price=?,wholesale_price=?,tag=?,image=?,stock=?,active=?
                                WHERE id=?''', (*values, product_id))
            if cur.rowcount == 0:
                flash('محصول پیدا نشد.', 'error')
            else:
                flash('تغییرات محصول ذخیره شد.', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('admin_products'))


@app.post('/admin/products/<int:product_id>/delete')
@admin_required
def delete_product(product_id):
    with connect_db() as db:
        db.execute('DELETE FROM products WHERE id=?', (product_id,))
    flash('محصول حذف شد.', 'success')
    return redirect(url_for('admin_products'))


@app.get('/admin/products/template.csv')
@admin_required
def product_csv_template():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['name', 'category', 'retail_price', 'wholesale_price', 'tag', 'image', 'stock', 'active'])
    writer.writerow(['کیف نمونه', 'کیف', '2500000', '2100000', 'جدید', 'https://example.com/image.jpg', '15', '1'])
    response = make_response('\ufeff' + output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = 'attachment; filename=products-template.csv'
    return response


@app.post('/admin/products/import')
@admin_required
def import_products():
    upload = request.files.get('file')
    if not upload or not upload.filename:
        flash('ابتدا فایل CSV یا Excel را انتخاب کنید.', 'error')
        return redirect(url_for('admin_products'))
    filename = upload.filename.lower()
    try:
        if filename.endswith('.csv'):
            text_data = upload.stream.read().decode('utf-8-sig')
            rows = list(csv.DictReader(io.StringIO(text_data)))
        elif filename.endswith('.xlsx'):
            from openpyxl import load_workbook
            workbook = load_workbook(upload, read_only=True, data_only=True)
            sheet = workbook.active
            values = list(sheet.iter_rows(values_only=True))
            if not values:
                rows = []
            else:
                headers = [str(x).strip() if x is not None else '' for x in values[0]]
                rows = [dict(zip(headers, row)) for row in values[1:] if any(x is not None for x in row)]
            workbook.close()
        else:
            raise ValueError('فرمت فایل باید CSV یا XLSX باشد.')
        required = {'name', 'category', 'retail_price', 'wholesale_price'}
        if not rows or not required.issubset(set(rows[0].keys())):
            raise ValueError('ستون‌های ضروری فایل کامل نیستند. از فایل الگو استفاده کنید.')
        added = 0
        with connect_db() as db:
            for row in rows:
                name = str(row.get('name') or '').strip()
                category = str(row.get('category') or '').strip()
                if not name or not category:
                    continue
                retail = int(row.get('retail_price') or 0)
                wholesale = int(row.get('wholesale_price') or 0)
                stock = int(row.get('stock') or 0)
                if min(retail, wholesale, stock) < 0:
                    continue
                active_raw = str(row.get('active', '1')).strip().lower()
                active = 0 if active_raw in ('0', 'false', 'no', 'غیرفعال') else 1
                image = str(row.get('image') or '').strip()
                if image and not image.startswith(('https://', 'http://', '/static/')):
                    image = ''
                tag = str(row.get('tag') or '').strip()
                db.execute('''INSERT INTO products(name,category,retail_price,wholesale_price,tag,image,stock,active)
                              VALUES(?,?,?,?,?,?,?,?)''', (name, category, retail, wholesale, tag, image, stock, active))
                added += 1
        flash(f'{added} محصول با موفقیت وارد شد.', 'success')
    except ImportError:
        flash('برای ورود فایل Excel، ابتدا openpyxl را نصب کنید.', 'error')
    except (ValueError, UnicodeDecodeError, csv.Error) as exc:
        flash(f'فایل قابل پردازش نیست: {exc}', 'error')
    except Exception:
        app.logger.exception('Product import failed')
        flash('خطا در خواندن فایل. قالب فایل را بررسی کنید.', 'error')
    return redirect(url_for('admin_products'))


@app.cli.command('create-admin')
def create_admin():
    """Create an admin: flask --app app create-admin"""
    import getpass
    email = input('Admin email: ').strip().lower()
    name = input('Admin name: ').strip() or 'مدیر سایت'
    password = getpass.getpass('Admin password (min 12 chars): ')
    if len(password) < 12:
        print('Password must be at least 12 characters.')
        return
    with connect_db() as db:
        db.execute('''INSERT INTO users(name,email,phone,password_hash,role,wholesale_status)
            VALUES(?,?,?,?, 'admin','approved')''',
            (name, email, '0000000000', generate_password_hash(password)))
    print('Admin account created.')

@app.get('/sitemap.xml')
def sitemap():
    return ('''<?xml version="1.0" encoding="UTF-8"?>\n'''
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            '<url><loc>http://localhost:5000/</loc></url>'
            '<url><loc>http://localhost:5000/account</loc></url>'
            '</urlset>', 200, {'Content-Type': 'application/xml; charset=utf-8'})

@app.get('/robots.txt')
def robots():
    return ('User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n', 200, {'Content-Type': 'text/plain'})

init_db()

if __name__ == '__main__':
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1')
