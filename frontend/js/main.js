// Aplicación principal
import { isAuthenticated, login, logout, getCurrentUser } from './auth.js';
import { initProveedores } from './modules/proveedores.js';
import { initArticulos } from './modules/articulos.js';
import { initArticuloDetalle } from './modules/articulo_detalle.js';
import { initDashboard } from './modules/dashboard.js';
import { initListasPrecios } from './modules/listas_precios.js';
import { initPlanificacion } from './modules/planificacion.js';
import { initCompetencia } from './modules/competencia.js';
import { initOrdenesCompra } from './modules/ordenes_compra.js';
import { initRequisiciones } from './modules/requisiciones.js';
import { initStock } from './modules/stock.js';
import { initFacturas } from './modules/facturas.js';
import { initPagos } from './modules/pagos.js';
import { initCuentaCorriente } from './modules/cuenta_corriente.js';
import { initUsuarios } from './modules/usuarios.js';
import { initNotifications } from './modules/notifications.js';

// Inicializar aplicación
document.addEventListener('DOMContentLoaded', () => {
    if (isAuthenticated()) {
        showMainApp();
    } else {
        showLoginScreen();
    }
});

function showLoginScreen() {
    document.getElementById('login-screen').style.display = 'flex';
    document.getElementById('main-app').style.display = 'none';
    
    // Manejar login
    document.getElementById('login-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const username = document.getElementById('username').value;
        const password = document.getElementById('password').value;
        const errorDiv = document.getElementById('login-error');
        
        try {
            showLoading();
            const user = await login(username, password);
            hideLoading();
            showMainApp();
        } catch (error) {
            hideLoading();
            errorDiv.textContent = error.message || 'Error al iniciar sesión';
            errorDiv.style.display = 'block';
        }
    });
}

function showMainApp() {
    document.getElementById('login-screen').style.display = 'none';
    document.getElementById('main-app').style.display = 'block';
    
    // Cargar datos de usuario
    const user = getCurrentUser();
    if (user) {
        document.getElementById('user-name').textContent = user.nombre_completo || user.username;
        document.getElementById('user-role').textContent = user.rol;
    }
    
    // Inicializar sistema de notificaciones
    initNotifications();
    
    // Configurar logout
    document.getElementById('logout-btn').addEventListener('click', logout);
    
    // Configurar navegación
    setupNavigation();
    
    // Escuchar cambios de hash para el router
    window.addEventListener('hashchange', handleRoute);
    
    // Ejecutar router inicial
    handleRoute();
}

function setupNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    
    navItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            const module = item.dataset.module;
            if (module) {
                window.location.hash = `#${module}`;
            }
        });
    });
}

async function handleRoute() {
    const hash = window.location.hash || '#dashboard';
    
    // Verificar si es la ruta de detalle de artículo: #articulos/:id
    const articuloDetalleMatch = hash.match(/^#articulos\/(\d+)/);
    
    let baseModule = 'dashboard';
    if (articuloDetalleMatch) {
        baseModule = 'articulos';
    } else {
        const cleanHash = hash.replace(/^#/, '').split('?')[0];
        if (cleanHash) {
            baseModule = cleanHash;
        }
    }
    
    // Marcar activo en el sidebar
    const navItems = document.querySelectorAll('.nav-item');
    navItems.forEach(nav => {
        if (nav.dataset.module === baseModule) {
            nav.classList.add('active');
        } else {
            nav.classList.remove('active');
        }
    });
    
    if (articuloDetalleMatch) {
        const articuloId = parseInt(articuloDetalleMatch[1]);
        const moduleTitle = document.getElementById('current-module-title');
        if (moduleTitle) moduleTitle.textContent = 'Detalle de Artículo';
        
        try {
            showLoading();
            await initArticuloDetalle(articuloId);
            hideLoading();
        } catch (error) {
            console.error('Error loading articulo detalle:', error);
            hideLoading();
        }
    } else {
        await loadModule(baseModule);
    }
}

async function loadModule(moduleName) {
    const contentArea = document.getElementById('content-area');
    const moduleTitle = document.getElementById('current-module-title');
    
    // Actualizar título
    const titles = {
        'dashboard': 'Dashboard',
        'proveedores': 'Proveedores',
        'articulos': 'Artículos',
        'listas-precios': 'Listas de Precios',
        'planificacion': 'Planificación',
        'competencia': 'Competencia',
        'ordenes-compra': 'Órdenes de Compra',
        'requisiciones': 'Requisiciones',
        'stock': 'Stock',
        'facturas': 'Facturas',
        'pagos': 'Órdenes de Pago',
        'cuenta-corriente': 'Cuenta Corriente',
        'usuarios': 'Usuarios'
    };
    
    moduleTitle.textContent = titles[moduleName] || moduleName;
    
    // Cargar módulo
    try {
        showLoading();
        
        switch (moduleName) {
            case 'dashboard':
                await initDashboard();
                break;
            case 'proveedores':
                await initProveedores();
                break;
            case 'articulos':
                await initArticulos();
                break;
            case 'listas-precios':
                await initListasPrecios();
                break;
            case 'planificacion':
                await initPlanificacion();
                break;
            case 'competencia':
                await initCompetencia();
                break;
            case 'ordenes-compra':
                await initOrdenesCompra();
                break;
            case 'requisiciones':
                await initRequisiciones();
                break;
            case 'stock':
                await initStock();
                break;
            case 'facturas':
                await initFacturas();
                break;
            case 'pagos':
                await initPagos();
                break;
            case 'cuenta-corriente':
                await initCuentaCorriente();
                break;
            case 'usuarios':
                await initUsuarios();
                break;
            default:
                contentArea.innerHTML = '<div class="card"><div class="card-body"><p>Módulo no encontrado</p></div></div>';
        }
        
        hideLoading();
    } catch (error) {
        console.error('Error loading module:', error);
        hideLoading();
        contentArea.innerHTML = '<div class="card"><div class="card-body"><p class="error-message">Error al cargar módulo</p></div></div>';
    }
}

function showLoading() {
    document.getElementById('loading-overlay').style.display = 'flex';
}

function hideLoading() {
    document.getElementById('loading-overlay').style.display = 'none';
}
