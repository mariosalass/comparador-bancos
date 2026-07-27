import { useMemo, useState } from "react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, LineChart, Line, Cell, ReferenceLine,
} from "recharts";
import snapshot from "./data/snapshot.json";
import {
  fmtColones, fmtPct, fmtVeces,
  nombreCorto, nombrePeriodo, nombreMesCorto,
} from "./format";

const GRID = "rgba(255,255,255,0.06)";
const TICK = "#A1A1AA";
// Un color distinto por banco, estable por posición en `bancos` (orden del
// snapshot: BCR, Banco Nacional, Popular, BANHVI, BAC, BCT, Cathay, CMB,
// Davivienda, Banco General, Improsa, Lafise, Promerica, Davibank, Prival).
// Los primeros 5 mantienen los colores originales de la demo; el resto toma
// la paleta ya usada en el proyecto base (utils/chartStyles.js) para no
// introducir un esquema nuevo.
const SERIE = [
  "#DC2626", "#3B82F6", "#EAB308", "#5C7A9E", "#9CA3AF",
  "#22c55e", "#C9A84C", "#6A9FBF", "#8B5CF6", "#4A7FA5",
  "#c0946a", "#ef4444", "#8fb8d6", "#6AAF6A", "#D4A840",
];
// Texto oscuro para avatares con fondo claro
const AVATAR_TEXTO_OSCURO = new Set([
  "#EAB308", "#9CA3AF", "#22c55e", "#C9A84C", "#6A9FBF",
  "#c0946a", "#8fb8d6", "#6AAF6A", "#D4A840",
]);
const textoAvatar = (color) => (AVATAR_TEXTO_OSCURO.has(color) ? "#1c1b1b" : "#fff");

const tooltipStyle = {
  background: "#1c1b1b",
  border: "1px solid #262626",
  borderRadius: 6,
  padding: "8px 12px",
  fontSize: 12,
  color: "#e5e2e1",
};

// Iniciales para el avatar de la entidad ("Banco Nacional" → BN, "BCR" → BC)
const iniciales = (nombre) => {
  const partes = nombre.trim().split(/\s+/);
  return (partes.length >= 2 ? partes[0][0] + partes[1][0] : nombre.slice(0, 2)).toUpperCase();
};

// `val` redondea igual que la vista para que el resaltado nunca contradiga
// lo que se lee (dos celdas con el mismo texto jamás quedan una verde y otra roja).
const rnd = (v, d) => (v === null || v === undefined ? v : +Number(v).toFixed(d));

// ── Catálogo completo de indicadores (mismos campos que el proyecto base) ──
// modo: mayorMejor (verde el más alto) · menorMejor (verde el más bajo)
//       mayorRojo (solo se marca el más alto) · neutro (sin resaltado)
const pct2 = (campo) => ({
  tipo: "pct",
  ver: (d) => fmtPct(d?.ratios?.[campo], 2),
  val: (d) => rnd(d?.ratios?.[campo], 2),
});
const monto = (campo) => ({
  tipo: "monto",
  ver: (d) => fmtColones(d?.raw?.[campo]),
  val: (d) => d?.raw?.[campo] ?? null,
});
const INDICADORES = [
  { key: "roe",        label: "ROE (%)",                    modo: "mayorMejor", ...pct2("roe") },
  { key: "roa",        label: "ROA (%)",                    modo: "mayorMejor", ...pct2("roa") },
  { key: "mult",       label: "Mult. Capital",              modo: "neutro", tipo: "veces",
    ver: (d) => fmtVeces(d?.ratios?.equity_multiplier, 2),
    val: (d) => rnd(d?.ratios?.equity_multiplier, 2) },
  { key: "util",       label: "Util. Activos (%)",          modo: "mayorMejor", ...pct2("asset_utilization") },
  { key: "ing_fin",    label: "Ing. Financieros (% act.)",  modo: "mayorMejor", ...pct2("interest_income_ratio") },
  { key: "ing_nofin",  label: "Ing. No Financ. (% act.)",   modo: "mayorMejor", ...pct2("noninterest_income_ratio") },
  { key: "gasto_tot",  label: "Gastos Totales (% act.)",    modo: "menorMejor", ...pct2("expense_ratio") },
  { key: "gasto_fin",  label: "Gastos Financ. (% act.)",    modo: "menorMejor", ...pct2("interest_expense_ratio") },
  { key: "gasto_adm",  label: "Gastos Admin. (% act.)",     modo: "menorMejor", ...pct2("noninterest_expense_ratio") },
  { key: "gasto_per",  label: "Gastos Personal (% act.)",   modo: "menorMejor", ...pct2("gastos_personal_ratio") },
  { key: "estim",      label: "Estimaciones (% act.)",      modo: "menorMejor", ...pct2("provisions_ratio") },
  { key: "imp",        label: "Impuestos (% act.)",         modo: "menorMejor", ...pct2("tax_ratio") },
  { key: "utilidad",   label: "Utilidad Neta",              modo: "neutro", ...monto("net_income") },
  { key: "activo",     label: "Activo Total",               modo: "neutro", ...monto("total_assets") },
  { key: "patrimonio", label: "Patrimonio",                 modo: "neutro", ...monto("total_equity") },
  { key: "ingresos",   label: "Ingresos Totales",           modo: "neutro", ...monto("total_revenue") },
];

// Formato de valores en los gráficos según el tipo del indicador elegido
const fmtValorGrafico = (tipo, v) =>
  tipo === "monto" ? fmtColones(v) : tipo === "veces" ? fmtVeces(v, 2) : fmtPct(v, 2);
const tickEjeY = (tipo) => (v) => {
  if (tipo === "veces") return `${v}×`;
  if (tipo === "monto") {
    const abs = Math.abs(v);
    if (abs >= 1e12) return `₡${(v / 1e12).toFixed(1)} B`;
    if (abs >= 1e9) return `₡${(v / 1e9).toFixed(0)} mil M`;
    if (abs >= 1e6) return `₡${(v / 1e6).toFixed(0)} M`;
    return `₡${v}`;
  }
  return `${v} %`;
};

// Columnas de la tabla de evolución (mismas del proyecto base)
const EVO_KEYS = ["roe", "roa", "mult", "util", "ing_fin", "gasto_fin", "gasto_adm", "estim"];
const EVO_LABELS = {
  roe: "ROE", roa: "ROA", mult: "Mult. Capital", util: "Util. Activos",
  ing_fin: "Ing. Financieros", gasto_fin: "Gasto Financiero",
  gasto_adm: "Gastos Admin.", estim: "Estimaciones",
};

export default function App() {
  const { bancos, periodos, datos, corte, fuente } = snapshot;

  const [periodo, setPeriodo] = useState(corte);
  const [seleccion, setSeleccion] = useState([]);
  // Columnas visibles de la matriz (construible por el usuario)
  const [cols, setCols] = useState(["roe", "roa", "mult", "util"]);
  // Indicador graficado en barras y serie de tiempo
  const [indGrafico, setIndGrafico] = useState("roe");
  const defGrafico = INDICADORES.find((m) => m.key === indGrafico);
  // Tabla de evolución: rango + alcance
  const [rangoIni, setRangoIni] = useState(periodos[0]);
  const [rangoFin, setRangoFin] = useState(corte);
  const [alcance, setAlcance] = useState("consolidado");

  const datosPeriodo = datos[periodo] ?? {};
  const colorDe = (codigo) => SERIE[bancos.findIndex((b) => b.codigo === codigo) % SERIE.length];

  const toggle = (codigo) =>
    setSeleccion((prev) =>
      prev.includes(codigo) ? prev.filter((c) => c !== codigo) : [...prev, codigo]);

  const toggleCol = (key) =>
    setCols((prev) => {
      if (prev.includes(key)) {
        return prev.length > 1 ? prev.filter((k) => k !== key) : prev; // mínimo 1
      }
      return [...prev, key];
    });

  const defsVisibles = INDICADORES.filter((m) => cols.includes(m.key));

  // Filas de la matriz (bancos seleccionados; dato = {ratios, raw} del período)
  const filas = useMemo(
    () =>
      seleccion
        .map((codigo) => {
          const b = bancos.find((x) => x.codigo === codigo);
          if (!b) return null;
          return {
            codigo,
            nombre: nombreCorto(codigo, b.alias),
            alias: b.alias,
            dato: datosPeriodo[codigo] ?? null,
          };
        })
        .filter(Boolean),
    [seleccion, bancos, datosPeriodo, periodos, datos]
  );

  // Extremos por indicador visible (solo si hay ≥2 valores distintos)
  const extremos = useMemo(() => {
    const res = {};
    for (const m of defsVisibles) {
      if (m.modo === "neutro") continue;
      const vals = filas
        .map((f) => ({ codigo: f.codigo, v: m.val(f.dato) }))
        .filter((x) => x.v !== null && x.v !== undefined && Number.isFinite(x.v));
      if (vals.length < 2) continue;
      const nums = vals.map((x) => x.v);
      const max = Math.max(...nums);
      const min = Math.min(...nums);
      if (max === min) continue;
      const setDe = (valor) => new Set(vals.filter((x) => x.v === valor).map((x) => x.codigo));
      if (m.modo === "mayorRojo") {
        res[m.key] = { best: new Set(), worst: setDe(max) };
      } else {
        const mejor = m.modo === "mayorMejor" ? max : min;
        const peor = m.modo === "mayorMejor" ? min : max;
        res[m.key] = { best: setDe(mejor), worst: setDe(peor) };
      }
    }
    return res;
  }, [filas, defsVisibles]);

  const clase = (mKey, codigo) => {
    const e = extremos[mKey];
    if (!e) return "";
    if (e.best.has(codigo)) return "celda-best";
    if (e.worst.has(codigo)) return "celda-worst";
    return "";
  };

  // Gráfico de barras: indicador elegido, del período, por banco seleccionado
  const barras = useMemo(
    () =>
      filas
        .map((f) => ({ codigo: f.codigo, nombre: f.nombre, valor: defGrafico.val(f.dato) }))
        .filter((x) => x.valor !== null && x.valor !== undefined && Number.isFinite(x.valor))
        .sort((a, b) => b.valor - a.valor),
    [filas, defGrafico]
  );

  // Serie de tiempo: indicador elegido de cada banco seleccionado
  const serie = useMemo(
    () =>
      periodos.map((p) => {
        const punto = { mes: nombreMesCorto(p) };
        for (const cod of seleccion) {
          const v = defGrafico.val(datos[p]?.[cod] ?? null);
          punto[cod] = v === null || v === undefined || !Number.isFinite(v) ? null : v;
        }
        return punto;
      }),
    [periodos, datos, seleccion, defGrafico]
  );

  // ── Consolidado exacto de los bancos seleccionados para un período ──
  // Ratios sobre activos → promedio ponderado por activos (≡ Σnum/Σactivos);
  // ROE → ponderado por patrimonio; multiplicador → Σactivos/Σpatrimonio.
  const consolidar = (p) => {
    const dp = datos[p] ?? {};
    const items = seleccion.map((c) => dp[c]).filter(Boolean);
    if (!items.length) return null;
    const suma = (f) => items.reduce((s, d) => s + (d.raw[f] ?? 0), 0);
    const A = suma("total_assets");
    const E = suma("total_equity");
    if (!A || !E) return null;
    const pond = (campo, pesoCampo) => {
      let num = 0, den = 0;
      for (const d of items) {
        const v = d.ratios[campo];
        const w = d.raw[pesoCampo];
        if (v !== null && v !== undefined && w) { num += v * w; den += w; }
      }
      return den ? num / den : null;
    };
    return {
      ratios: {
        roe: pond("roe", "total_equity"),
        roa: pond("roa", "total_assets"),
        equity_multiplier: A / E,
        asset_utilization: pond("asset_utilization", "total_assets"),
        interest_income_ratio: pond("interest_income_ratio", "total_assets"),
        interest_expense_ratio: pond("interest_expense_ratio", "total_assets"),
        noninterest_expense_ratio: pond("noninterest_expense_ratio", "total_assets"),
        provisions_ratio: pond("provisions_ratio", "total_assets"),
      },
      raw: { total_assets: A, total_equity: E },
    };
  };

  // Alcance efectivo: si el banco elegido ya no está seleccionado → consolidado
  const alcanceEf = alcance !== "consolidado" && !seleccion.includes(alcance)
    ? "consolidado" : alcance;

  const idxIni = Math.min(periodos.indexOf(rangoIni), periodos.indexOf(rangoFin));
  const idxFin = Math.max(periodos.indexOf(rangoIni), periodos.indexOf(rangoFin));
  const defsEvo = EVO_KEYS.map((k) => INDICADORES.find((m) => m.key === k));

  const filasEvo = useMemo(() => {
    if (!seleccion.length) return [];
    return periodos.slice(idxIni, idxFin + 1).map((p) => ({
      periodo: p,
      dato: alcanceEf === "consolidado" ? consolidar(p) : datos[p]?.[alcanceEf] ?? null,
    }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [periodos, idxIni, idxFin, alcanceEf, seleccion, datos]);

  const exportarCSV = () => {
    const enc = (s) => `"${String(s).replaceAll('"', '""')}"`;
    const lineas = [
      ["Entidad", ...defsVisibles.map((m) => m.label)].map(enc).join(";"),
      ...filas.map((f) =>
        [f.alias, ...defsVisibles.map((m) => m.val(f.dato) ?? "")].map(enc).join(";")
      ),
      "",
      enc(`Corte: ${nombrePeriodo(periodo)} — cifras acumuladas del año. Fuente: SUGEF (datos públicos).`),
    ];
    const blob = new Blob(["﻿" + lineas.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `indices_${periodo.slice(0, 6)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const haySeleccion = filas.length > 0;

  return (
    <>
      <div className="topbar">
        <div className="wrap topbar-inner">
          <div className="topbar-left">
            <div className="brand">
              <span className="eco">eco</span><span className="rojo">análisis</span>
            </div>
            <nav className="nav-tabs" aria-label="Secciones">
              <span className="nav-tab on">Índices</span>
              <span className="nav-tab">Demo</span>
            </nav>
          </div>
          <select
            className="periodo"
            value={periodo}
            onChange={(e) => setPeriodo(e.target.value)}
            aria-label="Período"
          >
            {[...periodos].reverse().map((p) => (
              <option key={p} value={p}>{nombrePeriodo(p)}</option>
            ))}
          </select>
        </div>
      </div>

      <main className="wrap">
        <section className="pagehead">
          <h1>Comparativa de Entidades</h1>
          <p className="lead">
            Analizá y contrastá el rendimiento de los principales bancos de Costa Rica.
            Seleccioná múltiples entidades para visualizar sus métricas de rentabilidad,
            ingresos, gastos y apalancamiento, calculadas con los datos públicos que
            cada banco reporta a la SUGEF.
          </p>
        </section>

        <section className="selector" aria-label="Selección de entidades">
          <div className="selector-head">
            <div className="overline">Seleccionar entidades</div>
            {seleccion.length > 0 && (
              <button className="link-clear" onClick={() => setSeleccion([])}>
                Limpiar selección
              </button>
            )}
          </div>
          <div className="chips">
            {bancos.map((b) => {
              const on = seleccion.includes(b.codigo);
              return (
                <button
                  key={b.codigo}
                  className={`chip ${on ? "on" : ""}`}
                  onClick={() => toggle(b.codigo)}
                  title={b.alias}
                  aria-pressed={on}
                >
                  {nombreCorto(b.codigo, b.alias)}
                  {on && <span className="x">✕</span>}
                </button>
              );
            })}
          </div>
        </section>

        {!haySeleccion && (
          <div className="card nodata">
            Seleccioná al menos un banco para ver la matriz de indicadores
            y los gráficos comparativos.
          </div>
        )}

        {haySeleccion && (
          <>
            {/* ── Matriz de Indicadores Clave (construible) ── */}
            <section className="card" aria-label="Matriz de indicadores">
              <div className="card-head">
                <div className="card-title">
                  <span className="ico" aria-hidden="true">
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
                      <rect x="1.5" y="1.5" width="13" height="13" rx="1.5" />
                      <path d="M1.5 6h13M6 6v8.5" />
                    </svg>
                  </span>
                  Matriz de Indicadores Clave
                </div>
                <button className="btn-ghost" onClick={exportarCSV}>
                  <svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                    <path d="M8 2v8m0 0l-3-3m3 3l3-3M2.5 13.5h11" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  Exportar Reporte
                </button>
              </div>
              <div className="col-picker">
                <span className="overline">Indicadores</span>
                <div className="mini-chips">
                  {INDICADORES.map((m) => (
                    <button
                      key={m.key}
                      className={`mini-chip ${cols.includes(m.key) ? "on" : ""}`}
                      onClick={() => toggleCol(m.key)}
                      aria-pressed={cols.includes(m.key)}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="table-wrap">
                <table className="matriz">
                  <thead>
                    <tr>
                      <th>Entidad</th>
                      {defsVisibles.map((m) => <th key={m.key}>{m.label}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {filas.map((f) => (
                      <tr key={f.codigo}>
                        <td>
                          <span className="ent-cell">
                            <span className="ent-avatar" style={{ background: colorDe(f.codigo), color: textoAvatar(colorDe(f.codigo)) }}>
                              {iniciales(f.nombre)}
                            </span>
                            <span className="ent-nombre">{f.nombre}</span>
                          </span>
                        </td>
                        {f.dato === null ? (
                          <td colSpan={defsVisibles.length} style={{ color: "#A1A1AA", fontWeight: 400 }}>
                            Sin datos publicados en {nombrePeriodo(periodo)}
                          </td>
                        ) : (
                          defsVisibles.map((m) => (
                            <td key={m.key} className={clase(m.key, f.codigo)}>
                              {m.ver(f.dato)}
                            </td>
                          ))
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="nota-celdas">
                <span aria-hidden="true">ⓘ</span>
                <span>
                  Celdas resaltadas: en indicadores de ingresos y rentabilidad,{" "}
                  <span className="pos">verde</span> es el más alto y{" "}
                  <span className="neg">rojo</span> el más bajo; en los de gastos,{" "}
                  <span className="pos">verde</span> es el más bajo (mejor).
                  El multiplicador de capital y los valores absolutos no se califican.
                  Ratios acumulados del año, expresados como % del activo total cuando
                  se indica.
                </span>
              </div>
            </section>

            {/* ── Gráficos ── */}
            <section className="card" aria-label="Indicador a graficar">
              <div className="col-picker" style={{ borderBottom: "none" }}>
                <span className="overline">Graficar indicador</span>
                <div className="mini-chips">
                  {INDICADORES.map((m) => (
                    <button
                      key={m.key}
                      className={`mini-chip ${indGrafico === m.key ? "on" : ""}`}
                      onClick={() => setIndGrafico(m.key)}
                      aria-pressed={indGrafico === m.key}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
            </section>

            <div className="charts-grid">
              <section className="card" aria-label={`Comparación de ${defGrafico.label}`}>
                <div className="card-head">
                  <div className="card-title">
                    <span className="ico" aria-hidden="true">
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
                        <path d="M2 14V8M6.5 14V4M11 14V6.5M15 14V2" strokeLinecap="round" />
                      </svg>
                    </span>
                    Comparación de {defGrafico.label}
                  </div>
                  <div className="card-meta">{nombrePeriodo(periodo)}</div>
                </div>
                <div className="card-body">
                  <div style={{ width: "100%", height: 260 }}>
                    <ResponsiveContainer>
                      <BarChart data={barras} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                        <CartesianGrid stroke={GRID} vertical={false} />
                        <XAxis dataKey="nombre" tick={{ fill: TICK, fontSize: 11 }} interval={0} />
                        <YAxis
                          tick={{ fill: TICK, fontSize: 11 }}
                          tickFormatter={tickEjeY(defGrafico.tipo)}
                          width={defGrafico.tipo === "monto" ? 80 : 50}
                        />
                        <Tooltip
                          contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.04)" }}
                          formatter={(v) => [fmtValorGrafico(defGrafico.tipo, v), defGrafico.label]}
                        />
                        <Bar dataKey="valor" radius={[2, 2, 0, 0]} isAnimationActive={false}>
                          {barras.map((x) => <Cell key={x.codigo} fill={colorDe(x.codigo)} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </section>

              <section className="card" aria-label={`Evolución histórica de ${defGrafico.label}`}>
                <div className="card-head">
                  <div className="card-title">
                    <span className="ico" aria-hidden="true">
                      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
                        <path d="M1.5 12.5l4-5 3 3 6-8" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    </span>
                    Serie de Tiempo: {defGrafico.label}
                  </div>
                  <div className="card-meta">
                    {nombreMesCorto(periodos[0])} – {nombreMesCorto(periodos[periodos.length - 1])}
                  </div>
                </div>
                <div className="card-body">
                  <div style={{ width: "100%", height: 260 }}>
                    <ResponsiveContainer>
                      <LineChart data={serie} margin={{ top: 14, right: 12, bottom: 4, left: 0 }}>
                        <CartesianGrid stroke={GRID} vertical={false} />
                        <XAxis dataKey="mes" tick={{ fill: TICK, fontSize: 11 }} />
                        <YAxis
                          tick={{ fill: TICK, fontSize: 11 }}
                          tickFormatter={tickEjeY(defGrafico.tipo)}
                          width={defGrafico.tipo === "monto" ? 80 : 50}
                        />
                        {/* Cambio de año: línea punteada en cada enero */}
                        {periodos
                          .filter((p) => p.slice(4, 6) === "01")
                          .map((p) => (
                            <ReferenceLine
                              key={p}
                              x={nombreMesCorto(p)}
                              stroke="rgba(255,255,255,0.38)"
                              strokeDasharray="5 4"
                              label={{
                                value: p.slice(0, 4),
                                fill: TICK,
                                fontSize: 10,
                                position: "top",
                              }}
                            />
                          ))}
                        <Tooltip
                          contentStyle={tooltipStyle}
                          formatter={(v, name) => [
                            fmtValorGrafico(defGrafico.tipo, v),
                            nombreCorto(name, bancos.find((b) => b.codigo === name)?.alias ?? name),
                          ]}
                        />
                        {seleccion.map((cod) => (
                          <Line
                            key={cod} type="monotone" dataKey={cod}
                            stroke={colorDe(cod)} strokeWidth={2}
                            dot={false} connectNulls isAnimationActive={false}
                          />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="leyenda">
                    {filas.map((f) => (
                      <span key={f.codigo} className="leyenda-item">
                        <span className="dot" style={{ background: colorDe(f.codigo) }} />
                        {f.nombre}
                      </span>
                    ))}
                  </div>
                </div>
              </section>
            </div>

            {/* ── Evolución de Indicadores (tabla) ── */}
            <section className="card" aria-label="Evolución de indicadores">
              <div className="card-head">
                <div className="card-title">
                  <span className="ico" aria-hidden="true">
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
                      <path d="M2 2v12h12M5 10v2M8 7v5M11 4v8" strokeLinecap="round" />
                    </svg>
                  </span>
                  Evolución de Indicadores
                  <span className="card-meta" style={{ fontWeight: 500 }}>
                    {alcanceEf === "consolidado"
                      ? `Consolidado — ${seleccion.length} ${seleccion.length === 1 ? "institución" : "instituciones"}`
                      : bancos.find((b) => b.codigo === alcanceEf)?.alias}
                  </span>
                </div>
              </div>
              <div className="evo-controls">
                <div className="evo-row">
                  <span className="overline">Desde</span>
                  <select className="periodo" value={rangoIni} onChange={(e) => setRangoIni(e.target.value)} aria-label="Desde">
                    {periodos.map((p) => <option key={p} value={p}>{nombrePeriodo(p)}</option>)}
                  </select>
                  <span className="overline">Hasta</span>
                  <select className="periodo" value={rangoFin} onChange={(e) => setRangoFin(e.target.value)} aria-label="Hasta">
                    {periodos.map((p) => <option key={p} value={p}>{nombrePeriodo(p)}</option>)}
                  </select>
                </div>
                <div className="evo-row">
                  <span className="overline">Institución</span>
                  <div className="mini-chips">
                    <button
                      className={`mini-chip ${alcanceEf === "consolidado" ? "on" : ""}`}
                      onClick={() => setAlcance("consolidado")}
                    >
                      Consolidado (selección)
                    </button>
                    {filas.map((f) => (
                      <button
                        key={f.codigo}
                        className={`mini-chip ${alcanceEf === f.codigo ? "on" : ""}`}
                        onClick={() => setAlcance(f.codigo)}
                      >
                        {f.nombre}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              <div className="table-wrap">
                <table className="matriz evo">
                  <thead>
                    <tr>
                      <th>Período</th>
                      {defsEvo.map((m) => <th key={m.key}>{EVO_LABELS[m.key]}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {filasEvo.map(({ periodo: p, dato }) => (
                      <tr key={p} className={p === periodo ? "fila-sel" : ""}>
                        <td style={{ fontWeight: p === periodo ? 700 : 500, color: p === periodo ? "#FAFAFA" : undefined }}>
                          {nombreMesCorto(p)}{p === periodo ? " ◀" : ""}
                        </td>
                        {dato === null ? (
                          <td colSpan={defsEvo.length} style={{ color: "#A1A1AA", fontWeight: 400 }}>
                            Sin datos
                          </td>
                        ) : (
                          defsEvo.map((m) => <td key={m.key}>{m.ver(dato)}</td>)
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="nota-celdas">
                <span aria-hidden="true">◀</span>
                <span>
                  Período seleccionado en la barra superior. El consolidado pondera cada
                  ratio por su denominador real (activos o patrimonio de cada banco), por
                  lo que equivale a sumar los estados financieros de la selección.
                </span>
              </div>
            </section>
          </>
        )}

        <div className="aviso" id="nota">
          <strong>Nota metodológica.</strong> El ROE y el ROA se muestran tal como se
          derivan de los estados financieros de SUGEF: <strong>acumulados del año
          calendario</strong>. Por eso en enero los valores arrancan cerca de cero y
          crecen mes a mes hasta diciembre, que refleja el resultado del año completo.
          Para comparar bancos entre sí, usá siempre el mismo mes. Esta es una demo
          informativa con datos públicos: no constituye asesoría financiera ni refleja
          la posición de ninguna entidad.
        </div>

        <footer>
          <div className="footer-row">
            <div>© 2026 ecoanálisis. Cifras acumuladas a {nombrePeriodo(periodo)}.</div>
            <div className="footer-links">
              <a href="#nota">Nota metodológica</a>
              <span>Fuente: SUGEF</span>
            </div>
          </div>
          <div className="footer-engine">
            Ecoanálisis Analytics · demo estática — sin backend ni credenciales.
            {" "}{fuente}.
          </div>
        </footer>
      </main>
    </>
  );
}
