import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, esGestion, esLecturaGlobal, fecha, fechaHora } from '../api'
import { Aviso, Encabezado, useDatos, useSesion } from '../App'
import { enlaceWhatsApp } from '../licencia'

export const TIPOS_COMUNICADO = { circular: 'Circular', emergencia: 'Emergencia', convocatoria: 'Convocatoria', mantenimiento: 'Mantenimiento' }
const CLASE_TIPO = { circular: 'radicada', emergencia: 'emergencia', convocatoria: 'garantia', mantenimiento: 'en_tramite' }

function Tipo({ t }) {
  return t === 'emergencia' || t === 'convocatoria'
    ? <span className={`etiqueta ${CLASE_TIPO[t]}`}>{TIPOS_COMUNICADO[t]}</span>
    : <span className={`estado ${CLASE_TIPO[t]}`}>{TIPOS_COMUNICADO[t]}</span>
}

export default function Comunicados() {
  const { usuario } = useSesion()
  const nav = useNavigate()
  const { datos, error, recargar } = useDatos('/api/comunicados')
  const [creando, setCreando] = useState(false)
  const global = esLecturaGlobal(usuario)

  return (
    <>
      <Encabezado titulo="Comunicados" descripcion={global ? 'Circulares por conjunto, torre o unidad, con confirmación de lectura.' : 'Avisos de la administración para usted y su torre.'}>
        {esGestion(usuario) && !creando && <button onClick={() => setCreando(true)}>Nuevo comunicado</button>}
      </Encabezado>
      {creando && <NuevoComunicado onListo={c => { setCreando(false); recargar(); nav(`/comunicados/${c.id}`) }} onCancelar={() => setCreando(false)} />}
      <section className="panel">
        <Aviso>{error}</Aviso>
        {datos?.length === 0 && <p className="vacio">No hay comunicados.</p>}
        {datos?.length > 0 && <div className="tabla-scroll"><table>
          <thead><tr><th>Comunicado</th><th>Para</th>{global ? <th>Leído</th> : <th></th>}<th>Publicado</th></tr></thead>
          <tbody>{datos.map(c => (
            <tr key={c.id} className="clic" onClick={() => nav(`/comunicados/${c.id}`)} style={{ opacity: c.vigente ? 1 : 0.65 }}>
              <td><Tipo t={c.tipo} /> <strong style={{ fontWeight: !global && !c.leido ? 800 : 600 }}>{c.titulo}</strong>
                {!c.vigente && <span className="peq suave"> · vencido</span>}</td>
              <td className="peq">{c.destino}</td>
              {global ? <td style={{ minWidth: 140 }}><BarraLectura c={c} /></td>
                : <td>{!c.leido && <span className="punto">nuevo</span>}</td>}
              <td style={{ whiteSpace: 'nowrap' }}>{fecha(c.publicado)}</td>
            </tr>))}</tbody>
        </table></div>}
      </section>
    </>
  )
}

function BarraLectura({ c }) {
  if (!c.destinatarios) return <span className="peq suave">Sin destinatarios</span>
  return (
    <div>
      <div style={{ height: 8, background: 'var(--linea)', borderRadius: 4 }}>
        <div style={{ height: '100%', width: `${c.pct_leido}%`, background: 'var(--verde)', borderRadius: 4 }} />
      </div>
      <div className="peq suave">{c.leidos} de {c.destinatarios} ({c.pct_leido} %)</div>
    </div>
  )
}

function NuevoComunicado({ onListo, onCancelar }) {
  const { datos: unidades } = useDatos('/api/admin/unidades')
  const [f, setF] = useState({ tipo: 'circular', titulo: '', cuerpo: '', destino: 'todos', torre: '', unidad_id: '', vigente_hasta: '' })
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const torres = [...new Set((unidades || []).map(u => u.torre))]

  async function enviar(e) {
    e.preventDefault(); setError(''); setEnviando(true)
    const cuerpo = { tipo: f.tipo, titulo: f.titulo, cuerpo: f.cuerpo, vigente_hasta: f.vigente_hasta || null,
      torre: f.destino === 'torre' ? f.torre : null, unidad_id: f.destino === 'unidad' ? Number(f.unidad_id) : null }
    try { onListo(await api.post('/api/comunicados', cuerpo)) } catch (err) { setError(err.message); setEnviando(false) }
  }

  return (
    <form className="panel formulario" onSubmit={enviar} style={{ marginBottom: 16, maxWidth: 760 }}>
      <h2 style={{ margin: 0 }}>Nuevo comunicado</h2>
      <div className="formulario-2">
        <label>Tipo<select value={f.tipo} onChange={set('tipo')}>
          {Object.entries(TIPOS_COMUNICADO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Visible hasta (opcional)<input type="date" value={f.vigente_hasta} onChange={set('vigente_hasta')} /></label>
      </div>
      <div className="formulario-2">
        <label>Para<select value={f.destino} onChange={set('destino')}>
          <option value="todos">Todo el conjunto</option><option value="torre">Una torre</option><option value="unidad">Una unidad</option></select></label>
        {f.destino === 'torre' && <label>Torre<select required value={f.torre} onChange={set('torre')}>
          <option value="">Seleccione…</option>{torres.map(t => <option key={t} value={t}>Torre {t}</option>)}</select></label>}
        {f.destino === 'unidad' && <label>Unidad<select required value={f.unidad_id} onChange={set('unidad_id')}>
          <option value="">Seleccione…</option>{(unidades || []).map(u => <option key={u.id} value={u.id}>{u.etiqueta}</option>)}</select></label>}
      </div>
      <label>Título<input required minLength={5} maxLength={200} value={f.titulo} onChange={set('titulo')} /></label>
      <label>Mensaje<textarea required minLength={10} value={f.cuerpo} onChange={set('cuerpo')} style={{ minHeight: 140 }} /></label>
      {(f.tipo === 'emergencia' || f.tipo === 'convocatoria') &&
        <div className="aviso alerta peq">Las emergencias y convocatorias también se envían por WhatsApp a quienes tengan celular registrado, si WhatsApp está configurado.</div>}
      <Aviso>{error}</Aviso>
      <div className="fila"><button disabled={enviando}>{enviando ? 'Publicando…' : 'Publicar y avisar'}</button>
        <button type="button" className="secundario" onClick={onCancelar}>Cancelar</button></div>
    </form>
  )
}

export function ComunicadoDetalle() {
  const { id } = useParams()
  const { usuario } = useSesion()
  const nav = useNavigate()
  const global = esLecturaGlobal(usuario)
  const { datos: c, error } = useDatos(`/api/comunicados/${id}`)
  const { datos: lecturas } = useDatos(global ? `/api/comunicados/${id}/lecturas` : null)
  const [verPendientes, setVerPendientes] = useState(true)

  useEffect(() => { if (c && !global && !c.leido) api.post(`/api/comunicados/${id}/leer`).catch(() => {}) }, [c, global, id])

  async function eliminar() {
    if (!window.confirm('¿Eliminar este comunicado? Los residentes dejarán de verlo.')) return
    await api.del(`/api/comunicados/${id}`); nav('/comunicados')
  }

  if (error) return <Aviso>{error}</Aviso>
  if (!c) return <p className="vacio">Cargando…</p>
  const texto = `*${c.titulo}*\n\n${c.cuerpo}\n\n— Administración`
  const filas = (lecturas || []).filter(l => !verPendientes || !l.leido)

  return (
    <>
      <p style={{ marginBottom: 12 }}><Link to="/comunicados">Volver a comunicados</Link></p>
      <Encabezado titulo={c.titulo} descripcion={`${c.destino} · ${fechaHora(c.publicado)} · ${c.autor}`}>
        <a className="boton secundario" href={enlaceWhatsApp('', texto)} target="_blank" rel="noopener">Compartir por WhatsApp</a>
        {usuario.rol === 'administrador' && <button className="secundario" onClick={eliminar}>Eliminar</button>}
      </Encabezado>
      <div className="rejilla detalle-rejilla">
        <section className="panel">
          <div style={{ marginBottom: 10 }}><Tipo t={c.tipo} />{c.vigente_hasta && <span className="peq suave"> · visible hasta el {fecha(c.vigente_hasta)}</span>}</div>
          <p style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{c.cuerpo}</p>
        </section>
        {global && <aside className="panel pila">
          <div><div className="peq suave">Confirmación de lectura</div><BarraLectura c={c} /></div>
          <div className="pestanas" style={{ margin: 0 }}>
            <button className={verPendientes ? 'activa' : ''} onClick={() => setVerPendientes(true)}>Sin leer</button>
            <button className={!verPendientes ? 'activa' : ''} onClick={() => setVerPendientes(false)}>Todos</button>
          </div>
          {filas.length === 0 ? <p className="peq suave">{verPendientes ? 'Todos lo leyeron.' : 'Sin destinatarios.'}</p> :
            <div style={{ maxHeight: 420, overflowY: 'auto' }}><table><tbody>{filas.map((l, i) => (
              <tr key={i}><td><strong>{l.unidades}</strong><div className="peq suave">{l.usuario}</div></td>
                <td className="derecha peq">{l.leido ? fechaHora(l.leido) : <span style={{ color: 'var(--rojo)' }}>Sin leer</span>}</td></tr>))}
            </tbody></table></div>}
        </aside>}
      </div>
    </>
  )
}
