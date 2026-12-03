import os
import sqlite3
from datetime import date
from flask import g
from werkzeug.security import generate_password_hash

from storage import db_path

DB_PATH = db_path()

# Tipos de carrocería para la silueta de la Inspección visual (Paso 2 de
# Toma y tasación) y para el alta en Stock -- son los 6 tipos que tienen
# silueta dibujada; el agenciero elige a mano la más parecida (pedido de
# Daniel 22/09/2026: "que muestre la silueta de la versión del vehículo a
# inspeccionar"). Compartida acá (en vez de en routes/tomas.py) para que
# routes/stock.py la pueda importar sin depender de routes/tomas.py.
TIPOS_CARROCERIA = [
    ("hatchback", "Hatchback"),
    ("sedan", "Sedán"),
    ("suv", "SUV / Crossover"),
    ("pickup", "Pickup (doble cabina)"),
    ("furgon_kangoo", "Furgón/utilitario chico (tipo Kangoo, Partner, Berlingo)"),
    ("furgon_trafic", "Furgón grande (tipo Trafic, Master, Sprinter)"),
    # Sumados 22/09/2026 a pedido de Daniel, con siluetas propias (no son
    # una aproximación con otro tipo).
    ("coupe", "Coupé (2 puertas deportivo)"),
    ("pickup_simple", "Pickup cabina simple"),
    ("minivan", "Minivan / Monovolumen"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    nombre TEXT,
    agencia_nombre TEXT,
    is_admin INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS vehiculos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    marca TEXT NOT NULL,
    modelo TEXT NOT NULL,
    version TEXT,
    anio INTEGER,
    km INTEGER,
    combustible TEXT,
    caja TEXT,
    color TEXT,
    dominio TEXT,
    estado TEXT NOT NULL DEFAULT 'disponible',
    equipamiento TEXT,
    observaciones TEXT,
    documentacion TEXT,
    valor_compra REAL DEFAULT 0,
    gastos REAL DEFAULT 0,
    valor_publicado REAL DEFAULT 0,
    valor_vendido REAL,
    fecha_ingreso TEXT DEFAULT (date('now')),
    fecha_venta TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS vehiculo_fotos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehiculo_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    orden INTEGER DEFAULT 0,
    FOREIGN KEY (vehiculo_id) REFERENCES vehiculos(id)
);

-- Gastos / reparaciones cargados de a uno sobre un vehículo ya en Stock (18/10/2026).
-- vehiculos.gastos sigue siendo el total: cada alta/baja lo suma/resta.
CREATE TABLE IF NOT EXISTS vehiculo_gastos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehiculo_id INTEGER NOT NULL,
    agencia_id INTEGER NOT NULL,
    concepto TEXT NOT NULL,
    monto REAL NOT NULL,
    fecha TEXT,
    proveedor TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_vehiculo_gastos_veh ON vehiculo_gastos (vehiculo_id);

CREATE TABLE IF NOT EXISTS pedidos_clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_nombre TEXT NOT NULL,
    telefono TEXT,
    marca TEXT,
    modelo TEXT,
    version TEXT,
    anio_desde INTEGER,
    anio_hasta INTEGER,
    precio_maximo REAL,
    forma_pago TEXT,
    estado TEXT DEFAULT 'buscando',
    observaciones TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS precios_base (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    marca TEXT NOT NULL,
    modelo TEXT NOT NULL,
    version TEXT NOT NULL,
    anio INTEGER NOT NULL,
    precio_referencia REAL NOT NULL,
    fuente TEXT DEFAULT 'Lista',
    fecha_actualizacion TEXT DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS tomas_vehiculo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehiculo_id INTEGER,
    marca TEXT,
    modelo TEXT,
    version TEXT,
    anio INTEGER,
    evaluador TEXT,
    motor TEXT,
    caja TEXT,
    embrague TEXT,
    frenos TEXT,
    suspension TEXT,
    direccion TEXT,
    interior TEXT,
    tapizados TEXT,
    cubiertas TEXT,
    electricidad TEXT,
    aire_acondicionado TEXT,
    documentacion TEXT,
    observaciones TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (vehiculo_id) REFERENCES vehiculos(id)
);

CREATE TABLE IF NOT EXISTS inspeccion_visual (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    toma_id INTEGER,
    vista TEXT NOT NULL,
    imagen_url TEXT,
    FOREIGN KEY (toma_id) REFERENCES tomas_vehiculo(id)
);

CREATE TABLE IF NOT EXISTS inspeccion_marcadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inspeccion_visual_id INTEGER NOT NULL,
    pos_x REAL,
    pos_y REAL,
    tipo TEXT,
    gravedad TEXT,
    descripcion TEXT,
    foto_url TEXT,
    FOREIGN KEY (inspeccion_visual_id) REFERENCES inspeccion_visual(id)
);

CREATE TABLE IF NOT EXISTS tasaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    marca TEXT,
    modelo TEXT,
    version TEXT,
    anio INTEGER,
    valor_referencia REAL,
    estado_mecanico TEXT,
    estado_estetico TEXT,
    gastos_estimados REAL,
    precio_max_recomendado REAL,
    riesgo TEXT,
    margen_esperado REAL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS financiaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehiculo_id INTEGER,
    cliente_nombre TEXT NOT NULL,
    cliente_telefono TEXT,
    precio_venta REAL,
    anticipo REAL DEFAULT 0,
    monto_financiado REAL NOT NULL,
    tasa_interes_mensual REAL NOT NULL DEFAULT 0,
    tasa_interes_punitorio REAL NOT NULL DEFAULT 0,
    metodo_interes TEXT NOT NULL DEFAULT 'frances',
    periodicidad TEXT NOT NULL DEFAULT 'mensual',
    plazo_meses INTEGER NOT NULL DEFAULT 0,
    cantidad_cuotas INTEGER NOT NULL,
    valor_cuota REAL NOT NULL,
    fecha_inicio TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'activo',
    observaciones TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (vehiculo_id) REFERENCES vehiculos(id)
);

CREATE TABLE IF NOT EXISTS financiacion_cuotas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    financiacion_id INTEGER NOT NULL,
    numero INTEGER NOT NULL,
    fecha_vencimiento TEXT,
    monto REAL NOT NULL,
    monto_pagado REAL NOT NULL DEFAULT 0,
    fecha_pago TEXT,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    FOREIGN KEY (financiacion_id) REFERENCES financiaciones(id)
);

CREATE TABLE IF NOT EXISTS garantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    financiacion_id INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    dni TEXT,
    telefono TEXT,
    domicilio TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (financiacion_id) REFERENCES financiaciones(id)
);

CREATE TABLE IF NOT EXISTS ventas (
    -- Venta directa desde Stock, SIN financiación (19/09/2026). Una fila
    -- por operación: nace como 'senado' cuando se recibe una seña, pasa a
    -- 'cerrada' al cerrar la venta, a 'cancelada' si se cae, o a
    -- 'convertida' si la seña se pasó a un plan de Financiación propia
    -- (la seña sigue viviendo en el plan). Una venta
    -- de contado puede nacer directo 'cerrada' (sin seña previa).
    -- efectivo_cobrado = TODO el efectivo que entró (seña INCLUIDA): la
    -- seña es solo la parte que llegó antes, nunca se suma aparte.
    -- Identidad: precio_venta = permuta_valor + efectivo_cobrado.
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agencia_id INTEGER,
    vehiculo_id INTEGER NOT NULL,
    estado TEXT NOT NULL DEFAULT 'senado',
    estado_previo TEXT,
    cliente_nombre TEXT,
    cliente_telefono TEXT,
    precio_venta REAL,
    sena REAL DEFAULT 0,
    fecha_sena TEXT,
    permuta_tasacion_id INTEGER,
    permuta_valor REAL,
    permuta_descripcion TEXT,
    efectivo_cobrado REAL,
    fecha_venta TEXT,
    observaciones TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (vehiculo_id) REFERENCES vehiculos(id)
);

CREATE TABLE IF NOT EXISTS red_publicaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agencia_nombre TEXT NOT NULL,
    tipo TEXT NOT NULL,
    marca TEXT,
    modelo TEXT,
    version TEXT,
    anio INTEGER,
    precio REAL,
    descripcion TEXT,
    contacto TEXT,
    estado TEXT DEFAULT 'activo',
    created_at TEXT DEFAULT (datetime('now'))
);

-- Sub Red (10/11/2026): cada agencia arma su red a gusto, sin grupos ni
-- invitaciones. `red_publicaciones.visibilidad` = 'todos' (Toda la red) o
-- 'solo' (Solo estas agencias: las de `red_destinos`). `red_bloqueos` =
-- "No compartir con": agencias a las que NO se les muestra nada de lo que
-- publica `agencia_id` (aplica a todas sus publicaciones).
CREATE TABLE IF NOT EXISTS red_destinos (
    publicacion_id INTEGER NOT NULL,
    agencia_id INTEGER NOT NULL,
    UNIQUE (publicacion_id, agencia_id)
);
-- Prospectos (10/11/2026): agencias a las que se les ofrece Agencieros, para
-- contactarlas de a una por WhatsApp desde el Panel. Los datos NO viven en el
-- código: se cargan desde el Panel con «Importar CSV».
CREATE TABLE IF NOT EXISTS prospectos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agencia TEXT,
    contacto TEXT,
    whatsapp TEXT,
    ciudad TEXT,
    provincia TEXT,
    grupo TEXT,
    estado TEXT NOT NULL DEFAULT 'nuevo',
    fecha_contacto TEXT,
    notas TEXT,
    mail TEXT,
    instagram TEXT,
    link TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS prospectos_config (
    clave TEXT PRIMARY KEY,
    valor TEXT
);

CREATE TABLE IF NOT EXISTS red_bloqueos (
    agencia_id INTEGER NOT NULL,
    bloqueada_id INTEGER NOT NULL,
    UNIQUE (agencia_id, bloqueada_id)
);

-- Admin (17/09/2026): datos de perfil de la agencia -- logo, nombre
-- comercial, dirección, teléfono y redes -- para usar en lo que mira el
-- cliente final (ficha comercial) y más adelante en cualquier otro lugar
-- de cara al público. Fila única (id fijo = 1), no hay multi-agencia
-- todavía. `telefono` va en formato listo para wa.me (solo dígitos, con
-- 549 adelante) -- se explica en el propio formulario de Admin.
CREATE TABLE IF NOT EXISTS agencia_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nombre_agencia TEXT,
    logo_url TEXT,
    direccion TEXT,
    telefono TEXT,
    instagram TEXT,
    facebook TEXT,
    sitio_web TEXT,
    updated_at TEXT DEFAULT (datetime('now'))
);

-- Red de Agencieros multi-tenant (18/09/2026): cada agencia que se
-- registra es una cuenta real, con su propio login y su propia copia de
-- toda la app (Stock, Financiación, Tomas, etc. separados por
-- `agencia_id` en cada tabla de negocio -- ver las migraciones
-- `_migrar_multi_tenant_*` más abajo). Auth simple (registro + login +
-- validación por mail con código de 6 dígitos vía Resend) -- sin cobro
-- todavía, eso queda para cuando se definan los planes de suscripción
-- (pendiente 🔴 aparte).
CREATE TABLE IF NOT EXISTS agencias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_agencia TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    telefono TEXT,
    email_verificado INTEGER DEFAULT 0,
    activo INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Administradores de la plataforma AGENCIEROS (28/09/2026): separados de
-- las agencias. No tienen stock ni datos de negocio propios; solo entran al
-- Panel de Agencias, la conexión con MercadoLibre, la Consulta de precios y
-- la moderación de la Red. Se crean desde variables de entorno
-- (SUPERADMIN_EMAIL / SUPERADMIN_PASSWORD) o con `python crear_superadmin.py`.
CREATE TABLE IF NOT EXISTS plataforma_admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    nombre TEXT,
    activo INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Registro de consultas de precios por agencia (28/09/2026): para medir
-- desde el Panel de Agencias si cada agencia usa la consulta.
-- encontrado = 1 si eligió una versión de la lista, 0 si buscó un vehículo
-- que no está en la lista ("Buscar igual").
CREATE TABLE IF NOT EXISTS consultas_precios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agencia_id INTEGER NOT NULL,
    anio TEXT,
    marca TEXT,
    modelo TEXT,
    version TEXT,
    encontrado INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_consultas_precios_agencia ON consultas_precios (agencia_id, created_at);

-- Consultas y avisos de las agencias al administrador (28/09/2026), ej.
-- "no encuentro este precio" o "este valor está distorsionado". Al crearse
-- le llega a Daniel un mail + push (utils/notificaciones.py).
CREATE TABLE IF NOT EXISTS mensajes_admin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agencia_id INTEGER NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'consulta',
    anio TEXT,
    vehiculo TEXT,
    mensaje TEXT NOT NULL,
    leido INTEGER DEFAULT 0,
    respondida INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS verificacion_codigos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agencia_id INTEGER NOT NULL,
    codigo TEXT NOT NULL,
    expira_at TEXT NOT NULL,
    usado INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);
"""

# Datos de ejemplo para que la app se pueda probar de entrada.
# Mismos modelos que aparecen en el prototipo visual de referencia.
_SEED_PRECIOS = [
    # marca, modelo, version, anio, precio_referencia
    ("Toyota", "Hilux", "4x4 SRV", 2023, 46200000),
    ("Toyota", "Hilux", "4x4 SRV", 2022, 39800000),
    ("Toyota", "Hilux", "4x4 SRV", 2021, 32500000),
    ("Toyota", "Hilux", "4x4 SRV", 2020, 27900000),
    ("Toyota", "Hilux", "4x4 SRV", 2019, 24100000),
    ("Chevrolet", "Onix", "LTZ", 2023, 21500000),
    ("Chevrolet", "Onix", "LTZ", 2022, 18200000),
    ("Chevrolet", "Onix", "LTZ", 2021, 16400000),
    ("Chevrolet", "Onix", "LTZ", 2020, 14800000),
    ("Volkswagen", "Amarok", "V6 Highline", 2023, 41000000),
    ("Volkswagen", "Amarok", "V6 Highline", 2022, 34500000),
    ("Volkswagen", "Amarok", "V6 Highline", 2021, 31200000),
    ("Volkswagen", "Amarok", "V6 Highline", 2020, 28900000),
    ("Ford", "Focus", "SE", 2019, 14300000),
    ("Ford", "Focus", "SE", 2018, 12700000),
    ("Ford", "Focus", "SE", 2017, 11200000),
    ("Renault", "Duster", "Privilege", 2023, 24800000),
    ("Renault", "Duster", "Privilege", 2022, 21100000),
    ("Renault", "Duster", "Privilege", 2021, 18600000),
    ("Renault", "Duster", "Privilege", 2020, 16400000),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _migrar_vehiculos(conn):
    """Agrega a `vehiculos` las columnas que necesita la sincronización con
    STOCK, sin tocar bases ya existentes (ALTER TABLE solo si falta la
    columna)."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(vehiculos)")}
    nuevas_columnas = {
        "carpeta_stock": "TEXT",
        "ubicacion": "TEXT",
        "condiciones_pago": "TEXT",
        "estado_general": "TEXT",
        # Para un vehículo "Por ingresar": quién lo entrega (proveedor,
        # cliente, otra agencia, etc.) y la fecha en la que se estima que
        # va a ingresar físicamente — distinta de `fecha_ingreso`, que es la
        # fecha real en la que se cargó el vehículo (pedido de Daniel
        # 15/09/2026, continuación 24).
        "entrega_quien": "TEXT",
        "fecha_ingreso_estimada": "TEXT",
        # Si el vehículo es propio de la agencia o está en consignación (lo
        # entregó un tercero para vender, sin ser todavía de la agencia) —
        # cuando es consignación, se guarda además quién lo dejó (nombre y
        # teléfono) para poder ubicarlo (pedido de Daniel 15/09/2026,
        # continuación 25).
        "propiedad": "TEXT DEFAULT 'propio'",
        "consignante_nombre": "TEXT",
        "consignante_telefono": "TEXT",
        # Tipo de carrocería (silueta que se usa en la Inspección visual de
        # la Toma) -- ver TIPOS_CARROCERIA más arriba.
        "tipo_carroceria": "TEXT",
    }
    for columna, tipo in nuevas_columnas.items():
        if columna not in columnas_actuales:
            conn.execute(f"ALTER TABLE vehiculos ADD COLUMN {columna} {tipo}")

    # Único índice: una carpeta de STOCK no puede mapear a más de un vehículo.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_vehiculos_carpeta_stock "
        "ON vehiculos(carpeta_stock) WHERE carpeta_stock IS NOT NULL"
    )


def _migrar_pedidos(conn):
    """Agrega a `pedidos_clientes` los campos de financiación (efectivo /
    cuota) y los del vehículo que el cliente ofrece en permuta, sin tocar
    bases ya existentes."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(pedidos_clientes)")}
    nuevas_columnas = {
        "efectivo_disponible": "REAL",
        "cuota_maxima": "REAL",
        "permuta_marca": "TEXT",
        "permuta_modelo": "TEXT",
        "permuta_version": "TEXT",
        "permuta_anio": "INTEGER",
        "permuta_km": "INTEGER",
        "permuta_combustible": "TEXT",
        "permuta_caja": "TEXT",
        "permuta_color": "TEXT",
        "permuta_observaciones": "TEXT",
    }
    for columna, tipo in nuevas_columnas.items():
        if columna not in columnas_actuales:
            conn.execute(f"ALTER TABLE pedidos_clientes ADD COLUMN {columna} {tipo}")


def _migrar_tomas_costos(conn):
    """Agrega a `tomas_vehiculo` un costo estimado de reparación por cada
    uno de los 12 puntos técnicos evaluados (motor, caja, tapizados, etc.),
    para poder sumarlos y sugerir los gastos de reparación en el paso de
    Tasación, sin tocar bases existentes."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(tomas_vehiculo)")}
    puntos = [
        "motor", "caja", "embrague", "frenos", "suspension", "direccion", "interior",
        "tapizados", "cubiertas", "electricidad", "aire_acondicionado", "documentacion",
    ]
    for codigo in puntos:
        columna = f"costo_{codigo}"
        if columna not in columnas_actuales:
            conn.execute(f"ALTER TABLE tomas_vehiculo ADD COLUMN {columna} REAL")


def _migrar_tomas_comentarios(conn):
    """Agrega a `tomas_vehiculo` un comentario de texto libre por cada uno
    de los 12 puntos técnicos (en qué consiste la reparación, no solo
    cuánto cuesta), pedido en la charla del 14/09/2026. Mismos 12 códigos
    que _migrar_tomas_costos — si más adelante se amplía la lista de
    puntos, hay que sumar sus columnas costo_/comentario_ acá también."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(tomas_vehiculo)")}
    puntos = [
        "motor", "caja", "embrague", "frenos", "suspension", "direccion", "interior",
        "tapizados", "cubiertas", "electricidad", "aire_acondicionado", "documentacion",
    ]
    for codigo in puntos:
        columna = f"comentario_{codigo}"
        if columna not in columnas_actuales:
            conn.execute(f"ALTER TABLE tomas_vehiculo ADD COLUMN {columna} TEXT")


def _migrar_inspeccion_marcadores(conn):
    """Agrega el costo estimado de reparación de cada daño marcado en la
    Inspección visual, para poder sumarlos y sugerir los gastos de
    reparación en el paso de Tasación."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(inspeccion_marcadores)")}
    if "costo_reparacion" not in columnas_actuales:
        conn.execute("ALTER TABLE inspeccion_marcadores ADD COLUMN costo_reparacion REAL")


def _migrar_tomas_tipo_carroceria(conn):
    """Agrega a `tomas_vehiculo` el tipo de carrocería (Hatchback/Sedán/SUV/
    Pickup/Furgón chico/Furgón grande), elegido a mano por el agenciero en
    el Paso 1 -- se usa para mostrar la silueta correcta en la Inspección
    visual del Paso 2, en vez de exigir subir una foto de cada vista antes
    de poder marcar daños (pedido de Daniel 22/09/2026)."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(tomas_vehiculo)")}
    if "tipo_carroceria" not in columnas_actuales:
        conn.execute("ALTER TABLE tomas_vehiculo ADD COLUMN tipo_carroceria TEXT")


def _migrar_web_agencia(conn):
    """Web propia por agencia (19/10/2026): agencias.web_slug (link
    /a/<slug>), agencias.web_activa (opt-in) y vehiculos.web_visible (1 = se
    muestra en la web si está disponible)."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(agencias)")}
    if "web_slug" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN web_slug TEXT")
    if "web_activa" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN web_activa INTEGER NOT NULL DEFAULT 0")
    if "web_color" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN web_color TEXT")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_agencias_web_slug ON agencias(web_slug) WHERE web_slug IS NOT NULL")
    vcols = {r[1] for r in conn.execute("PRAGMA table_info(vehiculos)")}
    if "web_visible" not in vcols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN web_visible INTEGER NOT NULL DEFAULT 1")
    if "web_destacado" not in vcols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN web_destacado INTEGER NOT NULL DEFAULT 0")
    # Consultas que llegan desde la web pública ("Compramos tu auto").
    conn.execute("""CREATE TABLE IF NOT EXISTS web_consultas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agencia_id INTEGER NOT NULL,
        tipo TEXT NOT NULL DEFAULT 'compramos',
        nombre TEXT, telefono TEXT, marca TEXT, modelo TEXT, anio INTEGER, km INTEGER, comentario TEXT,
        estado TEXT NOT NULL DEFAULT 'nuevo',
        ip TEXT,
        created_at TEXT DEFAULT (datetime('now')))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_web_consultas_ag ON web_consultas(agencia_id, estado)")
    # 05/11/2026: bandeja propia. Origen (form / wa_ficha / wa_web), auto consultado,
    # nota y fecha de seguimiento. Estados: nuevo, contactado, seguimiento, cerrado.
    wccols = {r[1] for r in conn.execute("PRAGMA table_info(web_consultas)")}
    for _col, _ddl in (("vehiculo_id", "INTEGER"), ("vehiculo_txt", "TEXT"), ("origen", "TEXT"),
                       ("nota", "TEXT"), ("seguimiento", "TEXT"), ("updated_at", "TEXT"),
                       ("detalle", "TEXT")):
        if _col not in wccols:
            conn.execute(f"ALTER TABLE web_consultas ADD COLUMN {_col} {_ddl}")
    conn.execute("UPDATE web_consultas SET estado = 'contactado' WHERE estado = 'atendido'")
    conn.execute("UPDATE web_consultas SET origen = 'form' WHERE origen IS NULL AND tipo = 'compramos'")
    if "web_ocultar_precio" not in vcols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN web_ocultar_precio INTEGER NOT NULL DEFAULT 0")
    # 03/12/2026: entrega y cuota "desde" cargadas a mano en el auto, para
    # publicar financiaciones de terceros (Prendo, De Creditos...) sin decir
    # los meses. Si están, mandan sobre el plan de Financiación → Planes.
    for _col in ("pub_entrega", "pub_cuota_desde"):
        if _col not in vcols:
            conn.execute(f"ALTER TABLE vehiculos ADD COLUMN {_col} REAL")
    # 05/11/2026: qué vende la agencia (usados / 0km / ambos) y baja de precio
    # para los accesos rápidos "Bajaron de precio" de la web.
    if "web_vende" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN web_vende TEXT")
    # 09/11/2026: encabezado de la web con logo y nombre, o solo el logo (para logos que ya dicen el nombre).
    if "web_encabezado" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN web_encabezado TEXT")
        # Italia Automotores (agencia de Daniel) pidió solo el logo.
        conn.execute("UPDATE agencias SET web_encabezado = 'solo_logo' WHERE id = ?",
                     (int(os.environ.get("STOCK_SYNC_AGENCIA_ID", "1")),))
    if "precio_anterior" not in vcols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN precio_anterior REAL")
    if "precio_baja_fecha" not in vcols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN precio_baja_fecha TEXT")
    # 10/11/2026: unidad compartida en la Red de Promotores (app aparte).
    if "red_promotores" not in vcols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN red_promotores INTEGER NOT NULL DEFAULT 0")


def _migrar_demo(conn):
    """Agencia demo (06/10/2026): `es_demo` = 1 la agencia demo, 2 las agencias
    ficticias de su Red; `demo_reset_at` = día (Argentina) del último reinicio."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(agencias)")}
    if "es_demo" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN es_demo INTEGER NOT NULL DEFAULT 0")
    if "demo_reset_at" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN demo_reset_at TEXT")
    # 08/10/2026: la demo pasó a ser solo por invitación (link con código).
    if "demo_codigo" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN demo_codigo TEXT")
    # Agencias que se registraron con link de invitación a la demo (vs. landing).
    if "origen" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN origen TEXT")
    if "origen_codigo" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN origen_codigo TEXT")
    if "demo_ultimo_ingreso" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN demo_ultimo_ingreso TEXT")


def _migrar_financiaciones(conn):
    """Agrega a `financiaciones` el método de interés (francés / interés
    simple), la periodicidad de cobro (mensual / semanal) y el plazo en
    meses usado para calcular la cuota, pedidos por Daniel el 14/09/2026
    para poder elegir por plan — sin tocar bases ya creadas con la versión
    anterior de la tabla (solo monto financiado mensual, francés).

    17/09/2026: se suma `tasa_interes_punitorio` -- % que se acumula cada
    30 días de atraso sobre una cuota vencida (ej. 10% fijo cada 30 días,
    el criterio real que ya usa Daniel), para que la app pueda sugerir el
    monto a cobrar en vez de calcularlo a mano."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(financiaciones)")}
    nuevas_columnas = {
        "metodo_interes": "TEXT NOT NULL DEFAULT 'frances'",
        "periodicidad": "TEXT NOT NULL DEFAULT 'mensual'",
        "plazo_meses": "INTEGER NOT NULL DEFAULT 0",
        "tasa_interes_punitorio": "REAL NOT NULL DEFAULT 0",
        # 06/10/2026: datos del comprador editables en el trámite de firma.
        "cliente_dni": "TEXT",
        "cliente_domicilio": "TEXT",
    }
    for columna, tipo in nuevas_columnas.items():
        if columna not in columnas_actuales:
            conn.execute(f"ALTER TABLE financiaciones ADD COLUMN {columna} {tipo}")
    # Planes creados antes de este cambio no tenían plazo_meses guardado —
    # lo completamos con cantidad_cuotas (mismo valor cuando eran mensuales).
    conn.execute("UPDATE financiaciones SET plazo_meses = cantidad_cuotas WHERE plazo_meses = 0")


def _migrar_tasaciones(conn):
    """Vincula `tasaciones` con la Toma de la que surgió (flujo unificado
    Toma → Fotos/Inspección visual → Tasación), sin tocar bases existentes."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(tasaciones)")}
    if "toma_id" not in columnas_actuales:
        conn.execute("ALTER TABLE tasaciones ADD COLUMN toma_id INTEGER REFERENCES tomas_vehiculo(id)")


def _migrar_deudas_toma(conn):
    """Deudas del vehículo en la Toma (12/11/2026, pedido de Daniel): patentes y
    multas verificadas en los portales oficiales (con captcha, a mano). El total
    con deuda se descuenta del valor de toma en la Tasación; `tasaciones.deudas`
    guarda lo descontado en esa tasación puntual."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tomas_vehiculo)")}
    for nombre, tipo in (("dominio", "TEXT"), ("deuda_pat_estado", "TEXT"), ("deuda_pat_monto", "REAL"),
                         ("deuda_mul_estado", "TEXT"), ("deuda_mul_monto", "REAL"),
                         ("deuda_nota", "TEXT"), ("deuda_fecha", "TEXT")):
        if nombre not in cols:
            conn.execute(f"ALTER TABLE tomas_vehiculo ADD COLUMN {nombre} {tipo}")
    tcols = {r[1] for r in conn.execute("PRAGMA table_info(tasaciones)")}
    if "deudas" not in tcols:
        conn.execute("ALTER TABLE tasaciones ADD COLUMN deudas REAL")


def _migrar_red_publicaciones(conn):
    """Agrega el kilometraje a `red_publicaciones` — para que el buscador
    combinado de Stock (ver buscador.py) pueda filtrar por Km también en
    las publicaciones de la Red de Agencieros, no solo en el stock propio.
    Pedido de Daniel 15/09/2026 (continuación 18)."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(red_publicaciones)")}
    if "km" not in columnas_actuales:
        conn.execute("ALTER TABLE red_publicaciones ADD COLUMN km INTEGER")


def _migrar_tomas_checklist_ampliado(conn):
    """Amplía el checklist de la Toma técnica (Paso 1) de 12 a 44 puntos,
    15/09/2026, a partir de la planilla física de peritaje (SAKURA) que
    compartió Daniel: se agregan las columnas base (calificación),
    costo_<codigo> y comentario_<codigo> de cada punto nuevo, y se separa
    "cubiertas" en 5 puntos (uno por posición + auxilio). No se toca ni se
    borra ninguna columna existente — los 11 puntos que ya estaban (todos
    menos "cubiertas", que queda huérfana pero sin borrar por las tomas ya
    cargadas) siguen igual. También se agregan dos campos de texto libre
    nuevos: código de falla/testigo en tablero y último service realizado."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(tomas_vehiculo)")}
    puntos_nuevos = [
        # Mecánica y carrocería (7 nuevos — el resto de este grupo ya existía)
        "distribucion", "tren_delantero", "linea_escape", "chapa", "pintura", "habitaculo", "bateria",
        # Cubiertas (reemplaza al punto único "cubiertas", que queda sin usar)
        "cubierta_del_der", "cubierta_del_izq", "cubierta_tras_der", "cubierta_tras_izq", "cubierta_auxilio",
        # Accesorios y equipamiento (todos nuevos)
        "luces", "levantavidrios", "espejos_electricos", "techo_corredizo", "limpia_parabrisas", "parabrisas",
        "luneta_termica", "cierre_electrico", "reg_altura_faros", "calefactor", "computadora_reloj",
        "control_satelital", "parlantes", "cinturones_seguridad", "criket", "llave_ruedas", "manuales",
        "duplicado_llave", "radio_cd_usb", "camara_retrovisora", "sensores_estacionamiento",
    ]
    for codigo in puntos_nuevos:
        if codigo not in columnas_actuales:
            conn.execute(f"ALTER TABLE tomas_vehiculo ADD COLUMN {codigo} TEXT")
        if f"costo_{codigo}" not in columnas_actuales:
            conn.execute(f"ALTER TABLE tomas_vehiculo ADD COLUMN costo_{codigo} REAL")
        if f"comentario_{codigo}" not in columnas_actuales:
            conn.execute(f"ALTER TABLE tomas_vehiculo ADD COLUMN comentario_{codigo} TEXT")
    if "codigo_falla" not in columnas_actuales:
        conn.execute("ALTER TABLE tomas_vehiculo ADD COLUMN codigo_falla TEXT")
    if "levantavidrios_tipo" not in columnas_actuales:
        conn.execute("ALTER TABLE tomas_vehiculo ADD COLUMN levantavidrios_tipo TEXT")
    if "ultimo_service" not in columnas_actuales:
        conn.execute("ALTER TABLE tomas_vehiculo ADD COLUMN ultimo_service TEXT")


def _migrar_tomas_falla_service_si_no(conn):
    """"Código de falla / testigo en tablero" y "Último service realizado"
    pasaron de texto libre a Sí/No + comentario condicional (mismo criterio
    que los puntos del checklist: el comentario solo se abre si la
    respuesta es "Sí") — se agregan las 2 columnas de bandera; las columnas
    de texto (codigo_falla, ultimo_service) ya existían y se siguen
    usando para el comentario. Tomas cargadas antes de este cambio quedan
    con la bandera en NULL, sin perder el texto libre que ya tenían
    cargado (pedido de Daniel 15/09/2026, continuación 30)."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(tomas_vehiculo)")}
    if "tiene_codigo_falla" not in columnas_actuales:
        conn.execute("ALTER TABLE tomas_vehiculo ADD COLUMN tiene_codigo_falla TEXT")
    if "tuvo_ultimo_service" not in columnas_actuales:
        conn.execute("ALTER TABLE tomas_vehiculo ADD COLUMN tuvo_ultimo_service TEXT")


def _limpiar_marketing_vehiculo(conn):
    """Elimina la tabla `marketing_vehiculo` (módulo Marketing, agregado y
    sacado el mismo 17/09/2026 por decisión de Daniel: primero probó el
    organizador de contenido, pero decidió dejar Marketing entero afuera de
    esta v1). Solo hace falta en bases que ya lo habían creado -- no está más
    en el SCHEMA, así que una base nueva nunca la tiene."""
    conn.execute("DROP TABLE IF EXISTS marketing_vehiculo")


def _limpiar_tomas_demo(conn):
    """Elimina las Tomas de ejemplo que quedaron de las pruebas iniciales de
    la app -- Chevrolet Onix, Ford Focus, Renault Duster, 2x Chevrolet
    CAPTIVA, Chevrolet AGILE y Chevrolet CAMARO (ids 1 a 7) -- identificadas
    por Daniel como datos de prueba después de terminar de ordenar su Stock
    real (pedido 17/09/2026). Solo toca esos ids puntuales, y solo si
    siguen sin vehiculo_id (por si alguno se llegó a vincular a mano a un
    auto real con el botón temporal de "Vincular a Stock") -- no borra
    ninguna Toma real ni vehículos de Stock, solo estos registros de Toma y
    tasación."""
    ids_demo = (1, 2, 3, 4, 5, 6, 7)
    placeholders = ",".join("?" for _ in ids_demo)
    filas = conn.execute(
        f"SELECT id FROM tomas_vehiculo WHERE id IN ({placeholders}) AND vehiculo_id IS NULL",
        ids_demo,
    ).fetchall()
    ids_a_borrar = [f[0] for f in filas]
    if not ids_a_borrar:
        return
    ph2 = ",".join("?" for _ in ids_a_borrar)
    conn.execute(
        f"""DELETE FROM inspeccion_marcadores WHERE inspeccion_visual_id IN (
                SELECT id FROM inspeccion_visual WHERE toma_id IN ({ph2})
            )""",
        ids_a_borrar,
    )
    conn.execute(f"DELETE FROM inspeccion_visual WHERE toma_id IN ({ph2})", ids_a_borrar)
    conn.execute(f"DELETE FROM tasaciones WHERE toma_id IN ({ph2})", ids_a_borrar)
    conn.execute(f"DELETE FROM tomas_vehiculo WHERE id IN ({ph2})", ids_a_borrar)


def _fusionar_duplicados_stock_manual(conn):
    """Corrige la primera corrida real de "Sincronizar desde STOCK"
    (17/09/2026): esa sincronización matchea carpetas de STOCK/ contra
    vehículos ya vinculados por `carpeta_stock`, pero el Fiat ARGO (id 7) y
    el Peugeot 408 (id 8) habían sido cargados a mano antes (por foto del
    título, con dominio real) y todavía no tenían `carpeta_stock` -- la
    sincronización no los reconoció y creó dos vehículos duplicados (ids 10
    y 11) en vez de vincularlos. `sync_stock.py` ya se corrigió para que
    esto no vuelva a pasar; esta función es solo la corrección puntual y
    única de esos dos duplicados ya creados en la base real de Daniel.

    Por cada par (manual, duplicado): pasa cualquier referencia que pudiera
    haber quedado apuntando al duplicado (fotos, tomas, financiaciones) al
    vehículo manual, completa en el manual los datos de STOCK/ que todavía
    tenga vacíos (sin pisar marca/modelo/versión/dominio ya cargados a
    mano), lo vincula a la carpeta de STOCK/, y borra el duplicado. Solo
    actúa si esos ids puntuales siguen existiendo tal cual -- no es un
    dedupe general, así que no toca nada más."""
    conn.row_factory = sqlite3.Row
    pares = (
        {"manual_id": 7, "duplicado_id": 10, "marca": "fiat", "modelo": "argo", "anio": 2018},
        {"manual_id": 8, "duplicado_id": 11, "marca": "peugeot", "modelo": "408", "anio": 2012},
    )
    for par in pares:
        manual = conn.execute(
            "SELECT * FROM vehiculos WHERE id = ? AND LOWER(marca) = ? AND LOWER(modelo) = ? AND anio = ?",
            (par["manual_id"], par["marca"], par["modelo"], par["anio"]),
        ).fetchone()
        duplicado = conn.execute(
            "SELECT * FROM vehiculos WHERE id = ? AND LOWER(marca) = ? AND LOWER(modelo) = ? AND anio = ?",
            (par["duplicado_id"], par["marca"], par["modelo"], par["anio"]),
        ).fetchone()
        if not manual or not duplicado or not duplicado["carpeta_stock"]:
            continue

        conn.execute("UPDATE vehiculo_fotos SET vehiculo_id = ? WHERE vehiculo_id = ?",
                     (manual["id"], duplicado["id"]))
        conn.execute("UPDATE tomas_vehiculo SET vehiculo_id = ? WHERE vehiculo_id = ?",
                     (manual["id"], duplicado["id"]))
        conn.execute("UPDATE financiaciones SET vehiculo_id = ? WHERE vehiculo_id = ?",
                     (manual["id"], duplicado["id"]))

        carpeta_stock = duplicado["carpeta_stock"]
        km = duplicado["km"]
        combustible = duplicado["combustible"]
        caja = duplicado["caja"]
        ubicacion = duplicado["ubicacion"]
        condiciones_pago = duplicado["condiciones_pago"]
        estado_general = duplicado["estado_general"]
        equipamiento = duplicado["equipamiento"]
        valor_publicado = duplicado["valor_publicado"]

        # Borrar el duplicado primero: `carpeta_stock` es UNIQUE, así que no
        # se puede asignar al manual mientras el duplicado todavía la tenga.
        conn.execute("DELETE FROM vehiculos WHERE id = ?", (duplicado["id"],))

        conn.execute(
            """UPDATE vehiculos SET
                 carpeta_stock = ?,
                 km = COALESCE(km, ?),
                 combustible = COALESCE(combustible, ?),
                 caja = COALESCE(caja, ?),
                 ubicacion = COALESCE(ubicacion, ?),
                 condiciones_pago = COALESCE(condiciones_pago, ?),
                 estado_general = COALESCE(estado_general, ?),
                 equipamiento = COALESCE(equipamiento, ?),
                 valor_publicado = CASE WHEN valor_publicado IS NULL OR valor_publicado = 0
                                         THEN ? ELSE valor_publicado END,
                 updated_at = datetime('now')
               WHERE id = ?""",
            (
                carpeta_stock, km, combustible, caja, ubicacion, condiciones_pago,
                estado_general, equipamiento, valor_publicado, manual["id"],
            ),
        )


def _cargar_financiacion_gol_historica(conn):
    """Carga el plan de financiación real del Volkswagen Gol Power 2004
    (id 12, sincronizado desde STOCK/) que Daniel ya había vendido y
    empezado a cobrar fuera de la app, con las cuotas que ya había cobrado
    (pedido 17/09/2026): vendido el 24/06/2026, cuota de $290.000/mes desde
    el 10/07/2026 (interés simple, 6% mensual sobre $2.000.000 a 12 cuotas,
    con anticipo de $3.500.000 sobre un precio de $5.500.000), con las
    cuotas de julio, agosto y septiembre ya cobradas al día 10 de cada mes.

    Corre una sola vez: si ya existe cualquier plan de financiación para
    este vehículo (cargado por esta migración o a mano desde la app), no
    hace nada -- así no se duplica si Daniel llega a cargarlo él mismo
    antes de que el servidor se reinicie."""
    conn.row_factory = sqlite3.Row
    vehiculo = conn.execute(
        "SELECT * FROM vehiculos WHERE id = 12 AND UPPER(marca) = 'VOLKSWAGEN' AND UPPER(modelo) = 'GOL'"
    ).fetchone()
    if not vehiculo:
        return
    ya_existe = conn.execute("SELECT 1 FROM financiaciones WHERE vehiculo_id = 12").fetchone()
    if ya_existe:
        return

    if vehiculo["estado"] != "vendido":
        conn.execute(
            """UPDATE vehiculos SET estado = 'vendido', valor_vendido = 5500000,
               fecha_venta = '2026-06-24', updated_at = datetime('now') WHERE id = 12"""
        )

    cur = conn.execute(
        """INSERT INTO financiaciones
           (vehiculo_id, cliente_nombre, cliente_telefono, precio_venta, anticipo,
            monto_financiado, tasa_interes_mensual, metodo_interes, periodicidad,
            plazo_meses, cantidad_cuotas, valor_cuota, fecha_inicio, observaciones)
           VALUES (12, 'Micaela Martinez', '3417077208', 5500000, 3500000,
                   2000000, 6, 'simple', 'mensual', 12, 12, 290000, '2026-07-10',
                   'Cargado retroactivamente el 17/09/2026: la venta y las primeras 3 cuotas ya se habían cobrado antes de usar este módulo.')"""
    )
    financiacion_id = cur.lastrowid

    fechas = [
        "2026-07-10", "2026-08-10", "2026-09-10", "2026-10-10", "2026-11-10", "2026-12-10",
        "2027-01-10", "2027-02-10", "2027-03-10", "2027-04-10", "2027-05-10", "2027-06-10",
    ]
    for numero, fecha in enumerate(fechas, start=1):
        pagada = numero <= 3
        conn.execute(
            """INSERT INTO financiacion_cuotas
               (financiacion_id, numero, fecha_vencimiento, monto, monto_pagado, fecha_pago, estado)
               VALUES (?,?,?,?,?,?,?)""",
            (
                financiacion_id, numero, fecha, 290000,
                290000 if pagada else 0, fecha if pagada else None,
                "pagada" if pagada else "pendiente",
            ),
        )


def _corregir_financiacion_cruze_lezcano(conn):
    """Corrige el plan de financiación de Laura Lezcano (Chevrolet CRUZE)
    que Daniel cargó dejando la fecha de la primera cuota en la sugerida
    por default (17/10/2026) en vez de la real (10/01/2026) -- ella viene
    pagando con un mes de atraso constante y un recargo fijo de 10% cada
    30 días, que Daniel calculaba a mano (pedido 17/09/2026).

    Recalcula el vencimiento de las 13 cuotas desde el 10/01/2026 (mensual,
    sin tocar números, montos ni pagos ya cargados) y carga la tasa de
    interés punitorio del plan en 10%. Corre una sola vez: si el plan ya
    no tiene la fecha de inicio equivocada, no hace nada -- así no pisa una
    corrección manual que Daniel haga desde la propia app."""
    conn.row_factory = sqlite3.Row
    fin = conn.execute(
        """SELECT f.* FROM financiaciones f
           JOIN vehiculos v ON v.id = f.vehiculo_id
           WHERE f.cliente_nombre = 'Laura Lezcano'
             AND UPPER(v.marca) = 'CHEVROLET' AND UPPER(v.modelo) = 'CRUZE'
             AND f.fecha_inicio = '2026-10-17'"""
    ).fetchone()
    if not fin:
        return

    cuotas = conn.execute(
        "SELECT * FROM financiacion_cuotas WHERE financiacion_id = ? ORDER BY numero", (fin["id"],)
    ).fetchall()
    base = date(2026, 1, 10)
    for c in cuotas:
        nueva_venc = _sumar_meses_simple(base, c["numero"] - 1)
        conn.execute(
            "UPDATE financiacion_cuotas SET fecha_vencimiento = ? WHERE id = ?",
            (str(nueva_venc), c["id"]),
        )
    conn.execute(
        "UPDATE financiaciones SET fecha_inicio = ?, tasa_interes_punitorio = 10 WHERE id = ?",
        (str(base), fin["id"]),
    )


def _sumar_meses_simple(fecha, meses):
    """Igual criterio que `_sumar_meses` de routes/financiacion.py (evita
    importar routes desde database.py): suma meses respetando fin de mes."""
    mes_total = fecha.month - 1 + meses
    anio = fecha.year + mes_total // 12
    mes = mes_total % 12 + 1
    import calendar as _calendar
    dia = min(fecha.day, _calendar.monthrange(anio, mes)[1])
    return date(anio, mes, dia)


def _limpiar_stock_demo_muestra(conn):
    """Borra los vehículos de Stock que quedaron de la carga de ejemplo
    inicial -- Chevrolet Onix 2020, Volkswagen Amarok 2020, Ford Focus 2018
    y Renault Duster 2021 (ids 2 a 5) -- confirmados por Daniel como datos
    de muestra (pedido 17/09/2026). OJO: de la lista original de 6 quedan
    afuera a propósito el Toyota Hilux (id 1, hoy vendido con una
    financiación real cargada -- 'Ezequiel Petrini') y el LIFAN X50 (id 6,
    ya vinculado a una ficha real de Stock -- 'LIFAN_X50_2018_Roldan' -- por
    el sync); esos dos hay que confirmarlos aparte antes de tocarlos. Solo
    borra cada id si sigue matcheando exactamente marca/modelo/año Y no
    tiene fotos, financiación ni toma vinculada (por si alguno pasó a usarse
    de verdad después de la carga de ejemplo)."""
    candidatos = {
        2: ("Chevrolet", "Onix", 2020),
        3: ("Volkswagen", "Amarok", 2020),
        4: ("Ford", "Focus", 2018),
        5: ("Renault", "Duster", 2021),
    }
    for vehiculo_id, (marca, modelo, anio) in candidatos.items():
        fila = conn.execute(
            "SELECT id FROM vehiculos WHERE id = ? AND LOWER(marca) = LOWER(?) AND LOWER(modelo) = LOWER(?) AND anio = ?",
            (vehiculo_id, marca, modelo, anio),
        ).fetchone()
        if not fila:
            continue
        tiene_fotos = conn.execute(
            "SELECT 1 FROM vehiculo_fotos WHERE vehiculo_id = ?", (vehiculo_id,)
        ).fetchone()
        tiene_financiacion = conn.execute(
            "SELECT 1 FROM financiaciones WHERE vehiculo_id = ?", (vehiculo_id,)
        ).fetchone()
        tiene_toma = conn.execute(
            "SELECT 1 FROM tomas_vehiculo WHERE vehiculo_id = ?", (vehiculo_id,)
        ).fetchone()
        if tiene_fotos or tiene_financiacion or tiene_toma:
            continue
        conn.execute("DELETE FROM vehiculos WHERE id = ?", (vehiculo_id,))


def _limpiar_hilux_petrini_confirmado(conn):
    """Borra el Toyota Hilux (id 1, de la carga de ejemplo inicial) y su
    financiación asociada (cliente 'Ezequiel Petrini', cancelada, sin
    cobros reales -- ver _limpiar_stock_demo_muestra para el resto del
    lote). Daniel confirmó 17/09/2026 que este vehículo y ese crédito
    eran datos de prueba, a diferencia del LIFAN X50 (id 6) que sí quedó
    como dato real y no se toca. Verifica marca/modelo/año antes de
    borrar por si el id se reutilizó para un vehículo real después."""
    fila = conn.execute(
        "SELECT id FROM vehiculos WHERE id = 1 AND LOWER(marca) = 'toyota' AND LOWER(modelo) = 'hilux' AND anio = 2021"
    ).fetchone()
    if not fila:
        return
    planes = conn.execute(
        "SELECT id FROM financiaciones WHERE vehiculo_id = 1"
    ).fetchall()
    for plan in planes:
        conn.execute(
            "DELETE FROM financiacion_cuotas WHERE financiacion_id = ?", (plan["id"],)
        )
        conn.execute("DELETE FROM financiaciones WHERE id = ?", (plan["id"],))
    conn.execute("DELETE FROM vehiculo_fotos WHERE vehiculo_id = 1")
    conn.execute("DELETE FROM tomas_vehiculo WHERE vehiculo_id = 1")
    conn.execute("DELETE FROM vehiculos WHERE id = 1")


def _migrar_multi_tenant_agencias(conn):
    """Crea la agencia real de Daniel (id 1) a partir de su usuario admin
    actual, la primera vez que corre esta migración -- ver Red de
    Agencieros multi-tenant (18/09/2026). Reutiliza el mismo email y el
    mismo password_hash que ya tenía en `usuarios` (mismo login de
    siempre), toma el nombre comercial de `agencia_config` si ya lo había
    cargado en Admin (si no, cae a 'Tu agencia'), y la marca con el mail
    ya verificado (es el dueño de la cuenta, no hace falta que se mande un
    código a sí mismo). No toca `usuarios` -- esa tabla queda como estaba,
    sin usarse más para el login (ver routes/auth.py), por si hace falta
    mirar el historial."""
    if conn.execute("SELECT COUNT(*) FROM agencias").fetchone()[0] > 0:
        return
    admin = conn.execute(
        "SELECT * FROM usuarios WHERE email = 'admin@agencieros.com'"
    ).fetchone()
    if not admin:
        return
    config = conn.execute("SELECT nombre_agencia, telefono FROM agencia_config WHERE id = 1").fetchone()
    nombre_agencia = (config["nombre_agencia"] if config and config["nombre_agencia"] else None) or "Tu agencia"
    telefono = config["telefono"] if config else None
    conn.execute(
        """INSERT INTO agencias (id, nombre_agencia, email, password_hash, telefono, email_verificado, activo)
           VALUES (1, ?, ?, ?, ?, 1, 1)""",
        (nombre_agencia, admin["email"], admin["password_hash"], telefono),
    )
    # Alinea el autoincrement para que la próxima agencia que se registre
    # arranque en id 2, no choque con la 1 ya insertada a mano.
    conn.execute(
        "INSERT OR REPLACE INTO sqlite_sequence (name, seq) VALUES ('agencias', "
        "(SELECT MAX(id) FROM agencias))"
    )


def _migrar_agencia_config_multi_tenant(conn):
    """`agencia_config` era una fila única fija (id=1, CHECK) -- con
    multi-tenant cada agencia necesita la suya. SQLite no permite sacar un
    CHECK con ALTER TABLE, así que se recrea la tabla (mismo patrón que
    cualquier migración de esquema en SQLite: crear la nueva, copiar los
    datos, borrar la vieja) y se preserva la fila de Daniel como
    agencia_id 1."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencia_config)")]
    if "agencia_id" in cols:
        return
    fila_vieja = conn.execute("SELECT * FROM agencia_config WHERE id = 1").fetchone()
    conn.execute("ALTER TABLE agencia_config RENAME TO agencia_config_pre_multi_tenant")
    conn.execute(
        """CREATE TABLE agencia_config (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agencia_id INTEGER UNIQUE NOT NULL,
            nombre_agencia TEXT,
            logo_url TEXT,
            direccion TEXT,
            telefono TEXT,
            instagram TEXT,
            facebook TEXT,
            sitio_web TEXT,
            updated_at TEXT DEFAULT (datetime('now'))
        )"""
    )
    if fila_vieja:
        conn.execute(
            """INSERT INTO agencia_config
               (agencia_id, nombre_agencia, logo_url, direccion, telefono, instagram, facebook, sitio_web, updated_at)
               VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fila_vieja["nombre_agencia"], fila_vieja["logo_url"], fila_vieja["direccion"],
                fila_vieja["telefono"], fila_vieja["instagram"], fila_vieja["facebook"],
                fila_vieja["sitio_web"], fila_vieja["updated_at"],
            ),
        )
    conn.execute("DROP TABLE agencia_config_pre_multi_tenant")


def _migrar_agencias_ultima_actividad(conn):
    """Última actividad por agencia (18/09/2026, Panel de Agencias): se pisa
    en cada request autenticado (ver app.py::_registrar_actividad) -- sirve
    para que el panel muestre qué tan viva está cada agencia de la Red, no
    solo sus datos de perfil. Arranca en NULL ("Nunca") hasta el primer
    request de cada agencia después de este cambio."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencias)")]
    if "ultima_actividad" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN ultima_actividad TEXT")


def _migrar_fundador_reglas(conn):
    """Reglas de la campaña Fundador (19/11/2026): validación del admin y
    acreditación del premio por zona, y libro de meses gratis."""
    zc = {r[1] for r in conn.execute("PRAGMA table_info(zonas)")}
    for col in ("fundador_validado_at", "fundador_premio_at"):
        if col not in zc:
            conn.execute(f"ALTER TABLE zonas ADD COLUMN {col} TEXT")
    conn.execute("""CREATE TABLE IF NOT EXISTS creditos_meses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agencia_id INTEGER NOT NULL,
        meses INTEGER NOT NULL,
        motivo TEXT NOT NULL,
        origen_agencia_id INTEGER NOT NULL DEFAULT 0,
        detalle TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    )""")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_creditos_meses ON creditos_meses (agencia_id, motivo, origen_agencia_id)")


def _migrar_fb_registro(conn):
    """Meta Pixel (27/11/2026): marca por agencia si ya se disparó
    CompleteRegistration. Desde el 19/11 (commit 36894f9) hay agencias con el
    mail validado a mano desde el Panel que nunca pasan por /auth/verificar,
    así que el evento no salía (Meta: última recepción ~20/11). Ahora se
    dispara en el primer login de una agencia validada que no lo tenga.
    Al crear la columna, las agencias anteriores al 21/11/2026 00:00 ART se
    marcan como enviadas para no duplicar el evento de las que validaron con
    el código."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencias)")]
    if "fb_registro_enviado" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN fb_registro_enviado INTEGER DEFAULT 0")
        conn.execute("UPDATE agencias SET fb_registro_enviado = 1 WHERE created_at < '2026-11-21 03:00:00'")


def _migrar_referidos(conn):
    """«Invitar a un colega» (19/11/2026): código propio por agencia y tabla
    de invitaciones. Ver utils/referidos.py."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencias)")]
    if "ref_codigo" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN ref_codigo TEXT")
    conn.execute("""CREATE TABLE IF NOT EXISTS referidos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invitador_id INTEGER NOT NULL,
        invitado_id INTEGER NOT NULL UNIQUE,
        created_at TEXT DEFAULT (datetime('now')),
        pago_at TEXT,
        credito_meses INTEGER NOT NULL DEFAULT 0
    )""")


def _migrar_agencias_contacto_referencia(conn):
    """Contacto de referencia (18/09/2026, Panel de Agencias -- pedido de
    Daniel): nombre/cargo de la persona de referencia en cada agencia, para
    tener a quién llamar además del mail/teléfono general. Se carga en el
    formulario de inscripción (routes/auth.py::registro) y se muestra en la
    ficha de detalle del Panel de Agencias."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencias)")]
    if "contacto_referencia" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN contacto_referencia TEXT")


def _migrar_financiaciones_permuta(conn):
    """Agrega a `financiaciones` los datos de Permuta + Entrega Contado
    (19/09/2026, pedido de Daniel): al armar un credito con Otorgar/Guardar
    ahora se puede sumar un vehiculo que el cliente entrega como parte de
    pago, tomando como sugerencia el "Valor de toma" de una Tasacion ya
    hecha (permuta_tasacion_id + permuta_valor, este ultimo editable/
    redondeable a mano, o cargado directo si no hay tasacion) mas una
    descripcion libre (permuta_descripcion) para cuando no hay tasacion
    vinculada. `entrega_contado` es el efectivo que completa la operacion
    (precio de venta - permuta - monto financiado, sugerido pero se puede
    pisar a mano)."""
    columnas_actuales = {row[1] for row in conn.execute("PRAGMA table_info(financiaciones)")}
    nuevas_columnas = {
        "permuta_tasacion_id": "INTEGER REFERENCES tasaciones(id)",
        "permuta_valor": "REAL",
        "permuta_descripcion": "TEXT",
        "entrega_contado": "REAL",
    }
    for columna, tipo in nuevas_columnas.items():
        if columna not in columnas_actuales:
            conn.execute(f"ALTER TABLE financiaciones ADD COLUMN {columna} {tipo}")


def _migrar_agencia_config_contacto_margen(conn):
    """Dos campos nuevos en Admin (21/09/2026, pedido de Daniel):
    `nombre_contacto` (la persona a la que llamar, separado del nombre
    comercial de la agencia -- se usa al publicar en la Red, antes faltaba
    del todo) y `margen_objetivo_pct` (el % de ganancia esperada default
    para la Tasación, configurable por agencia en vez de quedar fijo en el
    15% hardcodeado de MARGEN_OBJETIVO -- se puede seguir pisando por toma
    puntual, ver `_migrar_tasaciones_margen_objetivo`)."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencia_config)")]
    if "nombre_contacto" not in cols:
        conn.execute("ALTER TABLE agencia_config ADD COLUMN nombre_contacto TEXT")
    if "margen_objetivo_pct" not in cols:
        conn.execute("ALTER TABLE agencia_config ADD COLUMN margen_objetivo_pct REAL")


def _migrar_tasaciones_margen_objetivo(conn):
    """Guarda qué % de ganancia esperada se usó en cada Tasación puntual
    (21/09/2026) -- antes era siempre el mismo 15% hardcodeado y no quedaba
    registrado en ningún lado; ahora se puede pisar por toma (evaluando el
    negocio caso a caso) y conviene que quede en la fila, no solo el
    resultado ya convertido a pesos (`margen_esperado`)."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(tasaciones)")]
    if "margen_objetivo_pct" not in cols:
        conn.execute("ALTER TABLE tasaciones ADD COLUMN margen_objetivo_pct REAL")


def _migrar_agencia_config_ciudad_provincia(conn):
    """Ubicación estructurada (18/09/2026, Panel de Agencias): Ciudad y
    Provincia como columnas separadas de `agencia_config`, además de la
    Dirección de texto libre que ya existía -- pedido de Daniel para poder
    ver/agrupar las agencias de la Red por zona en el panel nuevo
    (routes/plataforma.py), algo que con Dirección como texto libre
    ("Roldán, Santa Fe" todo junto) no se podía hacer de forma confiable."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agencia_config)")]
    if "ciudad" not in cols:
        conn.execute("ALTER TABLE agencia_config ADD COLUMN ciudad TEXT")
    if "provincia" not in cols:
        conn.execute("ALTER TABLE agencia_config ADD COLUMN provincia TEXT")


def _migrar_multi_tenant_columnas(conn):
    """Agrega `agencia_id` a las tablas de negocio "raíz" (las que se
    consultan directo por agencia en las rutas) y deja todo lo que ya
    existía marcado como de la agencia 1 (Daniel/Italia Automotores) --
    así ningún dato viejo queda huérfano. Las tablas hijas (vehiculo_fotos,
    financiacion_cuotas, inspeccion_visual, inspeccion_marcadores) no
    llevan su propia columna: se llega a ellas siempre a través del id del
    padre (vehiculo_id/financiacion_id/toma_id), que ya queda protegido
    apenas se valide que el padre es de la agencia logueada -- por eso no
    hace falta duplicar la columna ahí.

    IMPORTANTE (ver Pendientes en PROYECTO.md): agregar la columna acá NO
    alcanza por sí solo para que los datos queden separados -- cada ruta
    tiene que filtrar por `agencia_id = session['agencia_id']` a mano.
    Mientras eso no esté hecho para un módulo, `app.py` lo bloquea para
    cualquier agencia que no sea la 1, así no hay forma de que una agencia
    nueva vea datos de otra por un WHERE que todavía falta agregar."""
    tablas = [
        "vehiculos", "pedidos_clientes", "tomas_vehiculo",
        "tasaciones", "financiaciones", "red_publicaciones",
    ]
    for tabla in tablas:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")]
        if "agencia_id" not in cols:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN agencia_id INTEGER")
        conn.execute(f"UPDATE {tabla} SET agencia_id = 1 WHERE agencia_id IS NULL")


def _migrar_senas_resolucion(conn):
    """Estado de resolución de una seña cancelada (19/09/2026, pedido de
    Daniel): cuando se cae una operación con seña -- "Cancelar seña" en
    Stock (tabla `ventas`) o "Cancelar reserva" en Financiación -- queda
    "por resolver" hasta que se decide qué hacer con ella desde el
    Dashboard: 'retenida' (la agencia se la queda: suma a Ingresos del mes,
    en el mes en que se retiene) o 'devuelta' (no cambia nada). NULL =
    todavía por resolver. Los datos que ya existían no se tocan."""
    for tabla in ("ventas", "financiaciones"):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")}
        if "sena_resolucion" not in cols:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN sena_resolucion TEXT")
        if "sena_resolucion_fecha" not in cols:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN sena_resolucion_fecha TEXT")


def _migrar_ventas_permuta_datos(conn):
    """Datos estructurados de la permuta prevista al señar (19/09/2026,
    pedido de Daniel): una seña siempre es en efectivo -- el vehículo en
    permuta todavía NO llegó, pero se piden sus datos mínimos (Año, Marca,
    Modelo, y si se puede Versión y Km) para dejarlo cargado como "Posible
    entrega" y cruzarlo con los pedidos aunque todavía no esté tasado. Mismos
    nombres de columna que la permuta de `pedidos_clientes`, así el buscador
    combinado reutiliza el mismo criterio."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ventas)")}
    for columna, tipo in (
        ("permuta_marca", "TEXT"), ("permuta_modelo", "TEXT"), ("permuta_version", "TEXT"),
        ("permuta_anio", "INTEGER"), ("permuta_km", "INTEGER"),
    ):
        if columna not in cols:
            conn.execute(f"ALTER TABLE ventas ADD COLUMN {columna} {tipo}")


def _migrar_financiaciones_permuta_datos(conn):
    """Datos estructurados de la permuta de una Financiación (19/09/2026,
    pedido de Daniel): antes era solo texto libre (`permuta_descripcion`) y
    no se podía cruzar con los pedidos. Ahora se guardan Año/Marca/Modelo/
    Versión/Km con los mismos nombres de columna que la permuta de la seña,
    así el buscador combinado la trata igual como "Posible entrega"
    mientras el plan está pendiente de firma."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(financiaciones)")}
    for columna, tipo in (
        ("permuta_marca", "TEXT"), ("permuta_modelo", "TEXT"), ("permuta_version", "TEXT"),
        ("permuta_anio", "INTEGER"), ("permuta_km", "INTEGER"),
    ):
        if columna not in cols:
            conn.execute(f"ALTER TABLE financiaciones ADD COLUMN {columna} {tipo}")


def _migrar_ventas_credito_externo(conn):
    """Crédito externo en una venta directa de Stock (19/09/2026, pedido de
    Daniel): el saldo puede ir todo en efectivo o una parte con un crédito
    de un banco/financiera. Se guarda de dónde viene (`credito_origen`) y
    por cuánto (`credito_monto`). Cuenta así: precio = permuta + efectivo
    + crédito; el crédito lo desembolsa el prestamista al cierre, por eso
    suma a los ingresos del mes igual que el efectivo."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ventas)")}
    if "credito_origen" not in cols:
        conn.execute("ALTER TABLE ventas ADD COLUMN credito_origen TEXT")
    if "credito_monto" not in cols:
        conn.execute("ALTER TABLE ventas ADD COLUMN credito_monto REAL")


def _migrar_ventas_plan_origen(conn):
    """Seña de Stock que se pasa a un plan de Financiación propia (20/09/2026,
    pedido de Daniel): un vehículo Señado con una seña abierta puede terminar
    financiado con un plan propio. La fila de `ventas` pasa a 'convertida' y
    guarda en `financiacion_id` el plan al que se fue: desde ahí la seña vive
    en el plan (`anticipo`) y no se cuenta dos veces. Si el plan se elimina
    estando pendiente de firma, la seña vuelve a 'senado'."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ventas)")}
    if "financiacion_id" not in cols:
        conn.execute("ALTER TABLE ventas ADD COLUMN financiacion_id INTEGER")


def _migrar_permuta_destino(conn):
    """Destino de la permuta una vez cerrada la operación (19/09/2026, pedido
    de Daniel): al cerrar una venta con permuta el vehículo NO desaparece de
    los matches -- sigue como "Posible entrega" hasta que se decida qué hacer:
    ingresa a Stock (se completa la carga) o va a reparación (se arranca el
    seguimiento con la Toma técnica). `permuta_destino` queda NULL mientras
    está pendiente y pasa a 'stock' | 'reparacion' | 'no_ingresa';
    `permuta_vehiculo_id` apunta al vehículo que se cargó."""
    for tabla in ("ventas", "financiaciones"):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")}
        for columna, tipo in (("permuta_destino", "TEXT"), ("permuta_vehiculo_id", "INTEGER"), ("permuta_destino_fecha", "TEXT")):
            if columna not in cols:
                conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {tipo}")



_MESES_ABREV = {1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
                7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic"}


def _importar_precios_infoauto(conn):
    """Carga en `precios_base` los listados de InfoAuto que Daniel va
    transcribiendo a Excel (24/09/2026: primera tanda, Toyota/Suzuki/Tank de
    la revista de Septiembre 2026). Cada listado vive como CSV en
    `seed/precios_infoauto/precios_infoauto_AAAA_MM.csv` (columnas
    marca,modelo,version,anio,precio -- precio ya en pesos, no en miles), así
    viaja con el código y se carga igual en local y en Railway.

    Idempotente: si ya están cargadas exactamente las mismas filas de ese
    CSV no hace nada; si el CSV cambió (Daniel sumó marcas o corrigió
    valores) reemplaza todo lo de esa fuente. Antes de insertar borra
    cualquier fila de otra fuente con el mismo Marca+Modelo+Versión+Año,
    para que nunca haya dos precios distintos para el mismo vehículo."""
    import csv
    import glob
    import re

    # 24/09/2026: sin acuerdo con el proveedor de la guía, el nombre de la
    # fuente guardado en la base es neutro ("Lista Sep-2026"); se renombran
    # las filas viejas para que ningún dato nombre al proveedor. Lo que ve
    # el usuario lo arma routes/precios.py::etiqueta_referencia.
    conn.execute("UPDATE precios_base SET fuente = REPLACE(fuente, 'InfoAuto', 'Lista') WHERE fuente LIKE '%InfoAuto%'")
    carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed", "precios_infoauto")
    # 02/10/2026: cada mes es una lista completa (las páginas que faltan de la
    # revista nueva se estiman desde el mes anterior), así que se carga SOLO el
    # CSV más reciente y se borran las filas de las listas de meses anteriores.
    # Los CSV viejos quedan en la carpeta como historial.
    rutas = sorted(glob.glob(os.path.join(carpeta, "precios_infoauto_*.csv")))[-1:]
    for ruta in rutas:
        m = re.search(r"(\d{4})_(\d{2})\.csv$", ruta)
        fuente = f"Lista {_MESES_ABREV[int(m.group(2))]}-{m.group(1)}" if m else "Lista"
        conn.execute("DELETE FROM precios_base WHERE fuente LIKE 'Lista%' AND fuente != ?", (fuente,))
        with open(ruta, encoding="utf-8", newline="") as f:
            filas = [
                (r["marca"].strip(), r["modelo"].strip(), r["version"].strip(), int(r["anio"]), float(r["precio"]))
                for r in csv.DictReader(f)
            ]
        ya_cargadas = conn.execute(
            "SELECT marca, modelo, version, anio, precio_referencia FROM precios_base WHERE fuente = ?", (fuente,)
        ).fetchall()
        if sorted(tuple(x) for x in ya_cargadas) == sorted(filas):
            continue
        conn.execute("DELETE FROM precios_base WHERE fuente = ?", (fuente,))
        conn.executemany(
            "DELETE FROM precios_base WHERE marca = ? AND modelo = ? AND version = ? AND anio = ?",
            [fila[:4] for fila in filas],
        )
        conn.executemany(
            """INSERT INTO precios_base (marca, modelo, version, anio, precio_referencia, fuente, fecha_actualizacion)
               VALUES (?, ?, ?, ?, ?, ?, date('now'))""",
            [fila + (fuente,) for fila in filas],
        )


def crear_o_actualizar_superadmin(conn, email, password, nombre="Admin AGENCIEROS"):
    """Crea el administrador de la plataforma (o le cambia la contraseña si
    ya existe). Devuelve un texto con el resultado. No se permite usar el
    mismo mail que una agencia: el login busca primero acá y la agencia
    quedaría inaccesible."""
    email = (email or "").strip().lower()
    if not email or not password:
        return "Falta mail o contraseña."
    if (conn.execute("SELECT 1 FROM agencias WHERE lower(email) = ?", (email,)).fetchone()
            or conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'agencia_usuarios'").fetchone()
            and conn.execute("SELECT 1 FROM agencia_usuarios WHERE lower(email) = ?", (email,)).fetchone()):
        return f"{email} ya es el mail de una agencia o de un usuario: usá otro para el admin de la plataforma."
    existe = conn.execute("SELECT id FROM plataforma_admins WHERE email = ?", (email,)).fetchone()
    if existe:
        conn.execute(
            "UPDATE plataforma_admins SET password_hash = ?, activo = 1 WHERE email = ?",
            (generate_password_hash(password), email),
        )
        return f"Contraseña actualizada para {email}."
    conn.execute(
        "INSERT INTO plataforma_admins (email, password_hash, nombre) VALUES (?, ?, ?)",
        (email, generate_password_hash(password), nombre),
    )
    return f"Admin de la plataforma creado: {email}."


def _migrar_mensajes_conversacion(conn):
    """28/09/2026: los mensajes al admin pasan a ser una conversación por
    agencia. `autor` = 'agencia' o 'admin' (respuesta); `leido_agencia` = 0
    cuando hay una respuesta del admin que la agencia todavía no vio."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(mensajes_admin)")}
    if "autor" not in cols:
        conn.execute("ALTER TABLE mensajes_admin ADD COLUMN autor TEXT DEFAULT 'agencia'")
    if "leido_agencia" not in cols:
        conn.execute("ALTER TABLE mensajes_admin ADD COLUMN leido_agencia INTEGER DEFAULT 1")


def _crear_superadmin_desde_env(conn):
    """En Railway: si están SUPERADMIN_EMAIL y SUPERADMIN_PASSWORD y todavía
    no hay ningún admin de plataforma, lo crea. Si ya hay uno no toca nada
    (para cambiar la contraseña, usar crear_superadmin.py)."""
    email = os.environ.get("SUPERADMIN_EMAIL")
    password = os.environ.get("SUPERADMIN_PASSWORD")
    if not email or not password:
        return
    if conn.execute("SELECT COUNT(*) FROM plataforma_admins").fetchone()[0] > 0:
        return
    print("[superadmin]", crear_o_actualizar_superadmin(conn, email, password))


ITALIA_EMAIL = "itaaut03@gmail.com"


def _borrar_datos_agencia(conn, agencia_id):
    """Borra todos los datos de negocio de una agencia (autos, fotos,
    pedidos, tomas, tasaciones, financiaciones, ventas, Red). Para la
    agencia 1 también toma las filas viejas con agencia_id NULL (son suyas).
    No borra la fila de `agencias` ni su `agencia_config`."""
    cond = "COALESCE(agencia_id,1) = ?" if agencia_id == 1 else "agencia_id = ?"
    vids = [r[0] for r in conn.execute(f"SELECT id FROM vehiculos WHERE {cond}", (agencia_id,))]
    tids = [r[0] for r in conn.execute(f"SELECT id FROM tomas_vehiculo WHERE {cond}", (agencia_id,))]
    fids = [r[0] for r in conn.execute(f"SELECT id FROM financiaciones WHERE {cond}", (agencia_id,))]
    for i in tids:
        conn.execute("DELETE FROM inspeccion_marcadores WHERE inspeccion_visual_id IN (SELECT id FROM inspeccion_visual WHERE toma_id = ?)", (i,))
        conn.execute("DELETE FROM inspeccion_visual WHERE toma_id = ?", (i,))
    for i in fids:
        conn.execute("DELETE FROM financiacion_cuotas WHERE financiacion_id = ?", (i,))
        conn.execute("DELETE FROM garantes WHERE financiacion_id = ?", (i,))
    for i in vids:
        conn.execute("DELETE FROM vehiculo_fotos WHERE vehiculo_id = ?", (i,))
    for t in ("financiaciones", "ventas", "tasaciones", "tomas_vehiculo", "pedidos_clientes", "vehiculos", "red_publicaciones"):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({t})")]
        if "agencia_id" in cols:
            conn.execute(f"DELETE FROM {t} WHERE {cond}", (agencia_id,))


AGENCIAS_PRUEBA_A_BORRAR = ("Autos Independencia", "Dangui Automotores", "Rodar Automotores", "Roldan Automotores")


def _borrar_agencias_prueba(conn):
    """28/09/2026, pedido de Daniel: eliminar las agencias que creó de
    prueba en la web. Se buscan por nombre exacto y nunca se toca la
    agencia 1 (Italia) ni Automotores Don Franco (primer inscripto real)."""
    if _migracion_hecha(conn, "borrar_agencias_prueba_2026_09_28"):
        return
    for nombre in AGENCIAS_PRUEBA_A_BORRAR:
        for (aid,) in conn.execute(
            "SELECT id FROM agencias WHERE lower(trim(nombre_agencia)) = lower(?) AND id != 1", (nombre,)
        ).fetchall():
            _borrar_datos_agencia(conn, aid)
            conn.execute("DELETE FROM agencia_config WHERE agencia_id = ?", (aid,))
            conn.execute("DELETE FROM verificacion_codigos WHERE agencia_id = ?", (aid,))
            conn.execute("DELETE FROM agencias WHERE id = ?", (aid,))
            print(f"[agencias] borrada la agencia de prueba {aid} ({nombre})")
    _marcar_migracion(conn, "borrar_agencias_prueba_2026_09_28")


def _migracion_hecha(conn, nombre):
    conn.execute("CREATE TABLE IF NOT EXISTS migraciones_hechas (nombre TEXT PRIMARY KEY, fecha TEXT DEFAULT (datetime('now')))")
    return conn.execute("SELECT 1 FROM migraciones_hechas WHERE nombre = ?", (nombre,)).fetchone() is not None


def _marcar_migracion(conn, nombre):
    conn.execute("INSERT OR IGNORE INTO migraciones_hechas (nombre) VALUES (?)", (nombre,))


def _italia_email_propio(conn):
    """28/09/2026: Italia Automotores (agencia 1) deja de usar
    admin@agencieros.com y pasa a itaaut03@gmail.com (misma contraseña).
    La administración de la plataforma queda en plataforma_admins."""
    if _migracion_hecha(conn, "italia_email_propio"):
        return
    if not conn.execute("SELECT 1 FROM agencias WHERE id = 1").fetchone():
        return
    ocupado = conn.execute("SELECT id FROM agencias WHERE lower(email) = ? AND id != 1", (ITALIA_EMAIL,)).fetchone()
    if ocupado:
        print(f"[italia] {ITALIA_EMAIL} ya lo usa la agencia {ocupado[0]}: no se cambia el mail de Italia.")
    else:
        conn.execute("UPDATE agencias SET email = ?, email_verificado = 1 WHERE id = 1", (ITALIA_EMAIL,))
    _marcar_migracion(conn, "italia_email_propio")


def _importar_italia_real(conn):
    """28/09/2026: la web arrancó el 18/09 con una base nueva y Italia
    (agencia 1) quedó con los autos de ejemplo del seed. Esto borra TODO lo
    de la agencia 1 en la base de la web y carga los datos reales exportados
    de la compu de Daniel (seed/italia/, ver exportar_italia.py). Confirmado
    por Daniel: en la web no había nada real de Italia que conservar.
    Corre una sola vez y solo en Railway (en local ya están esos datos)."""
    import json, shutil
    from storage import VOLUME_DIR, uploads_dir
    if not VOLUME_DIR or _migracion_hecha(conn, "importar_italia_real"):
        return
    if not conn.execute("SELECT 1 FROM agencias WHERE id = 1").fetchone():
        return
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed", "italia")
    archivo = os.path.join(base, "italia.json")
    if not os.path.exists(archivo):
        return
    with open(archivo, encoding="utf-8") as f:
        datos = json.load(f)

    # 1) Borrar lo de la agencia 1 (autos de ejemplo y todo lo colgado)
    _borrar_datos_agencia(conn, 1)

    # 2) Insertar con ids nuevos, remapeando las referencias entre tablas
    mapas = {}
    def _insertar(tabla, fila, refs=None):
        fila = dict(fila)
        viejo = fila.pop("id", None)
        for col, tabla_ref in (refs or {}).items():
            if fila.get(col) is not None:
                fila[col] = mapas.get(tabla_ref, {}).get(fila[col])
        if "agencia_id" in fila:
            fila["agencia_id"] = 1
        cols_db = {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")}
        fila = {k: v for k, v in fila.items() if k in cols_db}
        cur = conn.execute(
            f"INSERT INTO {tabla} ({', '.join(fila)}) VALUES ({', '.join('?' for _ in fila)})",
            tuple(fila.values()),
        )
        mapas.setdefault(tabla, {})[viejo] = cur.lastrowid

    for f in datos.get("vehiculos", []):
        _insertar("vehiculos", f)
    for f in datos.get("vehiculo_fotos", []):
        _insertar("vehiculo_fotos", f, {"vehiculo_id": "vehiculos"})
    for f in datos.get("pedidos_clientes", []):
        _insertar("pedidos_clientes", f)
    for f in datos.get("tomas_vehiculo", []):
        _insertar("tomas_vehiculo", f, {"vehiculo_id": "vehiculos"})
    for f in datos.get("inspeccion_visual", []):
        _insertar("inspeccion_visual", f, {"toma_id": "tomas_vehiculo"})
    for f in datos.get("inspeccion_marcadores", []):
        _insertar("inspeccion_marcadores", f, {"inspeccion_visual_id": "inspeccion_visual"})
    for f in datos.get("tasaciones", []):
        _insertar("tasaciones", f, {"toma_id": "tomas_vehiculo"})
    for f in datos.get("financiaciones", []):
        _insertar("financiaciones", f, {"vehiculo_id": "vehiculos", "permuta_vehiculo_id": "vehiculos",
                                        "permuta_tasacion_id": "tasaciones"})
    for f in datos.get("financiacion_cuotas", []):
        _insertar("financiacion_cuotas", f, {"financiacion_id": "financiaciones"})
    for f in datos.get("garantes", []):
        _insertar("garantes", f, {"financiacion_id": "financiaciones"})
    for f in datos.get("ventas", []):
        _insertar("ventas", f, {"vehiculo_id": "vehiculos", "permuta_tasacion_id": "tasaciones"})
    for f in datos.get("agencia_config", []):
        f = {k: v for k, v in f.items() if k not in ("id", "agencia_id")}
        if conn.execute("SELECT 1 FROM agencia_config WHERE agencia_id = 1").fetchone():
            conn.execute(f"UPDATE agencia_config SET {', '.join(k + ' = ?' for k in f)} WHERE agencia_id = 1", tuple(f.values()))
        else:
            f["agencia_id"] = 1
            conn.execute(f"INSERT INTO agencia_config ({', '.join(f)}) VALUES ({', '.join('?' for _ in f)})", tuple(f.values()))

    # 3) Fotos y logo al volumen (mismas URLs /static/uploads/...)
    origen = os.path.join(base, "uploads")
    for carpeta, _, archivos in os.walk(origen):
        for nombre in archivos:
            src = os.path.join(carpeta, nombre)
            dst = uploads_dir(os.path.relpath(src, origen))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if not os.path.exists(dst):
                shutil.copy2(src, dst)
    _marcar_migracion(conn, "importar_italia_real")
    print("[italia] datos reales importados:", {t: len(m) for t, m in mapas.items()})


def _migrar_usuarios_agencia(conn):
    """Usuarios por agencia (28/09/2026, paso 2 de "reorganizar cuentas y
    Red"). Cada agencia puede tener varios usuarios con rol 'dueno' o
    'vendedor'; el login pasa a ser por usuario. (La tabla vieja `usuarios`
    es del login de antes del multi-tenant y no se usa.)
    Corre en cada arranque y es idempotente: a toda agencia que todavía no
    tenga usuarios le crea su dueño con el mismo mail y la misma contraseña
    de la agencia, así nadie tiene que volver a registrarse."""
    conn.execute(
        """CREATE TABLE IF NOT EXISTS agencia_usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agencia_id INTEGER NOT NULL,
            nombre TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            rol TEXT NOT NULL DEFAULT 'vendedor',
            sucursal_id INTEGER,
            activo INTEGER DEFAULT 1,
            ultimo_ingreso TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )"""
    )
    for a in conn.execute(
        """SELECT a.id, a.email, a.password_hash, a.contacto_referencia, a.nombre_agencia
           FROM agencias a
           WHERE NOT EXISTS (SELECT 1 FROM agencia_usuarios u WHERE u.agencia_id = a.id)"""
    ).fetchall():
        if conn.execute("SELECT 1 FROM agencia_usuarios WHERE lower(email) = lower(?)", (a[1],)).fetchone():
            continue
        conn.execute(
            """INSERT INTO agencia_usuarios (agencia_id, nombre, email, password_hash, rol)
               VALUES (?, ?, ?, ?, 'dueno')""",
            (a[0], (a[3] or a[4] or "Dueño").strip(), a[1].lower(), a[2]),
        )
    # Quién cargó y quién vendió cada unidad.
    cols = {r[1] for r in conn.execute("PRAGMA table_info(vehiculos)")}
    if "cargado_por_id" not in cols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN cargado_por_id INTEGER")
    if "vendido_por_id" not in cols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN vendido_por_id INTEGER")
    if "senado_por_id" not in cols:
        conn.execute("ALTER TABLE vehiculos ADD COLUMN senado_por_id INTEGER")
    vcols = {r[1] for r in conn.execute("PRAGMA table_info(ventas)")}
    if "contado_previsto" not in vcols:
        # Seña (29/09/2026): efectivo que el cliente entrega al cerrar, además de la seña.
        conn.execute("ALTER TABLE ventas ADD COLUMN contado_previsto REAL")
    rcols = {r[1] for r in conn.execute("PRAGMA table_info(red_publicaciones)")}
    if "pedido_id" not in rcols:
        # Búsqueda de un Pedido publicada en la Red ("Red · Busca").
        conn.execute("ALTER TABLE red_publicaciones ADD COLUMN pedido_id INTEGER")
    if "vehiculo_id" not in rcols:
        # Publicación en la Red atada a una unidad de Stock (check "Red").
        conn.execute("ALTER TABLE red_publicaciones ADD COLUMN vehiculo_id INTEGER")
    if "visibilidad" not in rcols:
        # Sub Red: 'todos' (Toda la red) o 'solo' (Solo estas agencias, ver red_destinos).
        conn.execute("ALTER TABLE red_publicaciones ADD COLUMN visibilidad TEXT DEFAULT 'todos'")
    fcols = {r[1] for r in conn.execute("PRAGMA table_info(financiaciones)")}
    if "creado_por_id" not in fcols:
        conn.execute("ALTER TABLE financiaciones ADD COLUMN creado_por_id INTEGER")


def _migrar_sucursales(conn):
    """Sucursales por agencia (29/09/2026, paso 3 de "reorganizar cuentas y
    Red"). Tabla `sucursales` + `sucursal_id` en vehiculos, ventas y
    financiaciones (agencia_usuarios.sucursal_id ya existía).
    - ventas/financiaciones heredan la sucursal del vehículo por trigger,
      así ningún alta de venta o plan tiene que acordarse de cargarla.
    - Una unidad que nace sin sucursal en una agencia que sí tiene (sync,
      importación, altas viejas) queda en la primera sucursal de la agencia.
    - Al crear la PRIMERA sucursal de una agencia, lo existente pasa a ella
      (routes/cuenta.py -> asignar_existentes_a_sucursal)."""
    conn.execute(
        """CREATE TABLE IF NOT EXISTS sucursales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agencia_id INTEGER NOT NULL,
            nombre TEXT NOT NULL,
            direccion TEXT,
            ciudad TEXT,
            telefono TEXT,
            activa INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now'))
        )"""
    )
    for tabla in ("vehiculos", "ventas", "financiaciones"):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")}
        if "sucursal_id" not in cols:
            conn.execute(f"ALTER TABLE {tabla} ADD COLUMN sucursal_id INTEGER")
    conn.execute(
        """CREATE TRIGGER IF NOT EXISTS trg_vehiculos_sucursal AFTER INSERT ON vehiculos
           WHEN NEW.sucursal_id IS NULL AND NEW.agencia_id IS NOT NULL
           BEGIN
             UPDATE vehiculos SET sucursal_id = (
               SELECT MIN(id) FROM sucursales WHERE agencia_id = NEW.agencia_id AND activa = 1)
             WHERE id = NEW.id;
           END"""
    )
    for tabla in ("ventas", "financiaciones"):
        conn.execute(
            f"""CREATE TRIGGER IF NOT EXISTS trg_{tabla}_sucursal AFTER INSERT ON {tabla}
                WHEN NEW.sucursal_id IS NULL AND NEW.vehiculo_id IS NOT NULL
                BEGIN
                  UPDATE {tabla} SET sucursal_id = (SELECT sucursal_id FROM vehiculos WHERE id = NEW.vehiculo_id)
                  WHERE id = NEW.id;
                END"""
        )
        # Si se asigna/cambia el vehículo de un plan después (simulador), hereda la sucursal.
        conn.execute(
            f"""CREATE TRIGGER IF NOT EXISTS trg_{tabla}_sucursal_upd AFTER UPDATE OF vehiculo_id ON {tabla}
                WHEN NEW.vehiculo_id IS NOT NULL
                BEGIN
                  UPDATE {tabla} SET sucursal_id = (SELECT sucursal_id FROM vehiculos WHERE id = NEW.vehiculo_id)
                  WHERE id = NEW.id;
                END"""
        )


def _migrar_zonas_fundador(conn):
    """Campaña «Agenciero Fundador» (17/11/2026): tabla `zonas` (barrios de
    Rosario y localidades del Gran Rosario), `agencia_config.zona_id` (la zona
    que elige cada agencia en Registro/Admin) y `agencias.mision_completada_at`
    (fecha y hora UTC en que cumplió las consignas). Las zonas se cargan desde
    ZONAS_CAMPANA_FUNDADOR.csv (`;`, UTF-8 con BOM) sin pisar las que ya
    existen: se puede agregar filas al CSV y redeployar."""
    conn.execute("""CREATE TABLE IF NOT EXISTS zonas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE,
        tipo TEXT NOT NULL DEFAULT 'barrio',
        distrito TEXT,
        estado TEXT,
        premio_meses INTEGER NOT NULL DEFAULT 6,
        fundador_agencia_id INTEGER,
        fundador_fecha TEXT,
        activa INTEGER NOT NULL DEFAULT 1,
        created_at TEXT DEFAULT (datetime('now'))
    )""")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(agencia_config)")}
    if "zona_id" not in cols:
        conn.execute("ALTER TABLE agencia_config ADD COLUMN zona_id INTEGER")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(agencias)")}
    if "mision_completada_at" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN mision_completada_at TEXT")
    import csv
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ZONAS_CAMPANA_FUNDADOR.csv")
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        for fila in csv.DictReader(f, delimiter=";"):
            nombre = (fila.get("zona") or "").strip()
            if not nombre or nombre.startswith("("):
                continue  # filas de nota, no son zonas
            distrito = (fila.get("distrito_municipal") or "").strip()
            conn.execute(
                "INSERT OR IGNORE INTO zonas (nombre, tipo, distrito, estado) VALUES (?, ?, ?, ?)",
                (nombre, (fila.get("tipo") or "barrio").strip(),
                 None if distrito in ("", "—") else distrito, (fila.get("estado") or "").strip()),
            )


def _migrar_planes(conn):
    """Plan por agencia (30/09/2026, paso 5). Todas arrancan en 'libre' (sin
    límites) mientras la app es gratis; el admin lo cambia desde el Panel.
    Ver utils/planes.py."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(agencias)")}
    if "plan" not in cols:
        conn.execute("ALTER TABLE agencias ADD COLUMN plan TEXT DEFAULT 'libre'")
    conn.execute("UPDATE agencias SET plan = 'libre' WHERE plan IS NULL OR plan = ''")


def _migrar_planes_oferta(conn):
    """Planes de financiación para OFRECER unidades de Stock (02/10/2026,
    pedido de Daniel): uno por vehículo. Se arma en Financiación → Planes y
    la ficha comercial muestra solo "Entrega $X" y "Saldo en N cuotas fijas
    de $Y" (tasa, método y redondeo quedan internos)."""
    conn.execute(
        """CREATE TABLE IF NOT EXISTS planes_oferta (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agencia_id INTEGER NOT NULL,
            vehiculo_id INTEGER NOT NULL UNIQUE,
            precio REAL NOT NULL,
            entrega REAL NOT NULL,
            saldo REAL NOT NULL,
            tasa REAL NOT NULL DEFAULT 0,
            plazo_meses INTEGER NOT NULL,
            metodo TEXT NOT NULL DEFAULT 'simple',
            periodicidad TEXT NOT NULL DEFAULT 'mensual',
            cantidad_cuotas INTEGER NOT NULL,
            cuota_calculada REAL NOT NULL,
            redondeo INTEGER NOT NULL DEFAULT 0,
            cuota_final REAL NOT NULL,
            mostrar_en_ficha INTEGER NOT NULL DEFAULT 1,
            creado_por_id INTEGER,
            updated_at TEXT DEFAULT (datetime('now'))
        )"""
    )


def asignar_existentes_a_sucursal(conn, agencia_id, sucursal_id):
    """Lo que la agencia tenía sin sucursal pasa a `sucursal_id` (se usa al
    crear la primera sucursal)."""
    conn.execute("UPDATE vehiculos SET sucursal_id = ? WHERE agencia_id = ? AND sucursal_id IS NULL",
                 (sucursal_id, agencia_id))
    conn.execute("UPDATE ventas SET sucursal_id = ? WHERE agencia_id = ? AND sucursal_id IS NULL",
                 (sucursal_id, agencia_id))
    conn.execute("UPDATE financiaciones SET sucursal_id = ? WHERE COALESCE(agencia_id, 1) = ? AND sucursal_id IS NULL",
                 (sucursal_id, agencia_id))
    # Los vendedores quedan en esa sucursal; los dueños siguen sin sucursal
    # (ven la vista consolidada de toda la agencia).
    conn.execute("""UPDATE agencia_usuarios SET sucursal_id = ?
                    WHERE agencia_id = ? AND sucursal_id IS NULL AND rol = 'vendedor'""",
                 (sucursal_id, agencia_id))


def mail_ocupado(conn, email, excepto_usuario_id=None):
    """True si el mail ya lo usa una agencia, un usuario de agencia o un
    admin de la plataforma (el login busca en las tres)."""
    email = (email or "").strip().lower()
    fila = conn.execute(
        "SELECT id, agencia_id FROM agencia_usuarios WHERE lower(email) = ?", (email,)
    ).fetchone()
    if fila and fila[0] != excepto_usuario_id:
        return True
    if conn.execute("SELECT 1 FROM plataforma_admins WHERE lower(email) = ?", (email,)).fetchone():
        return True
    if not fila and conn.execute("SELECT 1 FROM agencias WHERE lower(email) = ?", (email,)).fetchone():
        return True
    return False


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    _migrar_vehiculos(conn)
    _migrar_pedidos(conn)
    _migrar_tomas_costos(conn)
    _migrar_tomas_comentarios(conn)
    _migrar_tomas_checklist_ampliado(conn)
    _migrar_tomas_falla_service_si_no(conn)
    _migrar_inspeccion_marcadores(conn)
    _migrar_tomas_tipo_carroceria(conn)
    _migrar_tasaciones(conn)
    _migrar_financiaciones(conn)
    _migrar_red_publicaciones(conn)
    _migrar_deudas_toma(conn)
    _limpiar_marketing_vehiculo(conn)
    _limpiar_tomas_demo(conn)
    _fusionar_duplicados_stock_manual(conn)
    _cargar_financiacion_gol_historica(conn)
    _corregir_financiacion_cruze_lezcano(conn)
    _limpiar_stock_demo_muestra(conn)
    _limpiar_hilux_petrini_confirmado(conn)
    _migrar_multi_tenant_agencias(conn)
    _migrar_agencia_config_multi_tenant(conn)
    _migrar_agencia_config_ciudad_provincia(conn)
    _migrar_demo(conn)
    _migrar_web_agencia(conn)
    _migrar_agencia_config_contacto_margen(conn)
    _migrar_tasaciones_margen_objetivo(conn)
    _migrar_agencias_ultima_actividad(conn)
    _migrar_agencias_contacto_referencia(conn)
    _migrar_referidos(conn)
    _migrar_fb_registro(conn)
    _migrar_financiaciones_permuta(conn)
    _migrar_multi_tenant_columnas(conn)
    _migrar_senas_resolucion(conn)
    _migrar_ventas_permuta_datos(conn)
    _migrar_financiaciones_permuta_datos(conn)
    _migrar_ventas_credito_externo(conn)
    _migrar_ventas_plan_origen(conn)
    _migrar_permuta_destino(conn)
    _italia_email_propio(conn)
    _importar_italia_real(conn)
    _borrar_agencias_prueba(conn)
    _migrar_mensajes_conversacion(conn)
    _migrar_usuarios_agencia(conn)
    _migrar_sucursales(conn)
    _migrar_planes(conn)
    _migrar_planes_oferta(conn)
    _migrar_zonas_fundador(conn)
    _migrar_fundador_reglas(conn)
    # Red: cierra publicaciones activas de vehículos ya vendidos (25/11/2026).
    conn.execute("""UPDATE red_publicaciones SET estado = 'cerrado'
                    WHERE estado = 'activo' AND vehiculo_id IS NOT NULL
                      AND vehiculo_id IN (SELECT id FROM vehiculos WHERE estado = 'vendido')""")
    _crear_superadmin_desde_env(conn)
    import mercado_ml
    mercado_ml.asegurar_tablas(conn)
    import publicaciones_rg
    publicaciones_rg.asegurar_tabla(conn)

    cur = conn.execute("SELECT COUNT(*) FROM precios_base")
    if cur.fetchone()[0] == 0:
        conn.executemany(
            """INSERT INTO precios_base (marca, modelo, version, anio, precio_referencia)
               VALUES (?, ?, ?, ?, ?)""",
            _SEED_PRECIOS,
        )
    _importar_precios_infoauto(conn)

    cur = conn.execute("SELECT COUNT(*) FROM usuarios")
    if cur.fetchone()[0] == 0:
        conn.execute(
            """INSERT INTO usuarios (email, password_hash, nombre, agencia_nombre, is_admin)
               VALUES (?, ?, ?, ?, 1)""",
            ("admin@agencieros.com", generate_password_hash("admin1234"), "Admin", "Agencieros"),
        )

    cur = conn.execute("SELECT COUNT(*) FROM vehiculos")
    if cur.fetchone()[0] == 0:
        conn.executemany(
            """INSERT INTO vehiculos
               (marca, modelo, version, anio, km, combustible, caja, color, dominio, estado,
                valor_compra, gastos, valor_publicado, valor_vendido, fecha_ingreso, fecha_venta)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [
                ("Toyota", "Hilux", "4x4 SRV", 2021, 45000, "Diésel", "Automática", "Gris",
                 "AE123CD", "disponible", 27000000, 900000, 32500000, None, str(date.today()), None),
                ("Chevrolet", "Onix", "LTZ", 2020, 38000, "Nafta", "Manual", "Blanco",
                 "AF456GH", "disponible", 12500000, 400000, 14800000, None, str(date.today()), None),
                ("Volkswagen", "Amarok", "V6 Highline", 2020, 50000, "Diésel", "Automática", "Negro",
                 "AG789JK", "en_reparacion", 24000000, 1800000, 28900000, None, str(date.today()), None),
                ("Ford", "Focus", "SE", 2018, 60000, "Nafta", "Manual", "Rojo",
                 "AH012LM", "disponible", 10800000, 350000, 12700000, None, str(date.today()), None),
                ("Renault", "Duster", "Privilege", 2021, 42000, "Nafta", "Manual", "Gris",
                 "AJ345NP", "por_ingresar", 15200000, 0, 18600000, None, str(date.today()), None),
            ],
        )

    conn.commit()
    conn.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


# Valores por default cuando todavía nadie completó el Admin -- "nunca
# inventes": todos en blanco/None, la ficha comercial y donde se use esto
# tienen que arreglárselas para no mostrar nada en vez de un dato trucho.
_CONFIG_AGENCIA_DEFAULT = {
    "nombre_agencia": None,
    "logo_url": None,
    "direccion": None,
    "ciudad": None,
    "provincia": None,
    "telefono": None,
    "instagram": None,
    "facebook": None,
    "sitio_web": None,
    # Nuevos 21/09/2026: nombre_contacto (persona a la que llamar, separado
    # del nombre comercial -- se usa al publicar en la Red) y
    # margen_objetivo_pct (% de ganancia esperada default para la Tasación,
    # se puede seguir pisando por toma puntual). None = todavía no
    # configurado -- MARGEN_OBJETIVO_DEFAULT en routes/tasacion.py es el
    # 15% de siempre.
    "nombre_contacto": None,
    "margen_objetivo_pct": None,
}


def obtener_config_agencia(agencia_id=1):
    """Datos de perfil de la agencia cargados en Admin (logo, nombre,
    dirección, teléfono, redes) -- una fila por agencia desde el
    multi-tenant de Red de Agencieros (18/09/2026, ver `agencia_id` en
    `agencia_config`). Default `agencia_id=1` para no romper los llamados
    viejos (ej. la ficha comercial pública de Stock, que por ahora sigue
    siendo solo de la agencia 1). Si esa agencia todavía no cargó nada,
    devuelve el default en blanco en vez de None, para no tener que estar
    chequeando en cada template si `config` existe."""
    fila = query("SELECT * FROM agencia_config WHERE agencia_id = ?", (agencia_id,), one=True)
    if fila is None:
        return dict(_CONFIG_AGENCIA_DEFAULT)
    return dict(fila)


# Fotos de muestra para habilitar la imagen principal en los listados de
# vehículos antes de tener fotos reales cargadas — se van alternando entre
# los vehículos que todavía no tienen ninguna foto propia (pedido de Daniel
# 15/09/2026). En cuanto un vehículo tiene su primera foto real (subida
# desde la ficha), esa pasa a ser la principal automáticamente y la de
# muestra deja de mostrarse para ese vehículo — no se guarda nada en
# `vehiculo_fotos`, es solo un reemplazo visual mientras no hay foto propia.
FOTOS_MUESTRA = ["img/muestra/auto1.jpg", "img/muestra/auto2.jpg"]


def foto_principal(vehiculo_id):
    """URL de la foto principal de un vehículo para mostrar en los listados:
    la primera foto real cargada (menor orden), o si todavía no tiene
    ninguna, una de las 2 fotos de muestra (alternando por id)."""
    from flask import url_for
    foto = query(
        "SELECT url FROM vehiculo_fotos WHERE vehiculo_id = ? ORDER BY orden, id LIMIT 1",
        (vehiculo_id,), one=True,
    )
    if foto:
        return foto["url"]
    return url_for("static", filename=FOTOS_MUESTRA[vehiculo_id % 2])


def obtener_catalogo():
    """Universo de Marca/Modelo/Versión ya usados en toda la app (precios_base
    + vehículos + pedidos + red + tomas + tasaciones), para que todos los
    formularios ofrezcan siempre las mismas opciones y no se generen
    duplicados por mayúsculas, tildes o espacios distintos.

    Devuelve {marca: {modelo: {version: [anios]}}} — el año de cada
    versión se suma para poder buscar/cargar empezando por el Año y que
    Marca/Modelo/Versión sugieran solo lo que corresponde a ese año (ver
    charla 13-14/09/2026). `anios` puede venir vacío cuando esa versión
    solo se vio en una fuente sin año propio (ej. un pedido de cliente sin
    permuta) — en ese caso no se filtra por año, para no ocultar datos por
    falta de ese dato puntual.

    Se recalcula en cada request (context_processor en app.py) así una
    marca/modelo/versión nueva cargada en cualquier módulo queda
    disponible para elegir en el resto al toque.
    """
    filas = query(
        """
        SELECT marca, modelo, version, anio FROM precios_base
        UNION ALL SELECT marca, modelo, version, anio FROM vehiculos
            WHERE marca IS NOT NULL AND TRIM(marca) != ''
        UNION ALL SELECT marca, modelo, version, NULL FROM pedidos_clientes
            WHERE marca IS NOT NULL AND TRIM(marca) != ''
        UNION ALL SELECT permuta_marca, permuta_modelo, permuta_version, permuta_anio FROM pedidos_clientes
            WHERE permuta_marca IS NOT NULL AND TRIM(permuta_marca) != ''
        UNION ALL SELECT marca, modelo, version, anio FROM red_publicaciones
            WHERE marca IS NOT NULL AND TRIM(marca) != ''
        UNION ALL SELECT marca, modelo, version, anio FROM tomas_vehiculo
            WHERE marca IS NOT NULL AND TRIM(marca) != ''
        UNION ALL SELECT marca, modelo, version, anio FROM tasaciones
            WHERE marca IS NOT NULL AND TRIM(marca) != ''
        """
    )
    catalogo = {}
    for fila in filas:
        marca, modelo, version, anio = fila["marca"], fila["modelo"], fila["version"], fila["anio"]
        if not marca:
            continue
        modelos = catalogo.setdefault(marca, {})
        if not modelo:
            continue
        versiones = modelos.setdefault(modelo, {})
        if not version:
            continue
        anios = versiones.setdefault(version, set())
        if anio is not None:
            anios.add(int(anio))

    for modelos in catalogo.values():
        for versiones in modelos.values():
            for version, anios in versiones.items():
                versiones[version] = sorted(anios)

    return catalogo
