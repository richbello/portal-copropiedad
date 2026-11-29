import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, esGestion, hoyLocal, NOMBRES } from '../api'
import { Aviso, Encabezado, useDatos, useSesion } from '../App'

const CON_CLASIFICACION = ['dano_locativo', 'queja', 'otro']

const AYUDAS = {
  dano_locativo: 'Indique el lugar exacto y desde cuándo ocurre. Adjunte fotos si puede.',
  reserva_zona_comun: 'Indique la hora de inicio y fin, y cuántas personas asistirán.',
  certificado: 'Indique para qué entidad o trámite necesita el certificado.',
  queja: 'Describa los hechos, fechas y, si aplica, la torre o zona donde ocurren.',
  derecho_peticion: 'Exprese con claridad lo que solicita y los fundamentos. La administración tiene 15 días hábiles para responder (Ley 1755 de 2015).',
  solicitud_documentos: 'Indique qué documentos necesita (actas, contratos, estados financieros) y el periodo.',
  consulta: 'Escriba su pregunta. El plazo de respuesta es de 30 días hábiles.',
  otro: 'Describa su solicitud con el mayor detalle posible.',
}

export default function NuevaSolicitud() {
  const { usuario } = useSesion()
  const nav = useNavigate()
  const { datos: cat } = useDatos('/api/solicitudes/catalogo')
  const gestion = esGestion(usuario)
  const { datos: todasUnidades } = useDatos(gestion ? '/api/admin/unidades' : null)
  const [f, setF] = useState({
    tipo: 'dano_locativo', asunto: '', descripcion: '', unidad_id: usuario.unidades[0]?.id || '', zona_comun: '',
    fecha_reserva: '', lugar: '', categoria: '', es_emergencia: false, es_garantia: false, canal: 'portal',
  })
  const [archivos, setArchivos] = useState([])
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const set = k => e => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const clasificable = CON_CLASIFICACION.includes(f.tipo)
  const opcionesUnidad = gestion && todasUnidades ? todasUnidades : usuario.unidades
  const dias = cat?.tipos.find(t => t.valor === f.tipo)?.dias_habiles

  async function enviar(e) {
    e.preventDefault()
    setError(''); setEnviando(true)
    const fd = new FormData()
    const campos = { ...f }
    if (!clasificable) { delete campos.lugar; delete campos.categoria }
    if (f.tipo !== 'dano_locativo') { delete campos.es_emergencia; delete campos.es_garantia }
    if (!gestion) delete campos.canal
    Object.entries(campos).forEach(([k, v]) => v !== '' && v !== false && fd.append(k, v))
    archivos.forEach(a => fd.append('archivos', a))
    try {
      const s = await api.post('/api/solicitudes', fd)
      nav(`/solicitudes/${s.id}`, { state: { nueva: true } })
    } catch (err) { setError(err.message); setEnviando(false) }
  }

  return (
    <>
      <Encabezado titulo="Radicar una solicitud" />
      <form className="panel formulario" style={{ maxWidth: 720 }} onSubmit={enviar}>
        <div className="formulario-2">
          <label>Tipo de solicitud
            <select value={f.tipo} onChange={set('tipo')}>
              {Object.entries(NOMBRES.tipos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          {(opcionesUnidad.length > 1 || gestion) &&
            <label>Unidad
              <select value={f.unidad_id} onChange={set('unidad_id')}>
                {gestion && <option value="">Sin unidad (zona común)</option>}
                {opcionesUnidad.map(u => <option key={u.id} value={u.id}>{u.etiqueta}</option>)}
              </select>
            </label>}
          {gestion &&
            <label>Llegó por
              <select value={f.canal} onChange={set('canal')}>
                {Object.entries(NOMBRES.canales).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>}
        </div>
        <div className="aviso info peq">{AYUDAS[f.tipo]}{dias && ` Plazo de respuesta: ${dias} días hábiles.`}</div>
        {f.tipo === 'reserva_zona_comun' && cat &&
          <div className="formulario-2">
            <label>Zona común
              <select required value={f.zona_comun} onChange={set('zona_comun')}>
                <option value="">Seleccione…</option>
                {cat.zonas_comunes.map(z => <option key={z}>{z}</option>)}
              </select>
            </label>
            <label>Fecha
              <input type="date" required value={f.fecha_reserva} min={hoyLocal()} onChange={set('fecha_reserva')} />
            </label>
          </div>}
        {clasificable &&
          <div className="formulario-2">
            <label>¿Dónde ocurre?
              <select value={f.lugar} onChange={set('lugar')}>
                <option value="">Seleccione…</option>
                {Object.entries(NOMBRES.lugares).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <label>¿De qué se trata?
              <select value={f.categoria} onChange={set('categoria')}>
                <option value="">Seleccione…</option>
                {Object.entries(NOMBRES.categoriasSolicitud).filter(([k]) => k !== 'sin_clasificar')
                  .map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          </div>}
        {f.tipo === 'dano_locativo' &&
          <div className="pila" style={{ gap: 8 }}>
            <label className="casilla"><input type="checkbox" checked={f.es_emergencia} onChange={set('es_emergencia')} />
              <span><strong>Es una emergencia</strong><span className="ayuda">Fuga de agua o gas, corto eléctrico, persona atrapada en el ascensor. Avisa de inmediato a la administración.</span></span>
            </label>
            <label className="casilla"><input type="checkbox" checked={f.es_garantia} onChange={set('es_garantia')} />
              <span><strong>Puede ser garantía de la constructora</strong><span className="ayuda">Defectos de obra en unidades o zonas comunes dentro del periodo de postventa.</span></span>
            </label>
          </div>}
        {f.es_emergencia && f.tipo === 'dano_locativo' &&
          <div className="aviso alerta peq">Si hay riesgo para las personas, llame también a portería o a la línea 123.</div>}
        <label>Asunto<input required minLength={5} maxLength={200} value={f.asunto} onChange={set('asunto')} /></label>
        <label>Descripción<textarea required minLength={10} value={f.descripcion} onChange={set('descripcion')} /></label>
        <label>Adjuntos<span className="ayuda">Fotos o documentos: PDF, JPG, PNG, Word o Excel, hasta 10 MB cada uno</span>
          <input type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.docx,.xlsx" onChange={e => setArchivos([...e.target.files])} />
        </label>
        <Aviso>{error}</Aviso>
        <div className="fila">
          <button disabled={enviando}>{enviando ? 'Radicando…' : 'Radicar solicitud'}</button>
          <button type="button" className="secundario" onClick={() => nav(-1)}>Cancelar</button>
        </div>
      </form>
    </>
  )
}
