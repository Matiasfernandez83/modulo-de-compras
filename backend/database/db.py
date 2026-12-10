import re
import sqlite3
from pathlib import Path

from database.connection import get_db, get_db_path, IS_POSTGRES


def _sqlite_schema_to_pg(sql):
    """Traduce el DDL/DML de SQLite a PostgreSQL (tipos, autoincrement, INSERT OR IGNORE)."""
    sql = re.sub(r'INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT', 'SERIAL PRIMARY KEY', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bAUTOINCREMENT\b', '', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bDATETIME\b', 'TIMESTAMP', sql, flags=re.IGNORECASE)
    # SQLite usa BOOLEAN con 0/1; en PG lo dejamos como SMALLINT para no romper comparaciones = 1/0
    sql = re.sub(r'\bBOOLEAN\b', 'SMALLINT', sql, flags=re.IGNORECASE)
    # INSERT OR IGNORE ... ; → INSERT ... ON CONFLICT DO NOTHING ;
    sql = re.sub(
        r'INSERT\s+OR\s+IGNORE\b(.*?);',
        lambda m: 'INSERT' + m.group(1) + ' ON CONFLICT DO NOTHING;',
        sql, flags=re.IGNORECASE | re.DOTALL)
    return sql


def _table_exists(cursor, tabla):
    """Verifica si una tabla existe en la base de datos actual."""
    if IS_POSTGRES:
        cursor.execute("""
            SELECT 1 FROM information_schema.tables
            WHERE table_name = %s
        """, (tabla,))
        return cursor.fetchone() is not None
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,))
    return cursor.fetchone() is not None


def _column_exists(cursor, tabla, columna):
    """Verifica si una columna existe en una tabla."""
    if IS_POSTGRES:
        cursor.execute("""
            SELECT 1 FROM information_schema.columns
            WHERE table_name = %s AND column_name = %s
        """, (tabla, columna))
        return cursor.fetchone() is not None
    columnas = [fila[1] for fila in cursor.execute(f"PRAGMA table_info({tabla})").fetchall()]
    return columna in columnas


def _ensure_column(cursor, tabla, columna, definicion):
    """Agregar una columna si no existe (migración liviana para bases ya creadas)."""
    if not _column_exists(cursor, tabla, columna):
        definicion_pg = _sqlite_schema_to_pg(definicion) if IS_POSTGRES else definicion
        cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion_pg}")


def _run_schema(cursor, sql):
    """Ejecutar un archivo de esquema completo en la base configurada."""
    if IS_POSTGRES:
        cursor.execute(_sqlite_schema_to_pg(sql))
    else:
        cursor.executescript(sql)


def init_database():
    """Inicializa la base de datos (PostgreSQL o SQLite) con todos los esquemas."""
    db_dir = Path(__file__).parent

    conn = get_db()
    cursor = conn.cursor()

    # Verificar si la base de datos ya está creada (evita re-ejecutar DDL schemas en producción que requieran ser owner)
    base_ya_creada = _table_exists(cursor, 'usuarios')

    if not base_ya_creada:
        schemas = ['schema.sql', 'permissions_schema.sql', 'audit_schema.sql', 'notifications_schema.sql']
        for schema_name in schemas:
            schema_path = db_dir / schema_name
            if schema_path.exists():
                print(f"Aplicando esquema: {schema_name}...")
                _run_schema(cursor, schema_path.read_text(encoding='utf-8'))
            else:
                print(f"Advertencia: No se encontró el esquema {schema_name}")
    else:
        print("Base de datos ya existente: omitiendo re-ejecución de schemas DDL.")

    # Migraciones livianas sobre bases existentes (envolver en try/except para tolerar entornos con permisos restringidos)
    migraciones = [
        ('categorias', 'prefijo', 'TEXT'),
        ('articulos', 'subcategoria_id', 'INTEGER REFERENCES subcategorias(id)'),
        ('articulos', 'codigo_softland', 'TEXT'),
        ('articulos', 'rubro', 'TEXT'),
        ('articulos', 'subrubro', 'TEXT'),
        ('planificaciones', 'producto_id', 'INTEGER REFERENCES productos(id)'),
        ('planificaciones', 'cantidad_unidades', 'REAL DEFAULT 1'),
        # Taller que consume (equivale al "comedor" de Polaris): Fabricación / Mantenimiento
        ('planificaciones', 'taller', 'TEXT'),
        ('competencias', 'taller', 'TEXT'),
        # Fecha de entrega de la requisición (para desplegar la demanda por fecha, como Polaris)
        ('planificaciones', 'fecha_entrega', 'DATE'),
        # Punto de pedido del artículo (reposición de stock, estilo Polaris)
        ('articulos', 'punto_pedido', 'REAL DEFAULT 0'),
        # Lista de precios con la que se armó la OC/factura (trazabilidad, estilo Polaris)
        ('comprobantes', 'lista_precios_id', 'INTEGER'),
        # Otros conceptos (percepciones) de la factura, estilo Polaris
        ('comprobantes', 'otros_conceptos', 'REAL DEFAULT 0')
    ]
    for tabla, columna, definicion in migraciones:
        try:
            _ensure_column(cursor, tabla, columna, definicion)
            conn.commit()
        except Exception as e:
            print(f"Nota: No se pudo agregar la columna {tabla}.{columna} ({e})")
            conn.rollback()

    # Tablas nuevas idempotentes (aditivas) para bases ya creadas
    tablas_nuevas = [
        # Movimientos de stock (ingresos por recepción, egresos por consumo de fabricación)
        """CREATE TABLE IF NOT EXISTS stock_movimientos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            articulo_id INTEGER NOT NULL,
            deposito_id INTEGER,
            tipo TEXT CHECK(tipo IN ('ingreso', 'egreso', 'ajuste')),
            cantidad REAL NOT NULL,
            motivo TEXT,
            comprobante_id INTEGER,
            fecha DATETIME DEFAULT CURRENT_TIMESTAMP,
            usuario_id INTEGER,
            FOREIGN KEY (articulo_id) REFERENCES articulos(id),
            FOREIGN KEY (deposito_id) REFERENCES depositos(id),
            FOREIGN KEY (comprobante_id) REFERENCES comprobantes(id)
        )""",
        # Otros conceptos / percepciones de una factura (ej. Percepción IIBB)
        """CREATE TABLE IF NOT EXISTS comprobante_otros_conceptos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            comprobante_id INTEGER NOT NULL,
            detalle TEXT,
            porcentaje REAL DEFAULT 0,
            total REAL NOT NULL,
            FOREIGN KEY (comprobante_id) REFERENCES comprobantes(id)
        )""",
        # Orden de pago (cabecera): imputa facturas con valores + retenciones [estilo Polaris]
        """CREATE TABLE IF NOT EXISTS ordenes_pago (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT NOT NULL,
            fecha DATE NOT NULL,
            proveedor_id INTEGER NOT NULL,
            periodo_contable TEXT,
            total_imputado REAL DEFAULT 0,
            total_valores REAL DEFAULT 0,
            total_retenciones REAL DEFAULT 0,
            total_a_pagar REAL DEFAULT 0,
            observaciones TEXT,
            comprobante_id INTEGER,
            usuario_id INTEGER,
            fecha_creacion DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (proveedor_id) REFERENCES proveedores(id),
            FOREIGN KEY (comprobante_id) REFERENCES comprobantes(id)
        )""",
        # Facturas imputadas por una orden de pago (permite pago parcial)
        """CREATE TABLE IF NOT EXISTS orden_pago_facturas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orden_pago_id INTEGER NOT NULL,
            factura_id INTEGER NOT NULL,
            monto_imputado REAL NOT NULL,
            FOREIGN KEY (orden_pago_id) REFERENCES ordenes_pago(id),
            FOREIGN KEY (factura_id) REFERENCES comprobantes(id)
        )""",
        # Valores de una orden de pago (cheque / eCheq / transferencia / efectivo)
        """CREATE TABLE IF NOT EXISTS orden_pago_valores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orden_pago_id INTEGER NOT NULL,
            tipo TEXT,
            banco TEXT,
            numero TEXT,
            fecha_cobranza DATE,
            monto REAL NOT NULL,
            FOREIGN KEY (orden_pago_id) REFERENCES ordenes_pago(id)
        )""",
        # Retenciones impositivas de una orden de pago
        """CREATE TABLE IF NOT EXISTS orden_pago_retenciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orden_pago_id INTEGER NOT NULL,
            tipo TEXT,
            base REAL DEFAULT 0,
            porcentaje REAL DEFAULT 0,
            monto REAL NOT NULL,
            FOREIGN KEY (orden_pago_id) REFERENCES ordenes_pago(id)
        )"""
    ]
    for ddl in tablas_nuevas:
        try:
            cursor.execute(_sqlite_schema_to_pg(ddl) if IS_POSTGRES else ddl)
            conn.commit()
        except Exception as e:
            print(f"Nota: No se pudo crear tabla nueva ({e})")
            conn.rollback()

    # Cargar catálogo inicial si aplica
    try:
        from database.seed_catalogo import seed_catalogo
        sembrados = seed_catalogo(conn)
        if sembrados:
            print(f"   Catálogo inicial cargado: {sembrados} artículos")
    except Exception as e:
        print(f"Nota al cargar catálogo inicial: {e}")
        conn.rollback()

    # Cargar estructuras de producto si aplica
    try:
        from database.seed_bom import seed_bom
        bom = seed_bom(conn)
        if bom:
            print(f"   Estructuras de producto cargadas: {bom} renglones de materiales")
    except Exception as e:
        print(f"Nota al cargar BOM: {e}")
        conn.rollback()

    # Crear usuario admin por defecto si no existe
    try:
        from werkzeug.security import generate_password_hash
        admin_password = generate_password_hash('admin123')
        cursor.execute("""
            INSERT OR IGNORE INTO usuarios (username, email, password_hash, nombre_completo, rol)
            VALUES (?, ?, ?, ?, ?)
        """, ('admin', 'admin@gestion-compras.com', admin_password, 'Administrador', 'admin'))
        conn.commit()
    except Exception as e:
        print(f"Nota al verificar usuario admin: {e}")
        conn.rollback()

    conn.close()

    motor = 'PostgreSQL' if IS_POSTGRES else f'SQLite ({get_db_path()})'
    print(f"[OK] Base de datos totalmente inicializada en: {motor}")
    return motor


if __name__ == '__main__':
    init_database()
