import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { descargar, esGestion, esLecturaGlobal, fecha, NOMBRES } from '../api'
import { Aviso, Encabezado, useDatos, useSesion } from '../App'

export function Semaforo({ s }) {
  if (s.color === 'gris') return <span className="semaforo gris">Atendida</span>
  const d = s.dias_restantes
  const txt = d < 0 ? `Vencida hace ${-d} día${d === -1 ? '' : 's'} hábil${d === -1 ? '' : 'es'}`
    : d === 0 ? 'Vence hoy' : `${d} día${d === 1 ? '' : 's'} hábil${d === 1 ? '' : 'es'}`
  return <span className={`semaforo ${s.color}`}>{txt}</span>
}

export default function Solicitudes() {
  const { usuario } = useSesion()
  const nav = useNavigate()
  const [estado, setEstado] = useState('')
  const [tipo, setTipo] = useState('')
  const [q, setQ] = useState('')
  const [categoria, setCategoria] = useState('')
  const [prioridad, setPrioridad] = useState('')
  const [responsable, setResponsable] = useState('')
  const [emergencia, setEmergencia] = useState(false)
  const params = new URLSearchParams()
  if (estado) params.set('estado', estado)
  if (tipo) params.set('tipo', tipo)
  if (q.length > 2) params.set('q', q)
  if (categoria) params.set('categoria', categoria)
  if (prioridad) params.set('prioridad', prioridad)
  if (responsable) params.set('responsable', responsable)
  if (emergencia) params.set('emergencia', 'true')
  const { datos, error } = useDatos(`/api/solicitudes?${params}`)
  const puedeRadicar = !['consejo', 'revisor_fiscal'].includes(usuario.rol)
  const global = esLecturaGlobal(usuario)
  const gestion = esGestion(usuario)

  return (
    <>
      <Encabezado titulo="Solicitudes"
        descripcion="Cada solicitud tiene número de radicado y fecha límite de respuesta en días hábiles.">
        <div className="fila">
          {global && <button className="secundario" onClick={() => descargar(`/api/solicitudes/exportar.xlsx?${params}`, 'solicitudes.xlsx')}>Exportar a Excel</button>}
          {puedeRadicar && <Link className="boton" to="/solicitudes/nueva">Radicar una solicitud</Link>}
        </div>
      </Encabezado>
      <div className="panel">
        <div className="formulario-2 filtros" style={{ marginBottom: 16 }}>
          <label>Buscar<input value={q} onChange={e => setQ(e.target.value)} placeholder="Asunto o radicado" /></label>
          <label>Estado
            <select value={estado} onChange={e => setEstado(e.target.value)}>
              <option value="">Todos</option>
              <option value="abiertas">Abiertas (radicadas y en trámite)</option>
              {Object.entries(NOMBRES.estados).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label>Tipo
            <select value={tipo} onChange={e => setTipo(e.target.value)}>
              <option value="">Todos</option>
              {Object.entries(NOMBRES.tipos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          {global && <>
            <label>Categoría
              <select value={categoria} onChange={e => setCategoria(e.target.value)}>
                <option value="">Todas</option>
                {Object.entries(NOMBRES.categoriasSolicitud).filter(([k]) => k !== 'sin_clasificar')
                  .map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <label>Prioridad
              <select value={prioridad} onChange={e => setPrioridad(e.target.value)}>
                <option value="">Todas</option>
                {Object.entries(NOMBRES.prioridades).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            {gestion && <label>Responsable
              <select value={responsable} onChange={e => setResponsable(e.target.value)}>
                <option value="">Cualquiera</option>
                <option value="yo">Asignadas a mí</option>
                <option value="sin_asignar">Sin asignar</option>
              </select>
            </label>}
            <label className="casilla" style={{ alignSelf: 'end', minHeight: 44 }}>
              <input type="checkbox" checked={emergencia} onChange={e => setEmergencia(e.target.checked)} /> Solo emergencias
            </label>
          </>}
        </div>
        <Aviso>{error}</Aviso>
        {datos && datos.length === 0 && <p className="vacio">No hay solicitudes con esos filtros.</p>}
        {datos && datos.length > 0 &&
          <div className="tabla-scroll"><table>
            <thead><tr><th>Asunto</th><th>Estado</th><th>Plazo de respuesta</th><th>Radicada</th></tr></thead>
            <tbody>{datos.map(s => (
              <tr key={s.id} className="clic" onClick={() => nav(`/solicitudes/${s.id}`)}>
                <td>{s.es_emergencia && <span className="etiqueta emergencia" style={{ marginRight: 6 }}>Emergencia</span>}
                  {s.prioridad === 'alta' && !s.es_emergencia && <span className="etiqueta prioridad-alta" style={{ marginRight: 6 }}>Alta</span>}
                  <strong>{s.asunto}</strong>
                  <div className="peq suave"><span className="num">{s.radicado}</span> · {NOMBRES.tipos[s.tipo]}{s.unidad && ` · ${s.unidad}`}{usuario.rol !== 'propietario' && ` · ${s.solicitante}`}</div>
                  {global && (s.responsable || s.categoria) && <div className="peq suave">
                    {[s.categoria && NOMBRES.categoriasSolicitud[s.categoria], s.responsable && `A cargo: ${s.responsable}`].filter(Boolean).join(' · ')}</div>}</td>
                <td><span className={`estado ${s.estado}`}>{NOMBRES.estados[s.estado]}</span></td>
                <td><Semaforo s={s} /><div className="peq suave">Límite {fecha(s.fecha_limite)}</div></td>
                <td style={{ whiteSpace: 'nowrap' }}>{fecha(s.fecha_radicado)}</td>
              </tr>))}
            </tbody>
          </table></div>}
      </div>
    </>
  )
}
