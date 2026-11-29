import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { api, esGestion, esLecturaGlobal, getToken, NOMBRES, setToken } from './api'
import { URL_VERDE360, vieneDeVerde360 } from './verde360'
import Login from './pages/Login'
import { Credito } from './credito'
import LoginDemo from './pages/LoginDemo'
import GenerarLicencia from './pages/GenerarLicencia'
import { diasRestantes, enlaceWhatsApp, fechaCorta, guardarLicencia, licenciaGuardada, licenciaEnEnlace } from './licencia'
import PrimerIngreso from './pages/PrimerIngreso'
import Inicio from './pages/Inicio'
import EstadoCuenta from './pages/EstadoCuenta'
import Solicitudes from './pages/Solicitudes'
import SolicitudDetalle from './pages/SolicitudDetalle'
import NuevaSolicitud from './pages/NuevaSolicitud'
import Documentos from './pages/Documentos'
import Presupuesto from './pages/Presupuesto'
import Notificaciones from './pages/Notificaciones'
import AdminTablero from './pages/AdminTablero'
import AdminCartera from './pages/AdminCartera'
import AdminFacturacion from './pages/AdminFacturacion'
import AdminUsuarios from './pages/AdminUsuarios'
import AdminConfiguracion from './pages/AdminConfiguracion'
import Calendario from './pages/Calendario'
import MiUnidad from './pages/MiUnidad'
import Manual from './pages/Manual'
import AdminCenso from './pages/AdminCenso'
import AdminParqueaderos from './pages/AdminParqueaderos'
import AdminVencimientos from './pages/AdminVencimientos'
import Clasificados from './pages/Clasificados'
import Porteria from './pages/Porteria'
import Comunicados, { ComunicadoDetalle } from './pages/Comunicados'
import Asambleas, { AsambleaDetalle } from './pages/Asambleas'
import { PagoResultado, PagoSimulado } from './pages/Pagos'

const SesionCtx = createContext(null)
export const useSesion = () => useContext(SesionCtx)

export default function App() {
  const [usuario, setUsuario] = useState(null)
  const [cargando, setCargando] = useState(!!getToken())
  const [conjunto, setConjunto] = useState('Conjunto XXXX Ciudad Verde')
  const [salud, setSalud] = useState(null)
  const [conLicencia, setConLicencia] = useState(licenciaEnEnlace)

  // El nombre viene del servidor (NOMBRE_CONJUNTO), para no repetirlo en el código
  useEffect(() => {
    api.get('/api/salud').then(r => { setSalud(r); setConjunto(r.conjunto); document.title = r.conjunto })
      .catch(() => setSalud({}))
  }, [])

  const recargar = useCallback(async () => {
    if (!getToken()) { setUsuario(null); setCargando(false); return }
    try { setUsuario(await api.get('/api/auth/me')) } catch { setUsuario(null) }
    setCargando(false)
  }, [])

  useEffect(() => { recargar() }, [recargar])
  useEffect(() => {
    const salir = () => setUsuario(null)
    window.addEventListener('sesion-expirada', salir)
    return () => window.removeEventListener('sesion-expirada', salir)
  }, [])

  const ingresar = (token, u) => { setToken(token); setUsuario(u) }
  // La franja de prueba solo se muestra mientras la sesión abierta es la de la licencia
  const salir = () => { const l = licenciaGuardada(); if (l) guardarLicencia({ ...l, activa: false }); setToken(null); setUsuario(null) }

  if (cargando || !salud) return <div className="vacio">Cargando…</div>
  if (salud.licencias && window.location.pathname === '/licencias') return <GenerarLicencia salud={salud} conjunto={conjunto} />
  if (!usuario) {
    const soloLicencia = salud.demo && !salud.con_clave
    if (soloLicencia || (salud.licencias && conLicencia))
      return <LoginDemo onIngreso={ingresar} salud={salud} conjunto={conjunto} onUsuarioClave={soloLicencia ? null : () => setConLicencia(false)} />
    return <Login onIngreso={ingresar} conjunto={conjunto} onLicencia={salud.licencias ? () => setConLicencia(true) : null} usuariosDemo={salud.con_clave} />
  }
  if (usuario.debe_cambiar_password || !usuario.acepto_tratamiento_datos)
    return <PrimerIngreso usuario={usuario} onListo={recargar} onSalir={salir} />

  return (
    <SesionCtx.Provider value={{ usuario, recargar, salir, conjunto, salud, ingresar }}>
      <Marco>
        <Routes>
          <Route path="/" element={esLecturaGlobal(usuario) ? <AdminTablero /> : usuario.rol === 'porteria' ? <Porteria /> : <Inicio />} />
          <Route path="/porteria" element={<Porteria />} />
          <Route path="/comunicados" element={<Comunicados />} />
          <Route path="/comunicados/:id" element={<ComunicadoDetalle />} />
          <Route path="/asambleas" element={<Asambleas />} />
          <Route path="/asambleas/:id" element={<AsambleaDetalle />} />
          <Route path="/pagos/resultado" element={<PagoResultado />} />
          <Route path="/pagos/simulado/:referencia" element={<PagoSimulado />} />
          <Route path="/estado-cuenta" element={<EstadoCuenta />} />
          <Route path="/solicitudes" element={<Solicitudes />} />
          <Route path="/solicitudes/nueva" element={<NuevaSolicitud />} />
          <Route path="/solicitudes/:id" element={<SolicitudDetalle />} />
          <Route path="/documentos" element={<Documentos />} />
          <Route path="/presupuesto" element={<Presupuesto />} />
          <Route path="/notificaciones" element={<Notificaciones />} />
          <Route path="/calendario" element={<Calendario />} />
          <Route path="/mi-unidad" element={<MiUnidad />} />
          <Route path="/manual" element={<Manual />} />
          <Route path="/clasificados" element={<Clasificados />} />
          {esLecturaGlobal(usuario) && <Route path="/admin/censo" element={<AdminCenso />} />}
          {esLecturaGlobal(usuario) && <Route path="/admin/parqueaderos" element={<AdminParqueaderos />} />}
          {usuario.rol === 'administrador' && <Route path="/admin/vencimientos" element={<AdminVencimientos />} />}
          {esLecturaGlobal(usuario) && <Route path="/admin/cartera" element={<AdminCartera />} />}
          {esGestion(usuario) && <Route path="/admin/facturacion" element={<AdminFacturacion />} />}
          {esGestion(usuario) && <Route path="/admin/usuarios" element={<AdminUsuarios />} />}
          {esLecturaGlobal(usuario) && <Route path="/admin/configuracion" element={<AdminConfiguracion />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Marco>
    </SesionCtx.Provider>
  )
}

function Marco({ children }) {
  const { usuario, salir, conjunto, salud } = useSesion()
  const [abierto, setAbierto] = useState(false)
  const [sinLeer, setSinLeer] = useState(0)
  const loc = useLocation()

  useEffect(() => { setAbierto(false) }, [loc.pathname])
  // Con el menú abierto en el celular, la página de atrás no se desplaza (solo el menú)
  useEffect(() => { document.body.classList.toggle('menu-abierto', abierto); return () => document.body.classList.remove('menu-abierto') }, [abierto])
  useEffect(() => {
    api.get('/api/auth/notificaciones').then(n => setSinLeer(n.filter(x => !x.leida).length)).catch(() => {})
  }, [loc.pathname])

  const global = esLecturaGlobal(usuario)
  const gestion = esGestion(usuario)
  const portero = usuario.rol === 'porteria'
  const unidades = usuario.unidades.map(u => u.etiqueta).join(', ')
  const [comunicadosSinLeer, setComunicadosSinLeer] = useState(0)
  useEffect(() => {
    if (global || portero) return
    api.get('/api/comunicados/sin-leer').then(r => setComunicadosSinLeer(r.total)).catch(() => {})
  }, [loc.pathname, global, portero])

  // Accesos de la barra inferior en el celular: lo que más se usa según el rol
  const atajos = portero
    ? [['/', 'Portería', 'unidad'], ['/comunicados', 'Comunicados', 'campana'], ['/solicitudes', 'Solicitudes', 'solicitudes']]
    : global
    ? [['/', 'Tablero', 'inicio'], ['/solicitudes', 'Solicitudes', 'solicitudes'], ['/admin/censo', 'Censo', 'unidad'], ['/calendario', 'Calendario', 'calendario']]
    : [['/', 'Inicio', 'inicio'], ['/mi-unidad', 'Mi unidad', 'unidad'], ['/calendario', 'Calendario', 'calendario'], ['/solicitudes', 'Solicitudes', 'solicitudes']]

  return (
    <div className="app">
      <header className="barra-movil">
        <strong className="barra-movil-nombre">{conjunto}</strong>
        <NavLink to="/notificaciones" className="campana" aria-label={`Notificaciones${sinLeer ? `, ${sinLeer} sin leer` : ''}`}>
          <Icono n="campana" />{sinLeer > 0 && <span className="punto">{sinLeer}</span>}
        </NavLink>
      </header>
      <nav className="barra-inferior" aria-label="Navegación principal">
        {atajos.map(([to, txt, ic]) => <NavLink key={to} to={to} end={to === '/'}><Icono n={ic} /><span>{txt}</span></NavLink>)}
        <button className={abierto ? 'activa' : ''} onClick={() => setAbierto(true)} aria-label="Más opciones"><Icono n="menu" /><span>Más</span></button>
      </nav>
      {abierto && <div className="velo" onClick={() => setAbierto(false)} aria-hidden="true" />}
      <aside className={'lateral' + (abierto ? ' abierto' : '')}>
        <div className="fila" style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}>
          <div className="marca">{conjunto}<small>{global || portero ? NOMBRES.roles[usuario.rol] : unidades}</small></div>
          {abierto && <button className="cerrar-menu" onClick={() => setAbierto(false)} aria-label="Cerrar menú"><Icono n="cerrar" /></button>}
        </div>
        <nav className="nav">
          {portero ? <NavLink to="/" end>Portería</NavLink> : <NavLink to="/" end>{global ? 'Tablero' : 'Inicio'}</NavLink>}
          {!global && !portero && <NavLink to="/estado-cuenta">Estado de cuenta</NavLink>}
          {!global && !portero && <NavLink to="/mi-unidad">Mi unidad</NavLink>}
          <NavLink to="/comunicados">Comunicados {comunicadosSinLeer > 0 && <span className="punto">{comunicadosSinLeer}</span>}</NavLink>
          {!portero && <NavLink to="/asambleas">Asambleas</NavLink>}
          {(gestion || (!global && !portero)) && <NavLink to="/porteria">Portería{gestion ? '' : ' y paquetes'}</NavLink>}
          <NavLink to="/calendario">Calendario</NavLink>
          <NavLink to="/solicitudes">Solicitudes</NavLink>
          {!portero && <NavLink to="/clasificados">Negocios y clasificados</NavLink>}
          <NavLink to="/manual">Manual de convivencia</NavLink>
          <NavLink to="/documentos">Documentos</NavLink>
          {!portero && <NavLink to="/presupuesto">Presupuesto y gastos</NavLink>}
          <NavLink to="/notificaciones">Notificaciones {sinLeer > 0 && <span className="punto">{sinLeer}</span>}</NavLink>
          {global && <>
            <div className="nav-grupo">Administración</div>
            <NavLink to="/admin/cartera">Cartera</NavLink>
            <NavLink to="/admin/censo">Censo</NavLink>
            <NavLink to="/admin/parqueaderos">Parqueaderos</NavLink>
            {usuario.rol === 'administrador' && <NavLink to="/admin/vencimientos">Vencimientos</NavLink>}
            {gestion && <NavLink to="/admin/facturacion">Facturación y pagos</NavLink>}
            {gestion && <NavLink to="/admin/usuarios">Propietarios y usuarios</NavLink>}
            <NavLink to="/admin/configuracion">Configuración y auditoría</NavLink>
          </>}
          {vieneDeVerde360() && <a className="nav-verde" href={URL_VERDE360}>← Volver a Verde360</a>}
        </nav>
        <div className="usuario-lateral">
          <div><strong>{usuario.nombre}</strong></div>
          <div style={{ opacity: 0.75 }}>{usuario.email}</div>
          <button onClick={salir}>Cerrar sesión</button>
        </div>
        <Credito estilo={{ color: '#eef5f1', opacity: 0.7, padding: '10px 10px 0' }} />
      </aside>
      <main className="contenido">{salud?.licencias && <FranjaPrueba />}{children}</main>
    </div>
  )
}

// Franja del portal de demostración: de quién es la licencia, cuándo vence y cambio rápido de perfil
function FranjaPrueba() {
  const { usuario, salud, ingresar } = useSesion()
  const [cambiando, setCambiando] = useState(false)
  const [error, setError] = useState('')
  const lic = licenciaGuardada()
  if (!lic || !lic.perfil || (usuario.rol !== 'administrador' && usuario.rol !== 'propietario') || !lic.activa) return null
  const otro = usuario.rol === 'administrador' ? 'propietario' : 'administrador'
  const dias = diasRestantes(lic.vence)

  async function cambiar() {
    setCambiando(true); setError('')
    try {
      const r = await api.post('/api/auth/licencia', { codigo: lic.codigo, perfil: otro })
      guardarLicencia({ ...lic, ...r.licencia, activa: true })
      window.history.replaceState(null, '', '/')
      ingresar(r.access_token, r.usuario)
    } catch (e) { setError(e.message) }
    setCambiando(false)
  }

  const texto = `Hola, probé el portal de copropiedad de Verde360 para ${lic.conjunto} y quiero activarlo en mi conjunto.`
  return (
    <div className="franja-prueba" role="status">
      <div>
        <strong>Prueba · {lic.conjunto}</strong>
        <span> · viendo como {usuario.rol === 'administrador' ? 'administración' : 'propietario'} · vence el {fechaCorta(lic.vence)}{dias <= 3 ? ` (${dias === 0 ? 'hoy' : `en ${dias} día${dias === 1 ? '' : 's'}`})` : ''} · {salud.solo_consulta ? 'solo consulta' : 'datos ficticios'}</span>
        {error && <span className="franja-error"> · {error}</span>}
      </div>
      <div className="fila">
        <button className="secundario" disabled={cambiando} onClick={cambiar}>{cambiando ? 'Cambiando…' : `Ver como ${otro === 'administrador' ? 'administración' : 'propietario'}`}</button>
        <a className="boton" href={enlaceWhatsApp(salud.whatsapp || '573208303847', texto)} target="_blank" rel="noopener">Activar en mi conjunto</a>
      </div>
    </div>
  )
}

const TRAZOS = {
  inicio: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  unidad: 'M4 21V5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v16M15 9h4a1 1 0 0 1 1 1v11M2 21h20M8 8h3M8 12h3M8 16h3',
  calendario: 'M4 6a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1zM4 10h16M8 3v4M16 3v4',
  solicitudes: 'M4 5h16v11H9l-5 4z',
  menu: 'M4 7h16M4 12h16M4 17h16',
  campana: 'M6 16V11a6 6 0 1 1 12 0v5l2 2H4zM10 21h4',
  cerrar: 'M6 6l12 12M18 6L6 18',
}
export function Icono({ n }) {
  return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={TRAZOS[n]} /></svg>
}

export function Encabezado({ titulo, descripcion, children }) {
  return (
    <div className="encabezado">
      <div><h1>{titulo}</h1>{descripcion && <p>{descripcion}</p>}</div>
      {children && <div className="fila">{children}</div>}
    </div>
  )
}

export function Aviso({ tipo = 'error', children }) {
  if (!children) return null
  return <div className={`aviso ${tipo}`} role={tipo === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function Modal({ titulo, onCerrar, children }) {
  useEffect(() => {
    const k = e => e.key === 'Escape' && onCerrar()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onCerrar])
  return (
    <div className="modal-fondo" onClick={onCerrar}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={titulo} onClick={e => e.stopPropagation()}>
        <div className="fila" style={{ justifyContent: 'space-between', marginBottom: 16 }}>
          <h2>{titulo}</h2>
          <button className="texto" onClick={onCerrar}>Cerrar</button>
        </div>
        {children}
      </div>
    </div>
  )
}

// Hook sencillo para cargar datos
export function useDatos(ruta, deps = []) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const cargar = useCallback(() => {
    if (!ruta) return
    setError('')
    api.get(ruta).then(setDatos).catch(e => setError(e.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ruta, ...deps])
  useEffect(() => { cargar() }, [cargar])
  return { datos, error, recargar: cargar, setDatos }
}
