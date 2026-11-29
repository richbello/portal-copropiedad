import { useState } from 'react'
import { api, fechaHora, fecha, hoyLocal } from '../api'
import { Aviso, Encabezado, useDatos, useSesion } from '../App'

export const TIPOS_VISITA = { visitante: 'Visitante', domicilio: 'Domicilio', servicio: 'Técnico o servicio', proveedor: 'Proveedor' }
const ESTADOS_VISITA = { preautorizada: 'Esperada', adentro: 'Adentro', salio: 'Salió', cancelada: 'Cancelada' }
const esPorteria = u => ['porteria', 'administrador', 'contador'].includes(u?.rol)

export default function Porteria() {
  const { usuario } = useSesion()
  return esPorteria(usuario) ? <TurnoPorteria /> : <MiPorteria />
}

// ------------------------------------------------------------------ vista del portero
function TurnoPorteria() {
  const [pestana, setPestana] = useState('visitas')
  const { datos: unidades } = useDatos('/api/porteria/unidades')
  return (
    <>
      <Encabezado titulo="Portería" descripcion="Visitas esperadas, quién está adentro y paquetes por entregar." />
      <div className="pestanas">
        {[['visitas', 'Visitas y domicilios'], ['paquetes', 'Paquetes']].map(([k, n]) =>
          <button key={k} className={pestana === k ? 'activa' : ''} onClick={() => setPestana(k)}>{n}</button>)}
      </div>
      {pestana === 'visitas' ? <VisitasTurno unidades={unidades || []} /> : <PaquetesTurno unidades={unidades || []} />}
    </>
  )
}

function SelectorUnidad({ unidades, valor, onCambio }) {
  const [q, setQ] = useState('')
  const filtradas = unidades.filter(u => !q || `${u.etiqueta} ${u.residentes.join(' ')}`.toLowerCase().includes(q.toLowerCase()))
  return (
    <div className="formulario-2">
      <label>Buscar unidad o residente<input value={q} onChange={e => setQ(e.target.value)} placeholder="Ej.: 302 o Ramírez" /></label>
      <label>Unidad
        <select required value={valor} onChange={e => onCambio(e.target.value)}>
          <option value="">Seleccione…</option>
          {filtradas.map(u => <option key={u.id} value={u.id}>{u.etiqueta}{u.residentes.length ? ` · ${u.residentes.join(', ')}` : ''}</option>)}
        </select>
      </label>
    </div>
  )
}

function VisitasTurno({ unidades }) {
  const { datos, error, recargar } = useDatos('/api/porteria/visitas')
  const vacio = { unidad_id: '', tipo: 'visitante', nombre: '', documento: '', placa: '' }
  const [f, setF] = useState(vacio)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const set = k => e => setF({ ...f, [k]: e.target.value })

  async function registrar(e) {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      const v = await api.post('/api/porteria/visitas', { ...f, unidad_id: Number(f.unidad_id), ingresa_ya: true })
      setMsg(`Ingreso registrado: ${v.nombre} a ${v.unidad}. Se avisó a la unidad.`); setF(vacio); recargar()
    } catch (e2) { setErr(e2.message) }
  }
  async function accion(v, que) {
    setErr('')
    try { await api.post(`/api/porteria/visitas/${v.id}/${que}`); recargar() } catch (e2) { setErr(e2.message) }
  }
  const grupos = [['preautorizada', 'Esperadas (autorizadas por el residente)'], ['adentro', 'Adentro ahora'], ['salio', 'Salieron hoy']]

  return (
    <div className="rejilla detalle-rejilla">
      <div className="pila">
        <Aviso>{error || err}</Aviso>
        {grupos.map(([estado, titulo]) => {
          const lista = (datos || []).filter(v => v.estado === estado)
          return <section key={estado} className="panel">
            <h2>{titulo} <span className="peq suave">({lista.length})</span></h2>
            {lista.length === 0 ? <p className="vacio">Nadie.</p> :
              <div className="tabla-scroll"><table><tbody>{lista.map(v => (
                <tr key={v.id}>
                  <td><strong>{v.nombre}</strong><div className="peq suave">{TIPOS_VISITA[v.tipo]} · {v.unidad}
                    {v.placa && ` · placa ${v.placa}`}{v.documento && ` · doc. ${v.documento}`}</div>
                    {v.nota && <div className="peq">{v.nota}</div>}</td>
                  <td className="peq suave" style={{ whiteSpace: 'nowrap' }}>
                    {estado === 'preautorizada' ? (v.fecha_esperada ? fecha(v.fecha_esperada) : 'Sin fecha') :
                      estado === 'adentro' ? `Entró ${fechaHora(v.ingreso)}` : `Salió ${fechaHora(v.salida)}`}</td>
                  <td className="derecha">
                    {estado === 'preautorizada' && <button onClick={() => accion(v, 'ingreso')}>Registrar ingreso</button>}
                    {estado === 'adentro' && <button className="secundario" onClick={() => accion(v, 'salida')}>Registrar salida</button>}
                  </td>
                </tr>))}</tbody></table></div>}
          </section>
        })}
      </div>
      <form className="panel formulario" onSubmit={registrar} style={{ alignSelf: 'start' }}>
        <h2 style={{ margin: 0 }}>Llegó alguien sin aviso</h2>
        <SelectorUnidad unidades={unidades} valor={f.unidad_id} onCambio={v => setF({ ...f, unidad_id: v })} />
        <label>Tipo<select value={f.tipo} onChange={set('tipo')}>
          {Object.entries(TIPOS_VISITA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Nombre o empresa<input required minLength={3} value={f.nombre} onChange={set('nombre')} /></label>
        <div className="formulario-2">
          <label>Documento<input value={f.documento} onChange={set('documento')} /></label>
          <label>Placa<input value={f.placa} maxLength={10} onChange={set('placa')} /></label>
        </div>
        <Aviso tipo="ok">{msg}</Aviso>
        <div><button>Registrar ingreso</button></div>
      </form>
    </div>
  )
}

function PaquetesTurno({ unidades }) {
  const { datos, error, recargar } = useDatos('/api/porteria/paquetes')
  const [f, setF] = useState({ unidad_id: '', empresa: '', descripcion: '' })
  const [entrega, setEntrega] = useState({})
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')

  async function recibir(e) {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      const p = await api.post('/api/porteria/paquetes', { ...f, unidad_id: Number(f.unidad_id) })
      setMsg(`Paquete registrado para ${p.unidad}. Se avisó a la unidad.`); setF({ unidad_id: '', empresa: '', descripcion: '' }); recargar()
    } catch (e2) { setErr(e2.message) }
  }
  async function entregar(p) {
    setErr('')
    try { await api.post(`/api/porteria/paquetes/${p.id}/entregar`, { entregado_a: entrega[p.id] || '' }); recargar() } catch (e2) { setErr(e2.message) }
  }

  return (
    <div className="rejilla detalle-rejilla">
      <section className="panel">
        <h2>Paquetes en portería <span className="peq suave">({datos?.length ?? 0})</span></h2>
        <Aviso>{error || err}</Aviso>
        {datos?.length === 0 && <p className="vacio">No hay paquetes pendientes.</p>}
        {datos?.length > 0 && <div className="tabla-scroll"><table><tbody>{datos.map(p => (
          <tr key={p.id}>
            <td><strong>{p.unidad}</strong><div className="peq suave">{p.empresa && `${p.empresa} · `}{p.descripcion} · llegó {fechaHora(p.recibido)}</div></td>
            <td><div className="fila" style={{ flexWrap: 'nowrap' }}>
              <input placeholder="Quién lo recibe" value={entrega[p.id] || ''} onChange={e => setEntrega({ ...entrega, [p.id]: e.target.value })} style={{ minWidth: 150 }} />
              <button className="secundario" disabled={(entrega[p.id] || '').trim().length < 3} onClick={() => entregar(p)}>Entregar</button>
            </div></td>
          </tr>))}</tbody></table></div>}
      </section>
      <form className="panel formulario" onSubmit={recibir} style={{ alignSelf: 'start' }}>
        <h2 style={{ margin: 0 }}>Recibir paquete</h2>
        <SelectorUnidad unidades={unidades} valor={f.unidad_id} onCambio={v => setF({ ...f, unidad_id: v })} />
        <label>Empresa<input value={f.empresa} onChange={e => setF({ ...f, empresa: e.target.value })} placeholder="Servientrega, Mercado Libre, Rappi…" /></label>
        <label>Descripción<input required minLength={2} value={f.descripcion} onChange={e => setF({ ...f, descripcion: e.target.value })} placeholder="Caja mediana, sobre…" /></label>
        <Aviso tipo="ok">{msg}</Aviso>
        <div><button>Registrar y avisar</button></div>
      </form>
    </div>
  )
}

// ------------------------------------------------------------------ vista del residente
function MiPorteria() {
  const { usuario } = useSesion()
  const { datos: visitas, error, recargar } = useDatos('/api/porteria/visitas')
  const { datos: paquetes } = useDatos('/api/porteria/paquetes')
  const vacio = { unidad_id: usuario.unidades[0]?.id || '', tipo: 'visitante', nombre: '', documento: '', placa: '', fecha_esperada: hoyLocal(), nota: '' }
  const [f, setF] = useState(vacio)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const set = k => e => setF({ ...f, [k]: e.target.value })

  async function autorizar(e) {
    e.preventDefault(); setErr(''); setMsg('')
    try {
      const v = await api.post('/api/porteria/visitas', { ...f, unidad_id: Number(f.unidad_id) })
      setMsg(`Listo: portería ya sabe que llega ${v.nombre}.`); setF(vacio); recargar()
    } catch (e2) { setErr(e2.message) }
  }
  async function cancelar(v) {
    try { await api.post(`/api/porteria/visitas/${v.id}/cancelar`); recargar() } catch (e2) { setErr(e2.message) }
  }

  return (
    <>
      <Encabezado titulo="Portería" descripcion="Autorice visitas y domicilios con anticipación y vea sus paquetes." />
      {paquetes?.length > 0 && <div className="aviso info" style={{ marginBottom: 16 }}>
        <strong>{paquetes.length === 1 ? 'Tiene 1 paquete en portería' : `Tiene ${paquetes.length} paquetes en portería`}</strong>
        <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>{paquetes.map(p =>
          <li key={p.id}>{p.empresa && `${p.empresa}: `}{p.descripcion} · {p.unidad} · llegó {fechaHora(p.recibido)}</li>)}</ul>
      </div>}
      <div className="rejilla detalle-rejilla">
        <section className="panel">
          <h2>Mis visitas</h2>
          <Aviso>{error || err}</Aviso>
          {visitas?.length === 0 && <p className="vacio">Aún no ha autorizado visitas.</p>}
          {visitas?.length > 0 && <div className="tabla-scroll"><table><tbody>{visitas.map(v => (
            <tr key={v.id}>
              <td><strong>{v.nombre}</strong><div className="peq suave">{TIPOS_VISITA[v.tipo]} · {v.unidad}{v.fecha_esperada && ` · ${fecha(v.fecha_esperada)}`}</div></td>
              <td><span className={`estado ${v.estado === 'adentro' ? 'en_tramite' : v.estado === 'preautorizada' ? 'radicada' : 'cerrada'}`}>{ESTADOS_VISITA[v.estado]}</span>
                {v.ingreso && <div className="peq suave">Entró {fechaHora(v.ingreso)}</div>}</td>
              <td className="derecha">{v.estado === 'preautorizada' && <button className="texto" onClick={() => cancelar(v)}>Cancelar</button>}</td>
            </tr>))}</tbody></table></div>}
        </section>
        <form className="panel formulario" onSubmit={autorizar} style={{ alignSelf: 'start' }}>
          <h2 style={{ margin: 0 }}>Autorizar una visita</h2>
          {usuario.unidades.length > 1 && <label>Unidad<select value={f.unidad_id} onChange={set('unidad_id')}>
            {usuario.unidades.map(u => <option key={u.id} value={u.id}>{u.etiqueta}</option>)}</select></label>}
          <div className="formulario-2">
            <label>Tipo<select value={f.tipo} onChange={set('tipo')}>
              {Object.entries(TIPOS_VISITA).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label>Fecha<input type="date" required min={hoyLocal()} value={f.fecha_esperada} onChange={set('fecha_esperada')} /></label>
          </div>
          <label>Nombre o empresa<input required minLength={3} value={f.nombre} onChange={set('nombre')} /></label>
          <div className="formulario-2">
            <label>Documento (opcional)<input value={f.documento} onChange={set('documento')} /></label>
            <label>Placa (opcional)<input maxLength={10} value={f.placa} onChange={set('placa')} /></label>
          </div>
          <label>Nota para portería (opcional)<input maxLength={300} value={f.nota} onChange={set('nota')} placeholder="Ej.: llega en la tarde, dejar subir" /></label>
          <Aviso tipo="ok">{msg}</Aviso>
          <div><button>Autorizar</button></div>
          <p className="peq suave" style={{ margin: 0 }}>Cuando su visita llegue, le avisamos por el portal{' '}y, si está activado, por WhatsApp.</p>
        </form>
      </div>
    </>
  )
}
