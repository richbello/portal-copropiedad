// Crédito del fabricante del software: pantallas de ingreso y menú lateral
export function Credito({ estilo }) {
  return (
    <p className="credito" style={estilo}>
      Creado por X_Irin Technologies SAS · NIT 902128544-8<br />© {new Date().getFullYear()} Derechos reservados
    </p>
  )
}
