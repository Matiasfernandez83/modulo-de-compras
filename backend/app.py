import sys
import os

# Garantizar que el directorio 'backend' esté en sys.path
# Esto es necesario para que gunicorn encuentre todos los módulos en Render
_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from datetime import datetime, timezone, timedelta
from flask import Flask, jsonify, send_from_directory, request, session
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

# Inicializar extensiones
bcrypt = Bcrypt()

def create_app():
    """Factory para crear la aplicación Flask"""
    
    # Calcular path al frontend (una carpeta arriba del backend)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    frontend_dir = os.path.join(base_dir, '..', 'frontend')
    
    app = Flask(__name__, static_folder=None)
    
    # Cargar configuración
    app.config.from_object('config.Config')
    
    # Inicializar extensiones
    bcrypt.init_app(app)
    # CORS: la lista de orígenes vive en config.py
    CORS(app, origins=app.config['CORS_ORIGINS'], supports_credentials=True)
    
    # Crear directorios necesarios
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['EXPORT_FOLDER'], exist_ok=True)
    
    # Registrar blueprints
    from routes.auth import auth_bp
    from routes.usuarios import usuarios_bp
    from routes.proveedores import proveedores_bp
    from routes.articulos import articulos_bp
    from routes.listas_precios import listas_precios_bp
    from routes.competencia import competencia_bp
    from routes.ordenes_compra import ordenes_compra_bp
    from routes.upload import upload_bp
    from routes.dashboard import dashboard_bp
    from routes.export import export_bp
    from routes.matching import matching_bp
    from routes.planificacion import planificacion_bp
    from routes.requisiciones import requisiciones_bp
    from routes.stock import stock_bp
    from routes.productos import productos_bp
    from routes.notifications import notifications_bp
    from routes.audit import audit_bp
    from routes.facturas import facturas_bp
    from routes.pagos import pagos_bp
    from routes.cuenta_corriente import cuenta_corriente_bp
    
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(usuarios_bp, url_prefix='/api/usuarios')
    app.register_blueprint(proveedores_bp, url_prefix='/api/proveedores')
    app.register_blueprint(articulos_bp, url_prefix='/api/articulos')
    app.register_blueprint(listas_precios_bp, url_prefix='/api/listas-precios')
    app.register_blueprint(competencia_bp, url_prefix='/api/competencia')
    app.register_blueprint(ordenes_compra_bp, url_prefix='/api/ordenes-compra')
    app.register_blueprint(upload_bp, url_prefix='/api/upload')
    app.register_blueprint(dashboard_bp, url_prefix='/api/dashboard')
    app.register_blueprint(export_bp, url_prefix='/api/export')
    app.register_blueprint(matching_bp, url_prefix='/api/matching')
    app.register_blueprint(planificacion_bp, url_prefix='/api/planificacion')
    app.register_blueprint(requisiciones_bp, url_prefix='/api/requisiciones')
    app.register_blueprint(stock_bp, url_prefix='/api/stock')
    app.register_blueprint(productos_bp, url_prefix='/api/productos')
    app.register_blueprint(notifications_bp, url_prefix='/api/notifications')
    app.register_blueprint(audit_bp, url_prefix='/api/audit')
    app.register_blueprint(facturas_bp, url_prefix='/api/facturas')
    app.register_blueprint(pagos_bp, url_prefix='/api/pagos')
    app.register_blueprint(cuenta_corriente_bp, url_prefix='/api/cuenta-corriente')
    
    # Ruta de healthcheck
    @app.route('/api/health')
    def health():
        return {'status': 'ok', 'message': 'API funcionando correctamente'}

    # Cerrar la sesión tras 30 min de inactividad (se renueva con cada request)
    @app.before_request
    def _idle_timeout():
        if not session.get('user_id'):
            return
        now = datetime.now(timezone.utc)
        last = session.get('last_activity')
        if last:
            try:
                if now - datetime.fromisoformat(last) > timedelta(minutes=30):
                    session.clear()
                    return jsonify({'error': 'Sesión expirada por inactividad'}), 401
            except ValueError:
                pass
        session['last_activity'] = now.isoformat()

    # Encabezados de seguridad (setdefault para no pisar los propios, p.ej. de PDF)
    @app.after_request
    def _security_headers(resp):
        resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
        resp.headers.setdefault('X-Frame-Options', 'DENY')
        resp.headers.setdefault('Referrer-Policy', 'same-origin')
        resp.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        resp.headers.setdefault('X-Permitted-Cross-Domain-Policies', 'none')
        resp.headers.setdefault('Content-Security-Policy',
            "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if app.config.get('SESSION_COOKIE_SECURE'):
            resp.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        if session.get('user_id') and request.path.startswith('/api/'):
            resp.headers.setdefault('Cache-Control', 'no-store')
        return resp

    # /salud: 200 si la app y la base responden (para healthCheckPath de Render)
    @app.route('/salud')
    def salud():
        try:
            from database.db import get_db
            conn = get_db(); conn.cursor().execute('SELECT 1'); conn.close()
        except Exception:
            app.logger.exception('Healthcheck DB falló')
            return jsonify({'status': 'error'}), 503
        return jsonify({'status': 'ok'}), 200

    # Páginas de error propias (HTML para el navegador, JSON para la API)
    _MENSAJES = {
        404: 'No encontramos la página que buscás.',
        405: 'Esa acción no está permitida acá.',
        429: 'Demasiados intentos. Esperá unos minutos y probá de nuevo.',
        500: 'Tuvimos un problema interno. Ya quedó registrado.',
    }

    def _pagina_error(code, msg):
        return f"""<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Error {code} · Gestión de Compras</title>
<style>body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:#0f172a;color:#e2e8f0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;text-align:center}}
.box{{padding:32px}}.cod{{font-size:4rem;font-weight:800;color:#dc2626;margin:0}}
h1{{font-size:1.25rem;font-weight:600}}a{{display:inline-block;margin-top:20px;padding:10px 20px;
background:#dc2626;color:#fff;border-radius:8px;text-decoration:none;font-weight:600}}</style>
</head><body><div class="box"><p class="cod">{code}</p><h1>{msg}</h1>
<a href="/">Volver al inicio</a></div></body></html>""", code

    @app.errorhandler(Exception)
    def handle_unexpected_error(e):
        code = e.code if isinstance(e, HTTPException) else 500
        if code == 500:
            app.logger.exception('Error no controlado')
        quiere_html = (not request.path.startswith('/api/')
                       and 'text/html' in (request.headers.get('Accept') or ''))
        if quiere_html:
            return _pagina_error(code, _MENSAJES.get(code, 'Ocurrió un error.'))
        msg = e.description if isinstance(e, HTTPException) else 'Error interno del servidor'
        return jsonify({'error': msg}), code
    
    # Servir el frontend estático desde el mismo servidor
    # Así la app y la API están en el mismo origen: http://localhost:3000
    @app.route('/', defaults={'path': ''})
    @app.route('/<path:path>')
    def serve_frontend(path):
        if path and os.path.exists(os.path.join(frontend_dir, path)):
            return send_from_directory(frontend_dir, path)
        return send_from_directory(frontend_dir, 'index.html')
    
    return app

# Exponer 'app' a nivel de módulo para gunicorn (Render)
app = create_app()

if __name__ == '__main__':
    app.run(host=os.getenv('HOST', '127.0.0.1'), port=int(os.getenv('PORT', 3000)), debug=os.getenv('FLASK_ENV') != 'production')


