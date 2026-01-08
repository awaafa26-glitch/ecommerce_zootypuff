# routes/api_routes.py - Pakai MySQL connector seperti app.py
from flask import Blueprint, request, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from datetime import datetime, timedelta
import uuid
import json

api_bp = Blueprint('api', __name__)

# Helper function untuk koneksi MySQL (sama seperti di app.py)
def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="zootypuff"
    )

# Helper untuk convert hasil query ke dict
def row_to_dict(row, cursor):
    if row is None:
        return None
    columns = [col[0] for col in cursor.description]
    return dict(zip(columns, row))

# ========== AUTHENTICATION ==========
@api_bp.route('/auth/register', methods=['POST'])
def register():
    try:
        data = request.json
        
        # Validasi
        if not data.get('email') or not data.get('password'):
            return jsonify({'success': False, 'error': 'Email dan password diperlukan'}), 400
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # Cek jika email sudah ada
        cursor.execute("SELECT id FROM users WHERE email=%s", (data['email'],))
        if cursor.fetchone():
            cursor.close()
            db.close()
            return jsonify({'success': False, 'error': 'Email sudah terdaftar'}), 400
        
        # Hash password
        hashed_password = generate_password_hash(data['password'])
        
        # Buat user baru
        username = data.get('username', data['email'].split('@')[0])
        
        cursor.execute("""
            INSERT INTO users (name, email, password, created_at)
            VALUES (%s, %s, %s, NOW())
        """, (data.get('name', username), data['email'], hashed_password))
        
        user_id = cursor.lastrowid
        
        db.commit()
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'message': 'Registrasi berhasil',
            'user': {
                'id': user_id,
                'name': data.get('name', username),
                'email': data['email']
            }
        }), 201
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/auth/login', methods=['POST'])
def login():
    try:
        data = request.json
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # Cari user
        cursor.execute("""
            SELECT id, name, email, password 
            FROM users 
            WHERE email=%s
        """, (data.get('email'),))
        
        user = cursor.fetchone()
        cursor.close()
        db.close()
        
        if not user:
            return jsonify({'success': False, 'error': 'Email tidak terdaftar'}), 401
        
        # Verifikasi password
        if not check_password_hash(user['password'], data.get('password', '')):
            return jsonify({'success': False, 'error': 'Password salah'}), 401
        
        # Hapus password dari response
        user.pop('password', None)
        
        return jsonify({
            'success': True,
            'message': 'Login berhasil',
            'user': user
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ========== PRODUCTS ==========
@api_bp.route('/products', methods=['GET'])
def get_products():
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # Filter parameters
        kategori = request.args.get('kategori')
        search = request.args.get('search')
        
        query = "SELECT * FROM produk WHERE 1=1"
        params = []
        
        if kategori:
            query += " AND kategori = %s"
            params.append(kategori)
        
        if search:
            query += " AND nama LIKE %s"
            params.append(f"%{search}%")
        
        query += " ORDER BY id DESC"
        
        cursor.execute(query, tuple(params))
        products = cursor.fetchall()
        
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'products': products,
            'count': len(products)
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/products/<int:product_id>', methods=['GET'])
def get_product(product_id):
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute("SELECT * FROM produk WHERE id=%s", (product_id,))
        product = cursor.fetchone()
        
        cursor.close()
        db.close()
        
        if not product:
            return jsonify({'success': False, 'error': 'Produk tidak ditemukan'}), 404
        
        return jsonify({'success': True, 'product': product}), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/products', methods=['POST'])
def create_product():
    try:
        # Simple admin check (bisa diganti dengan session/JWT nanti)
        admin_token = request.headers.get('X-Admin-Token')
        if admin_token != 'admin123':
            return jsonify({'success': False, 'error': 'Akses ditolak'}), 403
        
        data = request.json
        
        db = get_db()
        cursor = db.cursor()
        
        cursor.execute("""
            INSERT INTO produk (nama, deskripsi, harga, stok, kategori, gambar)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            data['nama'],
            data.get('deskripsi', ''),
            data['harga'],
            data.get('stok', 0),
            data.get('kategori', ''),
            data.get('gambar', 'default.jpg')
        ))
        
        product_id = cursor.lastrowid
        
        db.commit()
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'message': 'Produk berhasil ditambahkan',
            'product_id': product_id
        }), 201
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/products/<int:product_id>', methods=['PUT'])
def update_product(product_id):
    try:
        # Simple admin check
        admin_token = request.headers.get('X-Admin-Token')
        if admin_token != 'admin123':
            return jsonify({'success': False, 'error': 'Akses ditolak'}), 403
        
        data = request.json
        
        db = get_db()
        cursor = db.cursor()
        
        cursor.execute("""
            UPDATE produk 
            SET nama = %s, deskripsi = %s, harga = %s, stok = %s, kategori = %s, gambar = %s
            WHERE id = %s
        """, (
            data.get('nama'),
            data.get('deskripsi'),
            data.get('harga'),
            data.get('stok'),
            data.get('kategori'),
            data.get('gambar'),
            product_id
        ))
        
        db.commit()
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'message': 'Produk berhasil diperbarui'
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/products/<int:product_id>', methods=['DELETE'])
def delete_product(product_id):
    try:
        # Simple admin check
        admin_token = request.headers.get('X-Admin-Token')
        if admin_token != 'admin123':
            return jsonify({'success': False, 'error': 'Akses ditolak'}), 403
        
        db = get_db()
        cursor = db.cursor()
        
        cursor.execute("DELETE FROM produk WHERE id = %s", (product_id,))
        
        db.commit()
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'message': 'Produk berhasil dihapus'
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ========== ORDERS ==========
@api_bp.route('/orders', methods=['POST'])
def create_order():
    try:
        data = request.json
        
        # Validasi
        if not data.get('user_id') or not data.get('items'):
            return jsonify({'success': False, 'error': 'user_id dan items diperlukan'}), 400
        
        user_id = data['user_id']
        items = data['items']
        
        db = get_db()
        cursor = db.cursor()
        
        # Hitung total
        total = 0
        for item in items:
            cursor.execute("SELECT harga FROM produk WHERE id = %s", (item['product_id'],))
            product = cursor.fetchone()
            if product:
                total += product[0] * item['quantity']
        
        # Buat order
        cursor.execute("""
            INSERT INTO orders (id_user, alamat_pengiriman, total_harga, status, created_at)
            VALUES (%s, %s, %s, 'pending', NOW())
        """, (
            user_id,
            data.get('shipping_address', ''),
            total
        ))
        
        order_id = cursor.lastrowid
        
        # Tambah order detail
        for item in items:
            cursor.execute("""
                INSERT INTO order_detail (id_order, id_produk, jumlah, harga)
                VALUES (%s, %s, %s, (SELECT harga FROM produk WHERE id = %s))
            """, (
                order_id,
                item['product_id'],
                item['quantity'],
                item['product_id']
            ))
            
            # Kurangi stok
            cursor.execute("""
                UPDATE produk 
                SET stok = stok - %s 
                WHERE id = %s
            """, (item['quantity'], item['product_id']))
        
        # Tambah payment
        cursor.execute("""
            INSERT INTO payments (order_id, method, status)
            VALUES (%s, %s, 'pending')
        """, (order_id, data.get('payment_method', 'transfer')))
        
        db.commit()
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'message': 'Order berhasil dibuat',
            'order_id': order_id
        }), 201
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/orders', methods=['GET'])
def get_orders():
    try:
        user_id = request.args.get('user_id', type=int)
        
        if not user_id:
            return jsonify({'success': False, 'error': 'user_id diperlukan'}), 400
        
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute("""
            SELECT o.*, u.name as customer_name 
            FROM orders o 
            JOIN users u ON o.id_user = u.id 
            WHERE o.id_user = %s 
            ORDER BY o.created_at DESC
        """, (user_id,))
        
        orders = cursor.fetchall()
        
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'orders': orders,
            'count': len(orders)
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/orders/<int:order_id>', methods=['GET'])
def get_order(order_id):
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        # Get order info
        cursor.execute("""
            SELECT o.*, u.name, u.email 
            FROM orders o 
            JOIN users u ON o.id_user = u.id 
            WHERE o.id = %s
        """, (order_id,))
        order = cursor.fetchone()
        
        if not order:
            cursor.close()
            db.close()
            return jsonify({'success': False, 'error': 'Order tidak ditemukan'}), 404
        
        # Get order items
        cursor.execute("""
            SELECT od.*, p.nama, p.gambar 
            FROM order_detail od 
            JOIN produk p ON od.id_produk = p.id 
            WHERE od.id_order = %s
        """, (order_id,))
        items = cursor.fetchall()
        
        cursor.close()
        db.close()
        
        order['items'] = items
        
        return jsonify({
            'success': True,
            'order': order
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ========== USER PROFILE ==========
@api_bp.route('/users/<int:user_id>', methods=['GET'])
def get_user(user_id):
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute("""
            SELECT id, name, email, no_wa, photo, created_at 
            FROM users 
            WHERE id = %s
        """, (user_id,))
        
        user = cursor.fetchone()
        
        cursor.close()
        db.close()
        
        if not user:
            return jsonify({'success': False, 'error': 'User tidak ditemukan'}), 404
        
        return jsonify({'success': True, 'user': user}), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/users/<int:user_id>', methods=['PUT'])
def update_user(user_id):
    try:
        data = request.json
        
        db = get_db()
        cursor = db.cursor()
        
        cursor.execute("""
            UPDATE users 
            SET name = %s, no_wa = %s 
            WHERE id = %s
        """, (
            data.get('name'),
            data.get('phone'),
            user_id
        ))
        
        db.commit()
        cursor.close()
        db.close()
        
        return jsonify({
            'success': True,
            'message': 'Profil berhasil diperbarui'
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ========== TEST ENDPOINT ==========
@api_bp.route('/test', methods=['GET'])
def test():
    return jsonify({
        'success': True,
        'message': 'API is working!',
        'timestamp': datetime.now().isoformat(),
        'database': 'zootypuff'
    })

@api_bp.route('/test/db', methods=['GET'])
def test_db():
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()
        
        cursor.close()
        db.close()
        
        table_names = [list(table.values())[0] for table in tables]
        
        return jsonify({
            'success': True,
            'message': 'Database connected',
            'tables': table_names,
            'count': len(table_names)
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500