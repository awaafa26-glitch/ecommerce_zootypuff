from flask import Flask, render_template, session, redirect, url_for, request, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
import mysql.connector
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = "zootypuff-secret-key-please-change"

# ---------------------- UPLOAD CONFIG ----------------------
UPLOAD_FOLDER = "static/uploads/"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

# ---------------------- MYSQL CONNECTOR ----------------------
def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="zootypuff"
    )

# ---------------------- PRODUCTS ----------------------
def fetch_products(kategori=None):
    db = get_db()
    cur = db.cursor(dictionary=True)
    if kategori:
        cur.execute("SELECT * FROM produk WHERE kategori=%s", (kategori,))
    else:
        cur.execute("SELECT * FROM produk")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return rows

def fetch_product(id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM produk WHERE id=%s", (id,))
    row = cur.fetchone()
    cur.close()
    db.close()
    return row

products = fetch_products()

# ---------------------- CART ----------------------
def init_cart():
    if "cart" not in session:
        session["cart"] = {}

def get_product(product_id):
    return fetch_product(product_id)

def cart_total_qty():
    init_cart()
    return sum(session["cart"].values()) if session.get("cart") else 0

# ---------------------- LOGIN REQUIRED ----------------------
def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if not session.get("user"):
            return redirect(url_for("login", next=request.path))
        return f(*a, **kw)
    return dec

# ---------------------- ADMIN REQUIRED ----------------------
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Akses ditolak. Harus login sebagai admin.", "danger")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated_function

# ---------------------- TEMPLATE USER OBJECT ----------------------
class _UserObj:
    def __init__(self, d):
        if not d:
            self.id = None
            self.name = None
            self.email = None
            self.photo = None
        else:
            self.__dict__.update(d)

@app.context_processor
def inject_user():
    return {"user": _UserObj(session.get("user"))}

# ---------------------- ROUTES ----------------------
@app.route("/")
def index():
    return render_template("index.html", products=products)

@app.route("/shop")
def shop():
    kategori = request.args.get("kategori")
    products = fetch_products(kategori)
    return render_template("shop.html", products=products)

@app.route("/product/<int:id>")
def product_detail(id):
    product = fetch_product(id)
    if not product:
        return redirect(url_for("shop"))
    return render_template("product_detail.html", product=product)

@app.route("/add_to_cart/<int:id>", methods=["POST", "GET"])
def add_to_cart(id):
    init_cart()
    p = get_product(id)
    if not p:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify(success=False, message="Produk tidak ditemukan.")
        return redirect(url_for("shop"))

    qty = 1
    if request.method == "POST":
        try:
            qty = int(request.form.get("qty", 1))
            if qty < 1:
                qty = 1
        except:
            qty = 1

    cart = session["cart"]
    key = str(id)
    cart[key] = cart.get(key, 0) + qty
    session.modified = True

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        total_count = sum(session["cart"].values()) if session.get("cart") else 0
        return jsonify(success=True, count=total_count, message=f"{p['nama']} ditambahkan ({qty}).")

    return redirect(url_for("cart"))

@app.route("/cart")
def cart():
    init_cart()
    items, total = [], 0
    for pid_str, qty in session["cart"].items():
        p = get_product(int(pid_str))
        if p:
            subtotal = p["harga"] * qty
            items.append({"product": p, "qty": qty, "subtotal": subtotal})
            total += subtotal
    return render_template("cart.html", items=items, total=total)

@app.route("/update_cart", methods=["POST"])
def update_cart():
    init_cart()
    cart = session["cart"]

    # Hapus item jika tombol sampah ditekan
    delete_id = request.form.get("delete_item")
    if delete_id:
        cart.pop(str(delete_id), None)
        session.modified = True
        return redirect(url_for("cart"))

    # Update jumlah item
    for k, v in request.form.items():
        if k.startswith("qty-"):
            pid = k.split("-")[1]
            try:
                q = int(v)
            except:
                q = 0
            if q <= 0:
                cart.pop(pid, None)
            else:
                cart[pid] = q

    session.modified = True
    return redirect(url_for("cart"))

@app.route("/remove_from_cart/<int:id>")
def remove_from_cart(id):
    init_cart()
    existed = session["cart"].pop(str(id), None)
    session.modified = True

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        total_count = sum(session["cart"].values()) if session.get("cart") else 0
        if existed is None:
            return jsonify(success=False, message="Item tidak ditemukan di keranjang.", count=total_count)
        return jsonify(success=True, message="Produk dihapus dari keranjang.", count=total_count)

    return redirect(url_for("cart"))

# ---------------------- CHECKOUT ----------------------
@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    init_cart()

    items = []
    total = 0

    for pid_str, qty in session["cart"].items():
        p = get_product(int(pid_str))
        if p:
            subtotal = p["harga"] * qty
            items.append({
                "product": p,
                "qty": qty,
                "subtotal": subtotal
            })
            total += subtotal

    if request.method == "POST":

        # ================= VALIDASI DATA FORM =================
        cust_address = request.form.get("custAddress", "").strip()
        cust_phone = request.form.get("custPhone", "").strip()
        shipping = request.form.get("shippingSelect", "").strip()
        payment = request.form.get("paymentMethod", "").strip()

        if not all([cust_address, cust_phone, shipping, payment]):
            flash("Lengkapi semua data checkout terlebih dahulu.", "danger")
            return redirect(url_for("checkout"))

        if not cust_phone.isdigit() or not (10 <= len(cust_phone) <= 15):
            flash("Nomor telepon tidak valid.", "danger")
            return redirect(url_for("checkout"))

        if not items:
            flash("Keranjang kosong.", "warning")
            return redirect(url_for("cart"))

        # ================= HITUNG ONGKIR =================
        shipping_cost = {
            "JNE": 12000,
            "J&T": 14000,
            "SiCepat": 18000,
            "COD": 10000
        }.get(shipping, 0)

        grand_total = total + shipping_cost

        # ================= SIMPAN ORDER =================
        user_id = session["user"]["id"]

        db = get_db()
        cur = db.cursor()
        cur.execute("""
            UPDATE users
            SET no_wa = %s
            WHERE id = %s
        """, (cust_phone, user_id))

        cur.execute("""
            INSERT INTO orders (id_user, alamat_pengiriman, total_harga, status, created_at)
            VALUES (%s, %s, %s, 'pending', NOW())
        """, (user_id, cust_address, grand_total))

        order_id = cur.lastrowid
        cur.execute("""
            INSERT INTO payments (order_id, method, status)
            VALUES (%s, %s, 'pending')
        """, (order_id, payment))
        
        # ================= ORDER DETAIL =================
        for item in items:
            cur.execute("""
                INSERT INTO order_detail (id_order, id_produk, jumlah, harga)
                VALUES (%s, %s, %s, %s)
            """, (
                order_id,
                item["product"]["id"],
                item["qty"],
                item["product"]["harga"]
            ))

            # Kurangi stok
            cur.execute("""
                UPDATE produk
                SET stok = stok - %s
                WHERE id = %s
            """, (
                item["qty"],
                item["product"]["id"]
            ))

        db.commit()
        cur.close()
        db.close()

        # ================= BERSIHKAN CART =================
        session.pop("cart", None)
        session.modified = True

        return redirect(url_for("checkout_success", order_id=order_id))

    return render_template("checkout.html", items=items, total=total)


@app.route('/checkout-success')
@login_required
def checkout_success():
    order_id = request.args.get('order_id', type=int)
    if not order_id:
        flash("Pesanan tidak ditemukan.", "warning")
        return redirect(url_for("shop"))

    db = get_db()
    cur = db.cursor(dictionary=True)

    # Ambil info order
    cur.execute("SELECT * FROM orders WHERE id=%s AND id_user=%s", (order_id, session['user']['id']))
    order = cur.fetchone()

    if not order:
        cur.close()
        db.close()
        flash("Pesanan tidak ditemukan.", "warning")
        return redirect(url_for("shop"))

    # Ambil detail order
    cur.execute("""
        SELECT od.id_produk, od.jumlah, od.harga, p.nama, p.gambar
        FROM order_detail od
        JOIN produk p ON od.id_produk = p.id
        WHERE od.id_order = %s
    """, (order_id,))
    items = cur.fetchall()

    cur.close()
    db.close()

    return render_template('checkout_success.html',
                           order_id=order_id,
                           items=items,
                           total_bayar=order['total_harga'])

# ---------------------- AUTH ----------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user"):
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email").lower()
        password = request.form.get("password")

        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        existing = cur.fetchone()

        if existing:
            flash("Email sudah terdaftar.", "warning")
            return redirect(url_for("login"))

        hashed = generate_password_hash(password)
        cur.execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                    (name, email, hashed))
        db.commit()
        cur.close()
        db.close()

        flash("Registrasi berhasil! Silakan login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user"):
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id, name, email, password, photo FROM users WHERE email=%s", (email,))
        user = cur.fetchone()
        cur.close()
        db.close()

        if not user:
            return render_template("login.html", error="Email tidak terdaftar.")
        if not check_password_hash(user["password"], password):
            return render_template("login.html", error="Password salah.")

        session["user"] = {"id": user["id"], "name": user["name"], "email": user["email"], "photo": user["photo"]}
        flash("Berhasil masuk!", "success")
        return redirect(request.args.get("next") or url_for("index"))

    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    session.pop("user", None)
    session.pop("cart", None)
    flash("Berhasil keluar.", "info")
    return redirect(url_for("login"))

# ---------------------- PROFILE ----------------------
@app.route("/profile")
@login_required
def profile():
    return render_template("profile.html")

@app.route("/profile/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    user = session.get("user")
    if request.method == "POST":
        new_name = request.form.get("name").strip()
        new_email = request.form.get("email").strip().lower()
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM users WHERE email=%s AND id != %s", (new_email, user["id"]))
        cek = cur.fetchone()
        if cek:
            flash("Email sudah digunakan oleh akun lain.", "warning")
            return redirect(url_for("edit_profile"))
        cur.execute("UPDATE users SET name=%s, email=%s WHERE id=%s", (new_name, new_email, user["id"]))
        db.commit()
        cur.close()
        db.close()
        session["user"]["name"] = new_name
        session["user"]["email"] = new_email
        flash("Profil berhasil diperbarui!", "success")
        return redirect(url_for("profile"))
    return render_template("edit_profile.html", user=user)

@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    user = session.get("user")
    if request.method == "POST":
        old = request.form.get("old_password")
        new = request.form.get("new_password")
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT password FROM users WHERE id=%s", (user["id"],))
        account = cur.fetchone()
        if not check_password_hash(account["password"], old):
            flash("Password lama salah.", "danger")
            return redirect(url_for("change_password"))
        new_hash = generate_password_hash(new)
        cur.execute("UPDATE users SET password=%s WHERE id=%s", (new_hash, user["id"]))
        db.commit()
        cur.close()
        db.close()
        flash("Password berhasil diubah!", "success")
        return redirect(url_for("profile"))
    return render_template("change_password.html")

# ---------------------- UPLOAD PHOTO ----------------------
@app.route("/profile/upload-photo", methods=["POST"])
@login_required
def upload_photo():
    if "photo" not in request.files:
        flash("Tidak ada file yang diupload.", "warning")
        return redirect(url_for("profile"))
    file = request.files["photo"]
    if file.filename == "":
        flash("Pilih file terlebih dahulu.", "warning")
        return redirect(url_for("profile"))
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        ext = filename.rsplit(".", 1)[1].lower()
        new_filename = f"user_{session['user']['id']}.{ext}"
        file_path = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
        file.save(file_path)
        db = get_db()
        cur = db.cursor()
        cur.execute("UPDATE users SET photo=%s WHERE id=%s", (new_filename, session["user"]["id"]))
        db.commit()
        cur.close()
        db.close()
        session["user"]["photo"] = new_filename
        flash("Foto profil berhasil diperbarui!", "success")
        return redirect(url_for("profile"))
    flash("Format file tidak didukung. Gunakan JPG / PNG.", "danger")
    return redirect(url_for("profile"))

@app.route("/upload-payment/<int:order_id>", methods=["GET", "POST"])
@login_required
def upload_payment(order_id):
    if request.method == "POST":
        if "proof" not in request.files:
            flash("Tidak ada file yang diupload.", "warning")
            return redirect(request.url)
        
        file = request.files["proof"]
        if file.filename == "":
            flash("Pilih file terlebih dahulu.", "warning")
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            ext = filename.rsplit(".",1)[1].lower()
            new_filename = f"payment_{order_id}_{int(datetime.now().timestamp())}.{ext}"
            file_path = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
            file.save(file_path)

            db = get_db()
            cur = db.cursor()
            cur.execute("""
                UPDATE payments
                SET proof=%s, status='pending'
                WHERE order_id=%s
            """, (new_filename, order_id))
            db.commit()
            cur.close()
            db.close()

            flash("Bukti pembayaran berhasil diupload. Silahkan Konfirmasi ke admin.", "success")
            return redirect(url_for("checkout_success", order_id=order_id))
        
        flash("Format file tidak didukung. Gunakan JPG / PNG.", "danger")
    return render_template("upload_payment.html", order_id=order_id)

@app.route('/hapus_semua_cart', methods=['POST'])
def hapus_semua_cart():
    if 'cart' in session:
        session.pop('cart')
        flash('Semua produk berhasil dihapus dari keranjang.', 'success')
    return redirect(url_for('cart'))

# ==================== ADMIN ROUTES ====================
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    # Jika sudah login admin, redirect ke dashboard
    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))
    
    # Jika user biasa sudah login, beri pesan
    if session.get("user"):
        flash("Anda sudah login sebagai user biasa.", "info")
        return redirect(url_for("index"))
    
    # Handle POST request (login)
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        
        # Simple hardcoded login (bisa diganti dengan database nanti)
        if username == "admin" and password == "admin123":
            session["admin_logged_in"] = True
            session["admin_name"] = "Administrator"
            flash("Login admin berhasil!", "success")
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Username atau password admin salah.", "danger")
    
    # Render login page untuk GET request
    return render_template("admin/login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    session.pop("admin_name", None)
    flash("Logout admin berhasil.", "info")
    return redirect(url_for("admin_login"))

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Statistik
    cur.execute("SELECT COUNT(*) as total FROM users")
    total_users = cur.fetchone()["total"]
    
    cur.execute("SELECT COUNT(*) as total FROM produk")
    total_products = cur.fetchone()["total"]
    
    cur.execute("SELECT COUNT(*) as total FROM orders")
    total_orders = cur.fetchone()["total"]
    
    cur.execute("SELECT SUM(total_harga) as revenue FROM orders WHERE status = 'delivered'")
    revenue_result = cur.fetchone()
    total_revenue = revenue_result["revenue"] if revenue_result["revenue"] else 0
    
    # Order terbaru
    cur.execute("""
        SELECT o.*, u.name as customer_name 
        FROM orders o 
        JOIN users u ON o.id_user = u.id 
        ORDER BY o.created_at DESC 
        LIMIT 5
    """)
    recent_orders = cur.fetchall()
    
    cur.close()
    db.close()
    
    return render_template("admin/dashboard.html",
                         total_users=total_users,
                         total_products=total_products,
                         total_orders=total_orders,
                         total_revenue=total_revenue,
                         recent_orders=recent_orders,
                         now=datetime.now())

@app.route("/admin/products")
@admin_required
def admin_products():
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Filter
    kategori = request.args.get("kategori")
    search = request.args.get("search")
    
    query = "SELECT * FROM produk WHERE 1=1"
    params = []
    
    if kategori:
        query += " AND kategori = %s"
        params.append(kategori)
    
    if search:
        query += " AND nama LIKE %s"
        params.append(f"%{search}%")
    
    query += " ORDER BY id DESC"
    
    cur.execute(query, tuple(params))
    products = cur.fetchall()
    
    cur.close()
    db.close()
    
    return render_template("admin/products.html", 
                         products=products,
                         now=datetime.now())

@app.route("/admin/products/add", methods=["GET", "POST"])
@admin_required
def admin_add_product():
    if request.method == "POST":
        nama = request.form.get("nama")
        deskripsi = request.form.get("deskripsi")
        harga = request.form.get("harga")
        stok = request.form.get("stok")
        kategori = request.form.get("kategori")
        
        # Handle file upload
        gambar = "default.jpg"
        if "gambar" in request.files:
            file = request.files["gambar"]
            if file.filename != "" and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                ext = filename.rsplit(".", 1)[1].lower()
                new_filename = f"product_{int(datetime.now().timestamp())}.{ext}"
                file_path = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
                file.save(file_path)
                gambar = new_filename
        
        db = get_db()
        cur = db.cursor()
        cur.execute("""
            INSERT INTO produk (nama, deskripsi, harga, stok, kategori, gambar)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (nama, deskripsi, harga, stok, kategori, gambar))
        db.commit()
        cur.close()
        db.close()
        
        flash("Produk berhasil ditambahkan!", "success")
        return redirect(url_for("admin_products"))
    
    return render_template("admin/add_product.html", now=datetime.now())

@app.route("/admin/products/edit/<int:id>", methods=["GET", "POST"])
@admin_required
def admin_edit_product(id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM produk WHERE id = %s", (id,))
    product = cur.fetchone()
    
    if not product:
        cur.close()
        db.close()
        flash("Produk tidak ditemukan.", "danger")
        return redirect(url_for("admin_products"))
    
    if request.method == "POST":
        nama = request.form.get("nama")
        deskripsi = request.form.get("deskripsi")
        harga = request.form.get("harga")
        stok = request.form.get("stok")
        kategori = request.form.get("kategori")
        
        # Handle file upload
        gambar = product["gambar"]
        if "gambar" in request.files:
            file = request.files["gambar"]
            if file.filename != "" and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                ext = filename.rsplit(".", 1)[1].lower()
                new_filename = f"product_{id}_{int(datetime.now().timestamp())}.{ext}"
                file_path = os.path.join(app.config["UPLOAD_FOLDER"], new_filename)
                file.save(file_path)
                gambar = new_filename
        
        cur.execute("""
            UPDATE produk 
            SET nama = %s, deskripsi = %s, harga = %s, stok = %s, kategori = %s, gambar = %s
            WHERE id = %s
        """, (nama, deskripsi, harga, stok, kategori, gambar, id))
        db.commit()
        
        flash("Produk berhasil diperbarui!", "success")
        return redirect(url_for("admin_products"))
    
    cur.close()
    db.close()
    return render_template("admin/edit_product.html", product=product, now=datetime.now())

@app.route("/admin/products/delete/<int:id>", methods=["POST"])
@admin_required
def admin_delete_product(id):
    db = get_db()
    cur = db.cursor()
    cur.execute("DELETE FROM produk WHERE id = %s", (id,))
    db.commit()
    cur.close()
    db.close()
    
    flash("Produk berhasil dihapus!", "success")
    return redirect(url_for("admin_products"))

@app.route("/admin/orders")
@admin_required
def admin_orders():
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Filter status
    status = request.args.get("status")
    
    query = """
        SELECT o.*, u.name as customer_name, u.email
        FROM orders o 
        JOIN users u ON o.id_user = u.id
        WHERE 1=1
    """
    params = []
    
    if status:
        query += " AND o.status = %s"
        params.append(status)
    
    query += " ORDER BY o.created_at DESC"
    
    cur.execute(query, tuple(params))
    orders = cur.fetchall()
    
    cur.close()
    db.close()
    
    return render_template("admin/orders.html", 
                         orders=orders,
                         now=datetime.now())

@app.route("/admin/orders/<int:id>")
@admin_required
def admin_order_detail(id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Order info
    cur.execute("""
        SELECT o.*, u.name, u.email, u.no_wa
        FROM orders o 
        JOIN users u ON o.id_user = u.id
        WHERE o.id = %s
    """, (id,))
    order = cur.fetchone()
    
    if not order:
        cur.close()
        db.close()
        flash("Order tidak ditemukan.", "danger")
        return redirect(url_for("admin_orders"))
    
    # Order items
    cur.execute("""
        SELECT od.*, p.nama, p.gambar
        FROM order_detail od 
        JOIN produk p ON od.id_produk = p.id
        WHERE od.id_order = %s
    """, (id,))
    items = cur.fetchall()
    
    # Payment info
    cur.execute("SELECT * FROM payments WHERE order_id = %s", (id,))
    payment = cur.fetchone()
    
    cur.close()
    db.close()
    
    return render_template("admin/order_detail.html", 
                         order=order, 
                         items=items, 
                         payment=payment,
                         now=datetime.now())

@app.route("/admin/orders/update_status/<int:id>", methods=["POST"])
@admin_required
def admin_update_order_status(id):
    new_status = request.form.get("status")
    
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE orders SET status = %s WHERE id = %s", (new_status, id))
    db.commit()
    cur.close()
    db.close()
    
    flash(f"Status order berhasil diubah menjadi {new_status}.", "success")
    return redirect(url_for("admin_order_detail", id=id))

@app.route("/admin/orders/update_payment/<int:id>", methods=["POST"])
@admin_required
def admin_update_payment_status(id):
    new_status = request.form.get("payment_status")
    
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE payments SET status = %s WHERE order_id = %s", (new_status, id))
    db.commit()
    cur.close()
    db.close()
    
    flash(f"Status pembayaran berhasil diubah menjadi {new_status}.", "success")
    return redirect(url_for("admin_order_detail", id=id))

@app.route("/admin/users")
@admin_required
def admin_users():
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    search = request.args.get("search")
    
    query = "SELECT id, name, email, no_wa, created_at FROM users WHERE 1=1"
    params = []
    
    if search:
        query += " AND (name LIKE %s OR email LIKE %s)"
        params.extend([f"%{search}%", f"%{search}%"])
    
    query += " ORDER BY created_at DESC"
    
    cur.execute(query, tuple(params))
    users = cur.fetchall()
    
    cur.close()
    db.close()
    
    return render_template("admin/users.html", 
                         users=users,
                         now=datetime.now())

@app.route("/admin/reports")
@admin_required
def admin_reports():
    db = get_db()
    cur = db.cursor(dictionary=True)
    
    # Periode filter
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    
    query = """
        SELECT o.*, u.name as customer_name, 
               (SELECT SUM(od.jumlah * od.harga) 
                FROM order_detail od 
                WHERE od.id_order = o.id) as items_total
        FROM orders o 
        JOIN users u ON o.id_user = u.id
        WHERE o.status = 'delivered'
    """
    params = []
    
    if start_date:
        query += " AND DATE(o.created_at) >= %s"
        params.append(start_date)
    
    if end_date:
        query += " AND DATE(o.created_at) <= %s"
        params.append(end_date)
    
    query += " ORDER BY o.created_at DESC"
    
    cur.execute(query, tuple(params))
    orders = cur.fetchall()
    
    # Total penjualan
    total_sales = sum(order["total_harga"] for order in orders)
    
    cur.close()
    db.close()
    
    return render_template("admin/reports.html", 
                         orders=orders, 
                         total_sales=total_sales,
                         start_date=start_date,
                         end_date=end_date,
                         now=datetime.now())

@app.route("/admin-access")
def admin_access():
    """Halaman untuk mengakses admin panel"""
    return render_template("admin_access.html")
# ==================== RUN ====================
if __name__ == "__main__":
    app.run(debug=True, port=5000)