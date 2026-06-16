from flask import Flask, render_template, request, jsonify, session, redirect
from datetime import datetime
import sqlite3, os, json

app = Flask(__name__)
app.secret_key = 'fmavn_mesa_partes_2026'
DB = os.path.join(os.path.dirname(__file__), 'instance', 'mesa.db')

# ── BASE DE DATOS ──
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cargo TEXT,
            usuario TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            rol TEXT DEFAULT 'staff'
        );

        CREATE TABLE IF NOT EXISTS mesa_partes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT UNIQUE NOT NULL,
            fecha TEXT NOT NULL,
            remitente TEXT NOT NULL,
            tipo TEXT NOT NULL,
            asunto TEXT NOT NULL,
            destinatario_id INTEGER,
            destinatario_nombre TEXT,
            estado TEXT DEFAULT 'Recibido',
            observaciones TEXT,
            urgencia TEXT DEFAULT 'Normal',
            creado_por TEXT,
            creado_en TEXT,
            atendido_en TEXT
        );

        CREATE TABLE IF NOT EXISTS correspondencia (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT UNIQUE NOT NULL,
            fecha TEXT NOT NULL,
            destinatario TEXT NOT NULL,
            tipo TEXT NOT NULL,
            asunto TEXT NOT NULL,
            medio TEXT DEFAULT 'Físico',
            estado TEXT DEFAULT 'Borrador',
            contenido TEXT,
            observaciones TEXT,
            creado_por TEXT,
            creado_en TEXT
        );

        CREATE TABLE IF NOT EXISTS mensajes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            hora TEXT NOT NULL,
            de_quien TEXT NOT NULL,
            contacto TEXT,
            para_id INTEGER,
            para_nombre TEXT NOT NULL,
            asunto TEXT NOT NULL,
            mensaje TEXT NOT NULL,
            urgencia TEXT DEFAULT 'Normal',
            estado TEXT DEFAULT 'Pendiente',
            leido_en TEXT,
            creado_por TEXT
        );

        CREATE TABLE IF NOT EXISTS plantillas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            tipo TEXT NOT NULL,
            contenido TEXT NOT NULL,
            creado_en TEXT
        );

        INSERT OR IGNORE INTO usuarios (nombre, cargo, usuario, password, rol)
        VALUES
            ('Marco Antonio Mejillones', 'Director Administrativo Financiero', 'marco', 'fmavn2026', 'admin'),
            ('Secretaría', 'Secretaría Académica', 'secretaria', 'fmavn2026', 'staff'),
            ('Isaías Sánchez Yujra', 'Director General', 'director', 'fmavn2026', 'staff');

        INSERT OR IGNORE INTO plantillas (nombre, tipo, contenido, creado_en)
        VALUES
            ('Certificado de Estudios', 'certificado',
             'La Unidad Educativa "Ave María" – Fundación Manos Abiertas Virgen de la Natividad, certifica que el/la estudiante [NOMBRE COMPLETO], con CI [CI], cursó y aprobó el [GRADO] de [NIVEL] durante la gestión [GESTION]. Se expide el presente certificado a solicitud del interesado/a para los fines que considere conveniente.',
             '2026-01-01'),
            ('Constancia de Trabajo', 'constancia',
             'La Unidad Educativa "Ave María" – Fundación Manos Abiertas Virgen de la Natividad, hace constar que [NOMBRE COMPLETO], con CI [CI], presta servicios en esta Unidad Educativa en el cargo de [CARGO], desde el [FECHA INICIO] hasta la fecha, percibiendo un haber mensual de Bs. [MONTO]. Se expide la presente constancia a solicitud del interesado/a.',
             '2026-01-01'),
            ('Circular para Padres', 'circular',
             'Estimados padres de familia y tutores legales:\n\nPor medio de la presente, nos comunicamos con ustedes para informarles que [CONTENIDO].\n\nAgradecemos su comprensión y puntual atención al presente comunicado.\n\nAtentamente,\nDirección General\nUnidad Educativa "Ave María"',
             '2026-01-01');
    ''')
    conn.commit()
    conn.close()

def next_numero(tabla, prefijo):
    conn = get_db()
    year = datetime.now().year
    count = conn.execute(f"SELECT COUNT(*) FROM {tabla} WHERE numero LIKE ?",
                         (f'{prefijo}-{year}-%',)).fetchone()[0]
    conn.close()
    return f"{prefijo}-{year}-{str(count+1).zfill(3)}"

def now_str():
    return datetime.now().strftime('%Y-%m-%d %H:%M')

def today():
    return datetime.now().strftime('%Y-%m-%d')

# ── AUTH ──
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        data = request.get_json()
        conn = get_db()
        user = conn.execute('SELECT * FROM usuarios WHERE usuario=? AND password=?',
                            (data['usuario'], data['password'])).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['user_nombre'] = user['nombre']
            session['user_rol'] = user['rol']
            return jsonify({'ok': True, 'nombre': user['nombre']})
        return jsonify({'ok': False, 'msg': 'Usuario o contraseña incorrectos'})
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated

# ── PRINCIPAL ──
@app.route('/')
@login_required
def index():
    return render_template('index.html',
                           nombre=session.get('user_nombre'),
                           rol=session.get('user_rol'))

# ── API: DASHBOARD ──
@app.route('/api/dashboard')
@login_required
def api_dashboard():
    conn = get_db()
    mp_total = conn.execute('SELECT COUNT(*) FROM mesa_partes').fetchone()[0]
    mp_pendientes = conn.execute("SELECT COUNT(*) FROM mesa_partes WHERE estado IN ('Recibido','En proceso')").fetchone()[0]
    mp_urgentes = conn.execute("SELECT COUNT(*) FROM mesa_partes WHERE urgencia='Urgente' AND estado!='Archivado'").fetchone()[0]
    cs_total = conn.execute('SELECT COUNT(*) FROM correspondencia').fetchone()[0]
    msg_pendientes = conn.execute("SELECT COUNT(*) FROM mensajes WHERE estado='Pendiente'").fetchone()[0]
    msg_urgentes = conn.execute("SELECT COUNT(*) FROM mensajes WHERE urgencia='Urgente' AND estado='Pendiente'").fetchone()[0]

    recientes_mp = conn.execute(
        "SELECT numero, remitente, asunto, estado, urgencia, fecha FROM mesa_partes ORDER BY id DESC LIMIT 5"
    ).fetchall()
    recientes_msg = conn.execute(
        "SELECT de_quien, para_nombre, asunto, urgencia, estado, fecha, hora FROM mensajes ORDER BY id DESC LIMIT 5"
    ).fetchall()
    conn.close()
    return jsonify({
        'mp_total': mp_total, 'mp_pendientes': mp_pendientes, 'mp_urgentes': mp_urgentes,
        'cs_total': cs_total, 'msg_pendientes': msg_pendientes, 'msg_urgentes': msg_urgentes,
        'recientes_mp': [dict(r) for r in recientes_mp],
        'recientes_msg': [dict(r) for r in recientes_msg],
    })

# ── API: MESA DE PARTES ──
@app.route('/api/mesa', methods=['GET'])
@login_required
def api_mesa_list():
    conn = get_db()
    q = request.args.get('q','')
    estado = request.args.get('estado','')
    urgencia = request.args.get('urgencia','')
    sql = "SELECT * FROM mesa_partes WHERE 1=1"
    params = []
    if q:
        sql += " AND (remitente LIKE ? OR asunto LIKE ? OR numero LIKE ?)"
        params += [f'%{q}%',f'%{q}%',f'%{q}%']
    if estado:
        sql += " AND estado=?"; params.append(estado)
    if urgencia:
        sql += " AND urgencia=?"; params.append(urgencia)
    sql += " ORDER BY id DESC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/mesa', methods=['POST'])
@login_required
def api_mesa_create():
    d = request.get_json()
    numero = next_numero('mesa_partes', 'MP')
    conn = get_db()
    conn.execute('''INSERT INTO mesa_partes
        (numero,fecha,remitente,tipo,asunto,destinatario_nombre,estado,urgencia,observaciones,creado_por,creado_en)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
        (numero, d.get('fecha',today()), d['remitente'], d['tipo'], d['asunto'],
         d.get('destinatario',''), d.get('estado','Recibido'), d.get('urgencia','Normal'),
         d.get('observaciones',''), session['user_nombre'], now_str()))
    conn.commit()
    conn.close()
    return jsonify({'ok': True, 'numero': numero})

@app.route('/api/mesa/<int:id>', methods=['PUT'])
@login_required
def api_mesa_update(id):
    d = request.get_json()
    conn = get_db()
    atendido = now_str() if d.get('estado') == 'Atendido' else None
    conn.execute('''UPDATE mesa_partes SET estado=?, observaciones=?, destinatario_nombre=?, atendido_en=?
                    WHERE id=?''',
                 (d.get('estado'), d.get('observaciones'), d.get('destinatario'), atendido, id))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ── API: CORRESPONDENCIA ──
@app.route('/api/correspondencia', methods=['GET'])
@login_required
def api_corr_list():
    conn = get_db()
    q = request.args.get('q','')
    estado = request.args.get('estado','')
    sql = "SELECT * FROM correspondencia WHERE 1=1"
    params = []
    if q:
        sql += " AND (destinatario LIKE ? OR asunto LIKE ? OR numero LIKE ?)"
        params += [f'%{q}%',f'%{q}%',f'%{q}%']
    if estado:
        sql += " AND estado=?"; params.append(estado)
    sql += " ORDER BY id DESC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/correspondencia', methods=['POST'])
@login_required
def api_corr_create():
    d = request.get_json()
    numero = next_numero('correspondencia', 'CS')
    conn = get_db()
    conn.execute('''INSERT INTO correspondencia
        (numero,fecha,destinatario,tipo,asunto,medio,estado,contenido,observaciones,creado_por,creado_en)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
        (numero, d.get('fecha',today()), d['destinatario'], d['tipo'], d['asunto'],
         d.get('medio','Físico'), d.get('estado','Borrador'), d.get('contenido',''),
         d.get('observaciones',''), session['user_nombre'], now_str()))
    conn.commit()
    conn.close()
    return jsonify({'ok': True, 'numero': numero})

@app.route('/api/correspondencia/<int:id>', methods=['PUT'])
@login_required
def api_corr_update(id):
    d = request.get_json()
    conn = get_db()
    conn.execute('UPDATE correspondencia SET estado=?, observaciones=? WHERE id=?',
                 (d.get('estado'), d.get('observaciones'), id))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── API: MENSAJES ──
@app.route('/api/mensajes', methods=['GET'])
@login_required
def api_msg_list():
    conn = get_db()
    estado = request.args.get('estado','')
    para = request.args.get('para','')
    sql = "SELECT * FROM mensajes WHERE 1=1"
    params = []
    if estado:
        sql += " AND estado=?"; params.append(estado)
    if para:
        sql += " AND para_nombre LIKE ?"; params.append(f'%{para}%')
    sql += " ORDER BY id DESC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/mensajes', methods=['POST'])
@login_required
def api_msg_create():
    d = request.get_json()
    now = datetime.now()
    conn = get_db()
    conn.execute('''INSERT INTO mensajes
        (fecha,hora,de_quien,contacto,para_nombre,asunto,mensaje,urgencia,estado,creado_por)
        VALUES (?,?,?,?,?,?,?,?,?,?)''',
        (today(), now.strftime('%H:%M'), d['de_quien'], d.get('contacto',''),
         d['para_nombre'], d['asunto'], d['mensaje'],
         d.get('urgencia','Normal'), 'Pendiente', session['user_nombre']))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/mensajes/<int:id>/leer', methods=['PUT'])
@login_required
def api_msg_leer(id):
    conn = get_db()
    conn.execute("UPDATE mensajes SET estado='Leído', leido_en=? WHERE id=?", (now_str(), id))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/mensajes/<int:id>/atender', methods=['PUT'])
@login_required
def api_msg_atender(id):
    conn = get_db()
    conn.execute("UPDATE mensajes SET estado='Atendido' WHERE id=?", (id,))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── API: PLANTILLAS ──
@app.route('/api/plantillas', methods=['GET'])
@login_required
def api_plantillas():
    conn = get_db()
    rows = conn.execute('SELECT * FROM plantillas').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

# ── USUARIOS ──
@app.route('/api/usuarios', methods=['GET'])
@login_required
def api_usuarios():
    conn = get_db()
    rows = conn.execute('SELECT id, nombre, cargo FROM usuarios').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

if __name__ == '__main__':
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
