from flask import Flask, jsonify, request
import pymysql
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)

# ================= CORS =================
@app.after_request
def cors(res):
    res.headers.add("Access-Control-Allow-Origin", "*")
    res.headers.add("Access-Control-Allow-Headers", "Content-Type")
    res.headers.add("Access-Control-Allow-Methods", "GET,POST,PUT,DELETE")
    return res

# ================= DATABASE =================
def get_db():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="",
        database="zootypuff",
        cursorclass=pymysql.cursors.DictCursor
    )

@app.route("/")
def api_home():
    return jsonify({
        "message": "Zootypuff API is running",
        "endpoints": [
            "/api/products",
            "/api/products/<id>",
            "/api/auth/login",
            "/api/auth/register",
            "/api/orders?user_id=1"
        ]
    })

# ================= PRODUCTS =================
@app.route("/api/products")
def api_products():
    db = get_db()
    cur = db.cursor()

    kategori = request.args.get("kategori")
    search = request.args.get("search")

    query = "SELECT * FROM produk WHERE 1=1"
    params = []

    if kategori:
        query += " AND kategori=%s"
        params.append(kategori)

    if search:
        query += " AND nama LIKE %s"
        params.append(f"%{search}%")

    query += " ORDER BY id DESC"

    cur.execute(query, params)
    data = cur.fetchall()

    cur.close()
    db.close()
    return jsonify(success=True, products=data)

@app.route("/api/products/<int:id>")
def api_product_detail(id):
    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT * FROM produk WHERE id=%s", (id,))
    product = cur.fetchone()

    cur.close()
    db.close()

    if not product:
        return jsonify(success=False, message="Produk tidak ditemukan"), 404

    return jsonify(success=True, product=product)


# ================= AUTH =================
@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.json
    name = data.get("name")
    email = data.get("email", "").lower()
    password = data.get("password")

    if not all([name, email, password]):
        return jsonify(success=False, message="Data tidak lengkap"), 400

    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT id FROM users WHERE email=%s", (email,))
    if cur.fetchone():
        return jsonify(success=False, message="Email sudah terdaftar"), 400

    hashed = generate_password_hash(password)
    cur.execute("""
        INSERT INTO users (name, email, password, created_at)
        VALUES (%s, %s, %s, NOW())
    """, (name, email, hashed))

    db.commit()
    cur.close()
    db.close()

    return jsonify(success=True, message="Registrasi berhasil")

@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.json
    email = data.get("email", "").lower()
    password = data.get("password")

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT id, name, email, password, photo
        FROM users WHERE email=%s
    """, (email,))
    user = cur.fetchone()

    cur.close()
    db.close()

    if not user or not check_password_hash(user["password"], password):
        return jsonify(success=False, message="Login gagal"), 401

    user.pop("password")
    return jsonify(success=True, user=user)

@app.route("/api/users/<int:id>/password", methods=["PUT"])
def api_update_password(id):
    data = request.json

    old_password = data.get("old_password")
    new_password = data.get("new_password")

    if not old_password or not new_password:
        return jsonify(success=False, message="Password tidak lengkap"), 400

    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT password FROM users WHERE id=%s", (id,))
    user = cur.fetchone()

    if not user or not check_password_hash(user["password"], old_password):
        cur.close()
        db.close()
        return jsonify(success=False, message="Password lama salah"), 401

    new_hash = generate_password_hash(new_password)
    cur.execute("""
        UPDATE users SET password=%s WHERE id=%s
    """, (new_hash, id))

    db.commit()
    cur.close()
    db.close()

    return jsonify(success=True, message="Password berhasil diperbarui")

@app.route("/api/users/<int:id>", methods=["DELETE"])
def api_delete_user(id):
    db = get_db()
    cur = db.cursor()

    # Cek user
    cur.execute("SELECT id FROM users WHERE id=%s", (id,))
    user = cur.fetchone()

    if not user:
        cur.close()
        db.close()
        return jsonify(success=False, message="User tidak ditemukan"), 404

    cur.execute("DELETE FROM users WHERE id=%s", (id,))
    db.commit()

    cur.close()
    db.close()

    return jsonify(success=True, message="User berhasil dihapus")

# ================= CHECKOUT =================
@app.route("/api/checkout", methods=["POST"])
def api_checkout():
    data = request.json

    user_id = data.get("user_id")
    alamat = data.get("alamat")
    phone = data.get("phone")
    shipping = data.get("shipping")
    payment = data.get("payment")
    items = data.get("items", [])

    if not all([user_id, alamat, phone, shipping, payment, items]):
        return jsonify(success=False, message="Data checkout tidak lengkap"), 400

    ongkir = {
        "JNE": 12000,
        "J&T": 14000,
        "SiCepat": 18000,
        "COD": 10000
    }.get(shipping, 0)

    db = get_db()
    cur = db.cursor()

    total = 0
    for item in items:
        cur.execute("SELECT harga FROM produk WHERE id=%s", (item["id"],))
        p = cur.fetchone()
        total += p["harga"] * item["qty"]

    grand_total = total + ongkir

    cur.execute("""
        INSERT INTO orders (id_user, alamat_pengiriman, total_harga, status, created_at)
        VALUES (%s, %s, %s, 'pending', NOW())
    """, (user_id, alamat, grand_total))
    order_id = cur.lastrowid

    cur.execute("""
        INSERT INTO payments (order_id, method, status)
        VALUES (%s, %s, 'pending')
    """, (order_id, payment))

    for item in items:
        cur.execute("""
            INSERT INTO order_detail (id_order, id_produk, jumlah, harga)
            VALUES (%s, %s, %s,
                (SELECT harga FROM produk WHERE id=%s)
            )
        """, (order_id, item["id"], item["qty"], item["id"]))

        cur.execute("""
            UPDATE produk SET stok = stok - %s WHERE id=%s
        """, (item["qty"], item["id"]))

    db.commit()
    cur.close()
    db.close()

    return jsonify(success=True, order_id=order_id)

# ================= ORDERS =================
@app.route("/api/orders")
def api_orders():
    user_id = request.args.get("user_id")
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT * FROM orders
        WHERE id_user=%s
        ORDER BY created_at DESC
    """, (user_id,))
    orders = cur.fetchall()

    cur.close()
    db.close()

    return jsonify(success=True, orders=orders)


# ================= RUN =================
if __name__ == "__main__":
    app.run(debug=True, port=5001)
