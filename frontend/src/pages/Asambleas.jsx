import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, descargar, esLecturaGlobal, fechaHora } from '../api'
import { Aviso, Encabezado, useDatos, useSesion } from '../App'

const TIPOS = { ordinaria: 'Ordinaria', extraordinaria: 'Extraordinaria', segunda_convocatoria: 'Segunda convocatoria' }
const ESTADOS = { convocada: 'Convocada', abierta: 'En curso', cerrada: 'Cerrada' }
const CLASE = { convocada: 'radicada', abierta: 'en_tramite', cerrada: 'cerrada' }

export function Quorum({ q, tipo }) {
  const pct = Number(q.pct)
  return (
    <div>
      <div className="fila" style={{ justifyContent: 'space-between' }}>
        <strong>Quórum: {pct.toFixed(2)} %</strong>
        <span className={`etiqueta ${q.hay_quorum ? 'garantia' : 'reabierta'}`}>{q.hay_quorum ? 'Hay quórum' : 'Sin quórum'}</span>
      </div>
      <div style={{ position: 'relative', height: 14, background: 'var(--linea)', borderRadius: 7, margin: '8px 0 4px' }}>
        <div style={{ height: '100%', width: `${Math.min(pct, 100)}%`, background: q.hay_quorum ? 'var(--verde)' : 'var(--ocre)', borderRadius: 7 }} />
        {tipo !== 'segunda_convocatoria' && <div title="50 %" style={{ position: 'absolute', left: '50%', top: -3, bottom: -3, width: 2, background: 'var(--tinta)' }} />}
      </div>
      <div className="peq suave">{q.unidades_presentes} de {q.unidades_total} unidades · {q.coeficiente_presente} de {q.coeficiente_total} coeficientes
        {tipo === 'segunda_convocatoria' ? ' · en segunda convocatoria decide cualquier número' : ' · se necesita más del 50 %'}</div>
    </div>
  )
}

export default function Asambleas() {
  const { usuario } = useSesion()
  const nav = useNavigate()
  const { datos, error } = useDatos('/api/asambleas')
  const [creando, setCreando] = useState(false)
  return (
    <>
      <Encabezado titulo="Asambleas" descripcion="Asistencia, quórum y votaciones por coeficiente de copropiedad (Ley 675 de 2001).">
        {usuario.rol === 'administrador' && !creando && <button onClick={() => setCreando(true)}>Convocar asamblea</button>}
      </Encabezado>
      {creando && <NuevaAsamblea onListo={a => nav(`/asambleas/${a.id}`)} onCancelar={() => setCreando(false)} />}
      <section className="panel">
        <Aviso>{error}</Aviso>
        {datos?.length === 0 && <p className="vacio">No hay asambleas convocadas.</p>}
        {datos?.length > 0 && <div className="tabla-scroll"><table>
          <thead><tr><th>Asamblea</th><th>Fecha</th><th>Estado</th><th>Quórum</th></tr></thead>
          <tbody>{datos.map(a => (
            <tr key={a.id} className="clic" onClick={() => nav(`/asambleas/${a.id}`)}>
              <td><strong>{a.titulo}</strong><div className="peq suave">{TIPOS[a.tipo]}{a.lugar && ` · ${a.lugar}`}</div></td>
              <td style={{ whiteSpace: 'nowrap' }}>{fechaHora(a.fecha)}</td>
              <td><span className={`estado ${CLASE[a.estado]}`}>{ESTADOS[a.estado]}</span></td>
              <td className="num">{a.estado === 'convocada' ? '—' : `${Number(a.quorum.pct).toFixed(1)} %`}</td>
            </tr>))}</tbody>
        </table></div>}
      </section>
    </>
  )
}

function NuevaAsamblea({ onListo, onCancelar }) {
  const [f, setF] = useState({ titulo: '', tipo: 'ordinaria', fecha: '', lugar: '', orden_del_dia: '', convocar: true })
  const [error, setError] = useState('')
  const set = k => e => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  async function enviar(e) {
    e.preventDefault(); setError('')
    try { onListo(await api.post('/api/asambleas', f)) } catch (err) { setError(err.message) }
  }
  return (
    <form className="panel formulario" onSubmit={enviar} style={{ marginBottom: 16, maxWidth: 760 }}>
      <h2 style={{ margin: 0 }}>Convocar asamblea</h2>
      <label>Nombre<input required minLength={5} value={f.titulo} onChange={set('titulo')} placeholder="Asamblea general ordinaria 2027" /></label>
      <div className="formulario-2">
        <label>Tipo<select value={f.tipo} onChange={set('tipo')}>{Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Fecha y hora<input type="datetime-local" required value={f.fecha} onChange={set('fecha')} /></label>
      </div>
      <label>Lugar o enlace de la reunión<input value={f.lugar} onChange={set('lugar')} placeholder="Salón comunal / enlace de Meet o Zoom" /></label>
      <label>Orden del día<textarea value={f.orden_del_dia} onChange={set('orden_del_dia')} style={{ minHeight: 110 }} placeholder={'1. Verificación del quórum\n2. Elección de presidente y secretario\n…'} /></label>
      <label className="casilla"><input type="checkbox" checked={f.convocar} onChange={set('convocar')} /> Publicar la convocatoria como comunicado a todo el conjunto (con confirmación de lectura)</label>
      <div className="aviso info peq">La ley exige convocar con la anticipación que fije el reglamento (para la ordinaria, por lo menos 15 días calendario). La confirmación de lectura sirve como soporte.</div>
      <Aviso>{error}</Aviso>
      <div className="fila"><button>Convocar</button><button type="button" className="secundario" onClick={onCancelar}>Cancelar</button></div>
    </form>
  )
}

export function AsambleaDetalle() {
  const { id } = useParams()
  const { usuario } = useSesion()
  const { datos: a, error, setDatos, recargar } = useDatos(`/api/asambleas/${id}`)
  const [err, setErr] = useState('')
  const admin = usuario.rol === 'administrador'
  const global = esLecturaGlobal(usuario)

  // Durante la asamblea, quórum y votaciones se actualizan solos cada 10 segundos
  useEffect(() => {
    if (a?.estado !== 'abierta') return
    const t = setInterval(recargar, 10000)
    return () => clearInterval(t)
  }, [a?.estado, recargar])

  async function hacer(ruta, cuerpo) {
    setErr('')
    try { setDatos(await api.post(ruta, cuerpo)) } catch (e) { setErr(e.message) }
  }

  if (error) return <Aviso>{error}</Aviso>
  if (!a) return <p className="vacio">Cargando…</p>

  return (
    <>
      <p style={{ marginBottom: 12 }}><Link to="/asambleas">Volver a asambleas</Link></p>
      <Encabezado titulo={a.titulo} descripcion={`${TIPOS[a.tipo]} · ${fechaHora(a.fecha)}${a.lugar ? ` · ${a.lugar}` : ''}`}>
        {admin && a.estado === 'convocada' && <button onClick={() => hacer(`/api/asambleas/${a.id}/estado`, { estado: 'abierta' })}>Iniciar asamblea</button>}
        {admin && a.estado === 'abierta' && <button className="secundario" onClick={() => window.confirm('¿Cerrar la asamblea? Se cierran también las votaciones abiertas.') && hacer(`/api/asambleas/${a.id}/estado`, { estado: 'cerrada' })}>Cerrar asamblea</button>}
        {(a.estado === 'cerrada' || global) && <button className="secundario" onClick={() => descargar(`/api/asambleas/${a.id}/acta.pdf`)}>Constancia en PDF</button>}
      </Encabezado>
      <Aviso>{err}</Aviso>
      <div className="rejilla detalle-rejilla">
        <div className="pila">
          {a.estado !== 'convocada' && <section className="panel"><Quorum q={a.quorum} tipo={a.tipo} /></section>}
          {a.estado === 'convocada' && <div className="aviso info">La asamblea aún no ha empezado. El día de la reunión, la administración la inicia y usted registra su asistencia aquí.</div>}

          {a.mis_unidades.length > 0 && a.estado === 'abierta' && <section className="panel pila">
            <h2 style={{ margin: 0 }}>Mi asistencia</h2>
            {a.mis_unidades.map(m => <MiAsistencia key={m.id} m={m} onRegistrar={ap => hacer(`/api/asambleas/${a.id}/asistencia`, { unidad_id: m.id, apoderado: ap || null })} />)}
          </section>}

          {a.votaciones.map(v => <Votacion key={v.id} v={v} a={a} admin={admin} hacer={hacer} />)}
          {admin && a.estado !== 'cerrada' && <NuevaVotacion onCrear={d => hacer(`/api/asambleas/${a.id}/votaciones`, d)} />}
        </div>

        <aside className="pila">
          {a.orden_del_dia && <section className="panel"><h3 style={{ marginTop: 0 }}>Orden del día</h3><p style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{a.orden_del_dia}</p></section>}
          {global && a.estado !== 'convocada' && <RegistroPresencial a={a} admin={admin} hacer={hacer} />}
        </aside>
      </div>
    </>
  )
}

function MiAsistencia({ m, onRegistrar }) {
  const [poder, setPoder] = useState(false)
  const [apoderado, setApoderado] = useState('')
  if (m.presente) return <div className="aviso ok peq"><strong>{m.etiqueta}</strong> está registrada{m.apoderado ? ` (por poder: ${m.apoderado})` : ''}. Coeficiente {m.coeficiente}.</div>
  return (
    <div className="pila" style={{ gap: 8 }}>
      <div className="fila"><strong>{m.etiqueta}</strong><span className="peq suave">coeficiente {m.coeficiente}</span></div>
      <label className="casilla"><input type="checkbox" checked={poder} onChange={e => setPoder(e.target.checked)} /> Asiste otra persona con mi poder</label>
      {poder && <label>Nombre del apoderado<input value={apoderado} onChange={e => setApoderado(e.target.value)} /></label>}
      <div><button disabled={poder && apoderado.trim().length < 3} onClick={() => onRegistrar(poder ? apoderado : null)}>Registrar asistencia</button></div>
    </div>
  )
}

function Votacion({ v, a, admin, hacer }) {
  const mias = a.mis_unidades.filter(m => m.presente)
  const r = v.resultado
  const maxCoef = r.opciones ? Math.max(...r.opciones.map(o => Number(o.coeficiente)), 0.0001) : 1
  return (
    <section className="panel pila">
      <div className="fila" style={{ justifyContent: 'space-between' }}>
        <h2 style={{ margin: 0 }}>{v.pregunta}</h2>
        <span className={`estado ${v.estado === 'abierta' ? 'en_tramite' : v.estado === 'cerrada' ? 'cerrada' : 'radicada'}`}>
          {v.estado === 'abierta' ? 'Votando' : v.estado === 'cerrada' ? 'Cerrada' : 'Preparada'}</span>
      </div>
      <div className="peq suave">Mayoría {v.mayoria === 'calificada_70' ? 'calificada: 70 % de los coeficientes de todo el conjunto' : 'simple: más del 50 % de los coeficientes presentes'} · {r.votos} unidades han votado</div>

      {v.estado === 'abierta' && mias.map(m => v.mis_votos[m.id]
        ? <div key={m.id} className="aviso ok peq">{m.etiqueta} votó: <strong>{v.mis_votos[m.id]}</strong></div>
        : <div key={m.id} className="fila"><span className="peq"><strong>{m.etiqueta}</strong>:</span>
          {v.opciones.map(o => <button key={o} className="secundario" onClick={() => window.confirm(`¿Votar "${o}" por ${m.etiqueta}? No se puede cambiar.`) && hacer(`/api/asambleas/votaciones/${v.id}/votar`, { unidad_id: m.id, opcion: o })}>{o}</button>)}
        </div>)}

      {r.opciones && <div className="pila" style={{ gap: 6 }}>
        {r.opciones.map(o => <div key={o.opcion}>
          <div className="fila peq" style={{ justifyContent: 'space-between' }}><strong>{o.opcion}</strong>
            <span className="num">{o.votos} unid. · {o.coeficiente} coef. · {o.pct_presentes} % presentes · {o.pct_total} % conjunto</span></div>
          <div style={{ height: 10, background: 'var(--linea)', borderRadius: 5 }}>
            <div style={{ height: '100%', width: `${Number(o.coeficiente) / maxCoef * 100}%`, background: 'var(--verde)', borderRadius: 5 }} /></div>
        </div>)}
      </div>}
      {r.aprobada != null && <div className={`aviso ${r.aprobada ? 'ok' : 'error'}`}><strong>{r.aprobada ? 'Aprobada' : 'No aprobada'}</strong></div>}

      {admin && <div className="fila">
        {v.estado === 'preparada' && <button onClick={() => hacer(`/api/asambleas/votaciones/${v.id}/estado`, { estado: 'abierta' })}>Abrir votación</button>}
        {v.estado === 'abierta' && <button className="secundario" onClick={() => hacer(`/api/asambleas/votaciones/${v.id}/estado`, { estado: 'cerrada' })}>Cerrar votación</button>}
      </div>}
      {admin && v.estado === 'abierta' && <VotoPresencial v={v} a={a} hacer={hacer} />}
    </section>
  )
}

function VotoPresencial({ v, a, hacer }) {
  const [unidad, setUnidad] = useState('')
  const faltan = (a.asistencias || []).filter(x => !(v.ya_votaron || []).includes(x.unidad_id))
  return (
    <details>
      <summary className="peq">Registrar el voto de alguien que está en el salón</summary>
      <div className="fila" style={{ marginTop: 8 }}>
        <select value={unidad} onChange={e => setUnidad(e.target.value)}>
          <option value="">Unidad…</option>{faltan.map(x => <option key={x.unidad_id} value={x.unidad_id}>{x.unidad}</option>)}</select>
        {v.opciones.map(o => <button key={o} className="secundario" disabled={!unidad} onClick={() => { hacer(`/api/asambleas/votaciones/${v.id}/votar`, { unidad_id: Number(unidad), opcion: o }); setUnidad('') }}>{o}</button>)}
      </div>
    </details>
  )
}

function NuevaVotacion({ onCrear }) {
  const [abierto, setAbierto] = useState(false)
  const [f, setF] = useState({ pregunta: '', opciones: 'Sí, No, Abstención', mayoria: 'simple' })
  if (!abierto) return <div><button className="secundario" onClick={() => setAbierto(true)}>Agregar pregunta para votar</button></div>
  return (
    <form className="panel formulario" onSubmit={e => { e.preventDefault(); onCrear({ ...f, opciones: f.opciones.split(',').map(x => x.trim()).filter(Boolean) }); setAbierto(false); setF({ ...f, pregunta: '' }) }}>
      <h3 style={{ margin: 0 }}>Nueva pregunta</h3>
      <label>Pregunta<input required minLength={5} value={f.pregunta} onChange={e => setF({ ...f, pregunta: e.target.value })} placeholder="¿Aprueba el presupuesto 2027?" /></label>
      <div className="formulario-2">
        <label>Opciones (separadas por coma)<input value={f.opciones} onChange={e => setF({ ...f, opciones: e.target.value })} /></label>
        <label>Mayoría<select value={f.mayoria} onChange={e => setF({ ...f, mayoria: e.target.value })}>
          <option value="simple">Simple (más del 50 % de los presentes)</option>
          <option value="calificada_70">Calificada (70 % del conjunto): reformas al reglamento, cambio de destino de bienes comunes…</option>
        </select></label>
      </div>
      <div className="fila"><button>Agregar</button><button type="button" className="secundario" onClick={() => setAbierto(false)}>Cancelar</button></div>
    </form>
  )
}

function RegistroPresencial({ a, admin, hacer }) {
  const { datos: unidades } = useDatos(admin ? '/api/admin/unidades' : null)
  const [unidad, setUnidad] = useState('')
  const [apoderado, setApoderado] = useState('')
  const presentes = new Set(a.asistencias.map(x => x.unidad_id))
  return (
    <section className="panel pila">
      <h3 style={{ margin: 0 }}>Asistentes ({a.asistencias.length})</h3>
      {admin && a.estado === 'abierta' && <form className="formulario" onSubmit={e => { e.preventDefault(); hacer(`/api/asambleas/${a.id}/asistencia`, { unidad_id: Number(unidad), apoderado: apoderado || null }); setUnidad(''); setApoderado('') }}>
        <label>Registrar asistente presencial<select required value={unidad} onChange={e => setUnidad(e.target.value)}>
          <option value="">Unidad…</option>{(unidades || []).filter(u => !presentes.has(u.id)).map(u => <option key={u.id} value={u.id}>{u.etiqueta}</option>)}</select></label>
        <label>Por poder a (opcional)<input value={apoderado} onChange={e => setApoderado(e.target.value)} /></label>
        <div><button className="secundario">Registrar</button></div>
      </form>}
      <div style={{ maxHeight: 380, overflowY: 'auto' }}><table><tbody>{a.asistencias.map(x => (
        <tr key={x.unidad_id}><td><strong>{x.unidad}</strong>{x.apoderado && <div className="peq suave">Poder: {x.apoderado}</div>}</td>
          <td className="derecha peq num">{x.coeficiente}</td></tr>))}</tbody></table></div>
    </section>
  )
}
