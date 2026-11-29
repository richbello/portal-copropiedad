import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api, descargar, esGestion, fecha, fechaHora, NOMBRES } from '../api'
import { Aviso, Encabezado, useDatos, useSesion } from '../App'
import { Semaforo } from './Solicitudes'

const ROLES_GESTION = ['administrador', 'contador']

export function Estrellas({ valor, onElegir, tam = '1.4rem' }) {
  return (
    <span className="estrellas" role={onElegir ? 'radiogroup' : 'img'} aria-label={`${valor || 0} de 5`}>
      {[1, 2, 3, 4, 5].map(n => onElegir
        ? <button key={n} type="button" role="radio" aria-checked={valor === n} aria-label={`${n} de 5`}
            className={n <= (valor || 0) ? 'llena' : ''} style={{ fontSize: tam }} onClick={() => onElegir(n)}>★</button>
        : <span key={n} className={n <= (valor || 0) ? 'llena' : ''} style={{ fontSize: tam }}>★</span>)}
    </span>
  )
}

// Panel lateral de la administración: responsable, ejecutor y clasificación
function PanelGestion({ s, onCambio }) {
  const { datos: responsables } = useDatos('/api/solicitudes/responsables')
  const [f, setF] = useState(null)
  const [error, setError] = useState('')
  const [guardado, setGuardado] = useState(false)
  useEffect(() => {
    setF({ responsable_id: s.responsable_id || '', ejecutor: s.ejecutor || '', prioridad: s.prioridad,
      categoria: s.categoria || '', lugar: s.lugar || '', es_emergencia: s.es_emergencia, es_garantia: s.es_garantia })
  }, [s])
  if (!f) return null
  const set = k => e => { setGuardado(false); setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }) }

  async function guardar(e) {
    e.preventDefault()
    setError('')
    const cuerpo = { ...f, responsable_id: f.responsable_id ? Number(f.responsable_id) : null }
    try { onCambio(await api.patch(`/api/solicitudes/${s.id}/gestion`, cuerpo)); setGuardado(true) } catch (err) { setError(err.message) }
  }

  return (
    <form className="panel formulario" onSubmit={guardar}>
      <h3 style={{ margin: 0 }}>Gestión interna</h3>
      <label>Responsable
        <select value={f.responsable_id} onChange={set('responsable_id')}>
          <option value="">Sin asignar</option>
          {responsables?.map(r => <option key={r.id} value={r.id}>{r.nombre}</option>)}
        </select>
      </label>
      <label>Quién ejecuta<span className="ayuda">Todero, contratista o proveedor</span>
        <input maxLength={120} value={f.ejecutor} onChange={set('ejecutor')} placeholder="Ej.: Plomería Gómez" />
      </label>
      <label>Prioridad
        <select value={f.prioridad} onChange={set('prioridad')}>
          {Object.entries(NOMBRES.prioridades).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <label>Categoría
        <select value={f.categoria} onChange={set('categoria')}>
          <option value="">Sin clasificar</option>
          {Object.entries(NOMBRES.categoriasSolicitud).filter(([k]) => k !== 'sin_clasificar')
            .map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <label>Lugar
        <select value={f.lugar} onChange={set('lugar')}>
          <option value="">Sin indicar</option>
          {Object.entries(NOMBRES.lugares).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <label className="casilla"><input type="checkbox" checked={f.es_emergencia} onChange={set('es_emergencia')} /> Emergencia</label>
      <label className="casilla"><input type="checkbox" checked={f.es_garantia} onChange={set('es_garantia')} /> Garantía de la constructora</label>
      <Aviso>{error}</Aviso>
      {guardado && <div className="aviso ok peq">Cambios guardados</div>}
      <div><button>Guardar gestión</button></div>
    </form>
  )
}

// El residente califica la atención o reabre la solicitud
function PanelCierre({ s, onCambio, diasParaReabrir }) {
  const { datos: cat } = useDatos('/api/solicitudes/catalogo')
  const [nota, setNota] = useState(s.calificacion || 0)
  const [motivos, setMotivos] = useState(s.calificacion_motivos || [])
  const [comentario, setComentario] = useState(s.calificacion_comentario || '')
  const [reabriendo, setReabriendo] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [error, setError] = useState('')
  const [gracias, setGracias] = useState(false)
  const alternar = m => setMotivos(motivos.includes(m) ? motivos.filter(x => x !== m) : [...motivos, m])

  async function calificar(e) {
    e.preventDefault()
    setError('')
    try {
      onCambio(await api.post(`/api/solicitudes/${s.id}/calificar`, { calificacion: nota, motivos, comentario }))
      setGracias(true)
    } catch (err) { setError(err.message) }
  }

  async function reabrir(e) {
    e.preventDefault()
    setError('')
    const fd = new FormData()
    fd.append('motivo', motivo)
    try { onCambio(await api.post(`/api/solicitudes/${s.id}/reabrir`, fd)); setReabriendo(false); setMotivo('') } catch (err) { setError(err.message) }
  }

  return (
    <section className="panel pila">
      {!reabriendo && <form className="formulario" onSubmit={calificar}>
        <h3 style={{ margin: 0 }}>{s.calificacion ? 'Su calificación' : '¿Cómo lo atendimos?'}</h3>
        <Estrellas valor={nota} onElegir={n => { setNota(n); setGracias(false) }} tam="1.8rem" />
        {nota > 0 && <>
          <div className="fila peq">
            {(cat?.motivos_calificacion || []).map(m => (
              <button key={m} type="button" className={`chip ${motivos.includes(m) ? 'activo' : ''}`} aria-pressed={motivos.includes(m)}
                onClick={() => alternar(m)}>{NOMBRES.motivosCalificacion[m]}</button>))}
          </div>
          <label>Comentario (opcional)<textarea maxLength={1000} value={comentario} onChange={e => setComentario(e.target.value)} style={{ minHeight: 60 }} /></label>
          <div><button>{s.calificacion ? 'Actualizar calificación' : 'Enviar calificación'}</button></div>
        </>}
        {gracias && <div className="aviso ok peq">Gracias. Su opinión ayuda a mejorar la administración.</div>}
      </form>}

      {s.puede_reabrir && !reabriendo &&
        <p className="peq suave" style={{ margin: 0 }}>¿No quedó resuelta?{' '}
          <button type="button" className="texto" onClick={() => setReabriendo(true)}>Reabrir la solicitud</button>
          <span className="ayuda"> Puede hacerlo hasta {diasParaReabrir} días después de atendida.</span></p>}
      {reabriendo && <form className="formulario" onSubmit={reabrir}>
        <h3 style={{ margin: 0 }}>Reabrir la solicitud</h3>
        <label>¿Qué quedó pendiente?<textarea required minLength={10} value={motivo} onChange={e => setMotivo(e.target.value)} /></label>
        <div className="fila"><button>Reabrir</button>
          <button type="button" className="secundario" onClick={() => setReabriendo(false)}>Cancelar</button></div>
      </form>}
      <Aviso>{error}</Aviso>
    </section>
  )
}

export default function SolicitudDetalle() {
  const { id } = useParams()
  const { usuario } = useSesion()
  const loc = useLocation()
  const { datos: s, error, setDatos } = useDatos(`/api/solicitudes/${id}`)
  const { datos: cat } = useDatos('/api/solicitudes/catalogo')
  const [texto, setTexto] = useState('')
  const [estado, setEstado] = useState('')
  const [interna, setInterna] = useState(false)
  const [archivos, setArchivos] = useState([])
  const [errorEnvio, setErrorEnvio] = useState('')
  const gestion = esGestion(usuario)
  const soloLectura = ['consejo', 'revisor_fiscal'].includes(usuario.rol)

  async function enviar(e) {
    e.preventDefault()
    setErrorEnvio('')
    const fd = new FormData()
    fd.append('texto', texto)
    if (interna) fd.append('interna', 'true')
    else if (estado) fd.append('estado', estado)
    if (!interna) archivos.forEach(a => fd.append('archivos', a))
    try {
      setDatos(await api.post(`/api/solicitudes/${id}/mensajes`, fd))
      setTexto(''); setEstado(''); setArchivos([]); setInterna(false); e.target.reset()
    } catch (err) { setErrorEnvio(err.message) }
  }

  if (error) return <Aviso>{error}</Aviso>
  if (!s) return <p className="vacio">Cargando…</p>
  const atendida = ['respondida', 'cerrada'].includes(s.estado)
  const esSolicitante = !gestion && !soloLectura

  return (
    <>
      <p style={{ marginBottom: 12 }}><Link to="/solicitudes">Volver a solicitudes</Link></p>
      {loc.state?.nueva && <div className="aviso ok" style={{ marginBottom: 16 }}>
        Su solicitud quedó radicada con el número <strong>{s.radicado}</strong>. Le avisaremos cuando la administración responda.</div>}
      <Encabezado titulo={s.asunto} descripcion={`${s.radicado} · ${NOMBRES.tipos[s.tipo]}`}>
        <button className="secundario" onClick={() => descargar(`/api/solicitudes/${s.id}/constancia.pdf`)}>Descargar constancia</button>
      </Encabezado>
      {(s.es_emergencia || s.es_garantia || s.reaperturas > 0) &&
        <div className="fila" style={{ marginBottom: 12 }}>
          {s.es_emergencia && <span className="etiqueta emergencia">Emergencia</span>}
          {s.es_garantia && <span className="etiqueta garantia">Garantía constructora</span>}
          {s.reaperturas > 0 && <span className="etiqueta reabierta">Reabierta {s.reaperturas} {s.reaperturas === 1 ? 'vez' : 'veces'}</span>}
        </div>}

      <div className="rejilla detalle-rejilla">
        <div className="pila">
          <section className="panel">
            <div className="autor peq suave">{s.solicitante}{s.unidad && `, ${s.unidad}`}, {fechaHora(s.fecha_radicado)}
              {s.canal !== 'portal' && ` · recibida por ${NOMBRES.canales[s.canal]?.toLowerCase()}`}</div>
            <p style={{ whiteSpace: 'pre-wrap', marginTop: 8 }}>{s.descripcion}</p>
            {s.zona_comun && <p className="aviso info" style={{ marginTop: 12 }}>Reserva de {s.zona_comun} para el {fecha(s.fecha_reserva)}</p>}
          </section>

          {s.mensajes.length > 0 && <section className="hilo">
            {s.mensajes.map(m => {
              const deAdmin = ROLES_GESTION.includes(m.rol)
              return <div key={m.id}>
                {m.estado_nuevo && <div className="cambio-estado">Estado cambiado a {NOMBRES.estados[m.estado_nuevo].toLowerCase()}</div>}
                <div className={`mensaje ${m.interna ? 'interna' : deAdmin ? 'admin' : 'propio'}`}
                  style={{ marginLeft: deAdmin ? 0 : 'auto' }}>
                  <div className="autor">{m.interna && <strong>Nota interna · </strong>}{m.autor}, {fechaHora(m.fecha)}</div>
                  <div style={{ whiteSpace: 'pre-wrap' }}>{m.texto}</div>
                </div>
              </div>
            })}
          </section>}

          {esSolicitante && atendida && <PanelCierre s={s} onCambio={setDatos} diasParaReabrir={cat?.dias_para_reabrir ?? 30} />}

          {!soloLectura && (s.estado !== 'cerrada' || gestion) &&
            <form className={`panel formulario ${interna ? 'modo-interno' : ''}`} onSubmit={enviar}>
              {gestion && <div className="fila" role="tablist">
                <button type="button" role="tab" aria-selected={!interna} className={`chip ${!interna ? 'activo' : ''}`} onClick={() => setInterna(false)}>Respuesta al residente</button>
                <button type="button" role="tab" aria-selected={interna} className={`chip ${interna ? 'activo' : ''}`} onClick={() => setInterna(true)}>Nota interna</button>
              </div>}
              <label>{interna ? 'Nota interna (el residente no la ve)' : gestion ? 'Respuesta de la administración' : 'Agregar un mensaje'}
                <textarea required value={texto} onChange={e => setTexto(e.target.value)} style={{ minHeight: 90 }} />
              </label>
              {!interna && <div className="formulario-2">
                {gestion && <label>Cambiar estado
                  <select value={estado} onChange={e => setEstado(e.target.value)}>
                    <option value="">Mantener ({NOMBRES.estados[s.estado]})</option>
                    {Object.entries(NOMBRES.estados).filter(([k]) => k !== s.estado).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </select>
                </label>}
                <label>Adjuntos<input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx" onChange={e => setArchivos([...e.target.files])} /></label>
              </div>}
              <Aviso>{errorEnvio}</Aviso>
              <div><button>{interna ? 'Guardar nota interna' : gestion ? 'Enviar respuesta' : 'Enviar mensaje'}</button></div>
            </form>}
        </div>

        <aside className="pila">
          <div className="panel pila">
            <div><div className="peq suave">Estado</div><span className={`estado ${s.estado}`}>{NOMBRES.estados[s.estado]}</span></div>
            <div><div className="peq suave">Fecha límite de respuesta</div><strong>{fecha(s.fecha_limite)}</strong><div><Semaforo s={s} /></div></div>
            {s.fecha_cierre && <div><div className="peq suave">Atendida</div>{fechaHora(s.fecha_cierre)}
              {s.cerrada_fuera_plazo && <div className="peq" style={{ color: 'var(--rojo)' }}>Fuera del plazo</div>}</div>}
            {s.prioridad !== 'normal' && <div><div className="peq suave">Prioridad</div><span className={`etiqueta prioridad-${s.prioridad}`}>{NOMBRES.prioridades[s.prioridad]}</span></div>}
            {(s.categoria || s.lugar) && <div><div className="peq suave">Clasificación</div>
              {[NOMBRES.categoriasSolicitud[s.categoria], NOMBRES.lugares[s.lugar]].filter(Boolean).join(' · ')}</div>}
            {(s.responsable || s.ejecutor) && <div><div className="peq suave">A cargo de</div>
              {s.responsable && <div>{s.responsable}</div>}
              {s.ejecutor && <div className="peq">Ejecuta: {s.ejecutor}</div>}</div>}
            {s.calificacion && <div><div className="peq suave">Calificación del residente</div>
              <Estrellas valor={s.calificacion} tam="1.1rem" />
              {s.calificacion_motivos.length > 0 && <div className="peq">{s.calificacion_motivos.map(m => NOMBRES.motivosCalificacion[m]).join(', ')}</div>}
              {s.calificacion_comentario && <div className="peq suave" style={{ whiteSpace: 'pre-wrap' }}>“{s.calificacion_comentario}”</div>}</div>}
            <div>
              <div className="peq suave">Adjuntos</div>
              {s.adjuntos.length === 0 ? <span className="peq">Ninguno</span> :
                s.adjuntos.map(a => <div key={a.id}>
                  <button className="texto" onClick={() => descargar(`/api/solicitudes/${s.id}/adjuntos/${a.id}`, a.nombre)}>{a.nombre}</button>
                </div>)}
            </div>
          </div>
          {gestion && <PanelGestion s={s} onCambio={setDatos} />}
        </aside>
      </div>
    </>
  )
}
