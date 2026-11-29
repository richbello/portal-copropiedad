import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, pesos } from '../api'
import { Aviso, Encabezado, useDatos } from '../App'

// Botón y formulario de pago en línea dentro del estado de cuenta
export function PagarEnLinea({ unidadId, saldo }) {
  const { datos: cfg } = useDatos('/api/pagos-en-linea/config')
  const [valor, setValor] = useState('')
  const [error, setError] = useState('')
  const [yendo, setYendo] = useState(false)
  useEffect(() => { setValor(saldo > 0 ? String(Math.round(saldo)) : '') }, [saldo, unidadId])
  if (!cfg?.activo || !(saldo > 0)) return null

  async function pagar(e) {
    e.preventDefault(); setError(''); setYendo(true)
    try {
      const r = await api.post('/api/pagos-en-linea', { unidad_id: unidadId, valor: Number(valor) })
      window.location.assign(r.url)
    } catch (err) { setError(err.message); setYendo(false) }
  }

  return (
    <form className="panel formulario" onSubmit={pagar} style={{ marginTop: 16 }}>
      <div className="fila" style={{ justifyContent: 'space-between' }}>
        <h2 style={{ margin: 0 }}>Pagar en línea</h2>
        <span className="peq suave">PSE · Nequi · tarjeta · Botón Bancolombia{cfg.pasarela === 'simulada' && ' (modo de prueba)'}</span>
      </div>
      <div className="fila" style={{ alignItems: 'end' }}>
        <label style={{ flex: '1 1 200px' }}>Valor a pagar
          <input type="number" min={1500} max={Math.round(saldo)} step={1} required value={valor} onChange={e => setValor(e.target.value)} />
        </label>
        <button disabled={yendo} style={{ minHeight: 44 }}>{yendo ? 'Abriendo la pasarela…' : `Pagar ${pesos(valor)}`}</button>
      </div>
      <div className="fila peq">
        <button type="button" className="chip" onClick={() => setValor(String(Math.round(saldo)))}>Todo el saldo ({pesos(saldo)})</button>
      </div>
      <Aviso>{error}</Aviso>
      <p className="peq suave" style={{ margin: 0 }}>Su pago se aplica automáticamente apenas el banco lo confirme. No necesita enviar el soporte a la administración.</p>
    </form>
  )
}

const TEXTO_ESTADO = {
  PENDING: ['info', 'Esperando la confirmación del banco…'],
  APPROVED: ['ok', 'Pago aprobado. Ya se aplicó a su estado de cuenta.'],
  DECLINED: ['error', 'El banco rechazó el pago. No se hizo ningún cobro.'],
  VOIDED: ['error', 'El pago fue anulado.'],
  ERROR: ['error', 'Hubo un problema con el pago. Si le descontaron, comuníquese con la administración.'],
}

function EstadoPago({ p }) {
  const [tipo, texto] = TEXTO_ESTADO[p.estado] || TEXTO_ESTADO.ERROR
  return (
    <section className="panel pila" style={{ maxWidth: 560 }}>
      <div className={`aviso ${tipo}`}><strong>{texto}</strong></div>
      <table><tbody>
        <tr><td className="suave">Valor</td><td className="derecha"><strong>{pesos(p.valor)}</strong></td></tr>
        <tr><td className="suave">Unidad</td><td className="derecha">{p.unidad}</td></tr>
        <tr><td className="suave">Referencia</td><td className="derecha num">{p.referencia}</td></tr>
        {p.medio && <tr><td className="suave">Medio</td><td className="derecha">{p.medio}</td></tr>}
      </tbody></table>
      <div><Link className="boton" to="/estado-cuenta">Ver estado de cuenta</Link></div>
    </section>
  )
}

// Regreso desde Wompi: el estado lo confirma el webhook; aquí solo se consulta hasta que termine
export function PagoResultado() {
  const [params] = useSearchParams()
  const ref = params.get('ref')
  const { datos: p, error, recargar } = useDatos(ref ? `/api/pagos-en-linea/${ref}` : null)
  useEffect(() => {
    if (p?.estado !== 'PENDING') return
    const t = setInterval(recargar, 4000)
    return () => clearInterval(t)
  }, [p?.estado, recargar])
  return (
    <>
      <Encabezado titulo="Resultado del pago" />
      <Aviso>{error || (!ref && 'Falta la referencia del pago')}</Aviso>
      {p && <EstadoPago p={p} />}
    </>
  )
}

// Pasarela simulada: solo existe en instalaciones de prueba sin llaves de Wompi
export function PagoSimulado() {
  const { referencia } = useParams()
  const { datos: p, error, setDatos } = useDatos(`/api/pagos-en-linea/${referencia}`)
  const [err, setErr] = useState('')
  async function decidir(aprobar) {
    setErr('')
    try { setDatos(await api.post(`/api/pagos-en-linea/${referencia}/simular`, { aprobar })) } catch (e) { setErr(e.message) }
  }
  return (
    <>
      <Encabezado titulo="Pasarela de pago de prueba" descripcion="Así se vería el paso por Wompi. En producción aquí el residente elige PSE, Nequi o tarjeta." />
      <Aviso>{error || err}</Aviso>
      {p && p.estado === 'PENDING' && <section className="panel pila" style={{ maxWidth: 560 }}>
        <div className="aviso alerta peq">Modo de prueba: no se mueve dinero real.</div>
        <div><div className="peq suave">Valor</div><div style={{ fontSize: '2rem', fontWeight: 700 }}>{pesos(p.valor)}</div>
          <div className="peq suave">{p.unidad} · ref. {p.referencia}</div></div>
        <div className="fila"><button onClick={() => decidir(true)}>Simular pago aprobado</button>
          <button className="secundario" onClick={() => decidir(false)}>Simular pago rechazado</button></div>
      </section>}
      {p && p.estado !== 'PENDING' && <EstadoPago p={p} />}
    </>
  )
}
