// Helpers de formato y cálculo — demo Índices

// "20260531" → { year: 2026, month: 5 }
export const parsePeriodo = (p) => ({
  year: Number(p.slice(0, 4)),
  month: Number(p.slice(4, 6)),
});

const MESES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

export const nombrePeriodo = (p) => {
  const { year, month } = parsePeriodo(p);
  return `${MESES[month - 1]} ${year}`;
};

export const nombreMesCorto = (p) => {
  const { year, month } = parsePeriodo(p);
  return `${MESES[month - 1].slice(0, 3)} ${String(year).slice(2)}`;
};

export const fmtPct = (v, d = 1) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : `${v.toFixed(d)} %`;

export const fmtVeces = (v, d = 1) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : `${v.toFixed(d)}×`;

// Montos en colones, legibles para público general.
export const fmtColones = (v) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const abs = Math.abs(v);
  const sign = v < 0 ? "−" : "";
  if (abs >= 1e12) return `${sign}₡${(abs / 1e12).toFixed(2)} billones`;
  if (abs >= 1e9) return `${sign}₡${Math.round(abs / 1e6).toLocaleString("es-CR")} millones`;
  if (abs >= 1e6) return `${sign}₡${(abs / 1e6).toFixed(1)} millones`;
  return `${sign}₡${Math.round(abs).toLocaleString("es-CR")}`;
};

// Nombres cortos para chips y gráficos.
export const NOMBRE_CORTO = {
  4000000019: "BCR",
  4000001021: "Banco Nacional",
  4000042152: "Banco Popular",
  3007078890: "BANHVI",
  3101012009: "BAC",
  3101048587: "BCT",
  3101216492: "Cathay",
  3101692649: "CMB",
  3101046008: "Davivienda",
  3101484559: "Banco General",
  3101079006: "Improsa",
  3101023155: "Lafise",
  3101127487: "Promerica",
  3101046536: "Davibank",
  3101089984: "Prival",
};

export const nombreCorto = (codigo, alias) =>
  NOMBRE_CORTO[codigo] ?? NOMBRE_CORTO[Number(codigo)] ?? alias;
