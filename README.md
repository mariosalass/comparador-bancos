# Handoff: SUGEF Dashboard — Rediseño ECOANALISIS

## Prompt listo para Claude Code

Copiá y pegá esto directamente en Claude Code dentro del repositorio `apisugef`:

---

```
Quiero que apliques un rediseño visual completo al frontend de este proyecto (apisugef/frontend).

El diseño de referencia está en el archivo adjunto `SUGEF Dashboard Rediseño.html`.
Es un prototipo HTML de alta fidelidad que muestra el look & feel final. Tu tarea es
RECREAR ese diseño en el stack existente (React + Vite + CSS) sin romper ninguna
funcionalidad actual.

## Cambios que necesito

### 1. App.css — Reemplazar sistema de tokens de diseño
Sustituir la paleta azul (#003d6b / #0066aa) por el sistema ECOANALISIS:

```css
:root {
  --crimson:       #8B1A1A;
  --crimson-l:     #A52020;
  --crimson-d:     #5C1010;
  --gold:          #C9A84C;
  --ink:           #0F0F0F;
  --charcoal:      #1C1C1C;
  --slate:         #2E2E2E;
  --muted:         #7A7068;
  --border:        #E2DDD8;
  --bg:            #FAF8F5;
  --warm:          #F5F2EE;
  --surface:       #FFFFFF;
  --sidebar-bg:    #1C1C1C;
  --header-bg:     #0F0F0F;
}
```

La fuente base cambia de `"Inter"` a `'Helvetica Neue', Helvetica, Arial, sans-serif`.

---

### 2. Header (.header en App.jsx)
- Background: `var(--header-bg)` (#0F0F0F), sin gradiente
- Height: 56px
- Logo: cuadrado 30×30px, background `var(--crimson)`, border-radius 2px, texto "SG" blanco
- Wordmark junto al logo: `<span style="color:#fff">eco</span><span style="color:var(--crimson)">análisis</span>` — font-weight 900, 15px
- Separador vertical fino (1px, rgba(255,255,255,0.12)) y texto "Sistema SUGEF" en 10px uppercase muted
- **ELIMINAR** el bloque de tipo de cambio / "Desde cache" del header derecho — solo mostrar cantidad de registros
- Border-bottom: 1px solid rgba(255,255,255,0.06)

---

### 3. Sidebar (.sidebar)
- Background: `#1C1C1C` (oscuro siempre, independiente del tema)
- Width: 220px
- Sin padding externo; navegación con items de 9px 16px
- Tabs (sidebar-tabs) rediseñados como nav-items verticales:
  - Cada item: flex, gap 10px, icon + label
  - Borde izquierdo 2px: transparente por defecto, `var(--crimson)` cuando activo
  - Background activo: rgba(139,26,26,0.18)
  - Color texto activo: #fff; inactivo: rgba(255,255,255,0.55)
  - Font-size: 12px
- Labels de sección (tipo "MÓDULOS"): 8px, uppercase, letter-spacing 0.16em, rgba(255,255,255,0.22)
- Formulario del sidebar (ReportForm, FinancialForm, RoeForm):
  - Fondo oscuro: inputs con background rgba(255,255,255,0.06), border rgba(255,255,255,0.1)
  - Labels: 8px uppercase rgba(255,255,255,0.3)
  - Botón primario: background var(--crimson), border-radius 2px, uppercase, font-weight 700

---

### 4. Área principal (.main)
- Background: `var(--bg)` (#FAF8F5)
- Padding: 20px 24px
- Gap entre secciones: 16px

---

### 5. Componente StatsCards
- Eliminar `border-radius: 12px` → usar 0 (sharp)
- Eliminar `box-shadow` → usar `border: 1px solid var(--border)`
- Reemplazar `border-left: 4px solid #0066aa` → `border-left: 3px solid var(--crimson)`
- Los 4 colores de acento de las tarjetas:
  - 1ra: var(--crimson) #8B1A1A
  - 2da: var(--gold)    #C9A84C
  - 3ra: #4A7FA5
  - 4ta: #6B9E6B
- stat-label: 8px, letter-spacing 0.12em
- stat-value: 26px, font-weight 900, letter-spacing -0.03em

---

### 6. Componente FilterPanel
- Contenedor: border 1px solid var(--border), sin border-radius, sin box-shadow
- Chips de filtro: border 1px solid var(--border), sin border-radius (border-radius: 1px), font-size 10px
- Chip activo: background var(--crimson), color #fff
- Dropdowns (ms-trigger): border-radius 1px, font-size 10px
- Botón "Limpiar": color var(--crimson), background transparent, border 1px solid var(--border)

---

### 7. ChartPanel (.card)
- Eliminar border-radius: 12px → 0
- Eliminar box-shadow → border: 1px solid var(--border)
- card-header: padding 12px 16px, border-bottom 1px solid var(--border)
- card-title: font-size 11px, font-weight 700, uppercase, letter-spacing 0.02em
- Tabs de tipo de gráfico (chart-type-tabs):
  - Border: 1px solid var(--border), sin border-radius
  - Tab activo: background var(--crimson), color #fff
  - Font-size: 10px
- La paleta de colores PALETTE en ChartPanel.jsx cambia a:
  ```js
  const PALETTE = [
    "#8B1A1A", "#C9A84C", "#4A7FA5", "#6B9E6B", "#8B6A4A",
    "#A52020", "#A88830", "#2E6080", "#4A8C4A", "#7A5040",
    "#C96060", "#D4A840", "#6A9FBF", "#6AAF6A", "#9A7060",
  ];
  ```

---

### 8. DataTable (.table-card)
- Eliminar border-radius → 0
- Eliminar box-shadow → border: 1px solid var(--border)
- thead th:
  - background: var(--warm) (#F5F2EE)
  - font-size: 8px, uppercase, letter-spacing 0.1em
  - color: var(--muted)
  - border-bottom: 1px solid var(--border)
- tbody td: font-size 11px, border-bottom: 1px solid var(--border)
- tbody tr:hover: background var(--warm)
- Búsqueda: border-radius 1px

---

### 9. RiskAnalysis
- Tabs superiores:
  - border-bottom: 1px solid var(--border), background var(--warm)
  - tab activo: color var(--crimson), border-bottom 2px var(--crimson)
- Selector "Analizar por": border rgba(107,158,107,0.3), background rgba(107,158,107,0.1)
- Botones de grupo: border-radius 20px (pill), activo background #4A8C4A

---

### 10. BCCRPanel
- Cards: border 1px solid var(--border), sin border-radius, sin box-shadow
- Card activa / hover: border-color var(--crimson), background rgba(139,26,26,0.04)
- Valores grandes: font-weight 900, letter-spacing -0.03em

---

### 11. Componente TrendChart
- Eliminar panel de KPIs con border-bottom/border-right → usar gap simple
- trend-kpi--up: color #4A8C4A (verde oscuro, no el verde brillante de antes)
- trend-kpi--down: color var(--crimson)
- Color de línea del gráfico: var(--crimson) en lugar de #0066aa

---

### 12. CompareChart — panel lateral de instituciones
- inst-panel: border-right 1px solid var(--border), sin border-radius en chips
- inst-chip: border-radius 2px (no pill), font-size 10px
- Color de institución activa: usar PALETTE nueva (empieza en crimson)

---

### 13. Estados vacíos (.empty-state)
- empty-icon: reemplazar emoji por símbolo tipográfico (◈ para cartera, ◉ para financiero, ◆ para riesgo, ⬡ para ROE)
- h3: font-size 14px, font-weight 700
- p: font-size 11px

---

### 14. Botones globales
- .btn-primary: eliminar gradiente, usar background var(--crimson), border-radius 2px, uppercase, letter-spacing 0.06em
- .btn-secondary: border-color var(--crimson), color var(--crimson), border-radius 2px
- .btn-export: border-radius 1px

---

### 15. Spinner (.spinner)
- border-top-color: var(--crimson) (en lugar de #0066aa)

---

### 16. ELIMINAR: Sección "Evolución tipo de cambio"
En el componente `TrendChart.jsx` (o donde se renderice el gráfico de línea de tipo de cambio),
**eliminar completamente** el bloque que muestra la evolución del tipo de cambio CRC/USD.
Esto incluye el sparkline, los valores Máx/Mín, y cualquier KPI asociado a la evolución temporal del TC.
El componente de tipo de cambio en el FilterPanel (input + toggle "Ver en USD" + botón BCCR) se mantiene.

---

### Notas importantes
- NO romper ninguna funcionalidad existente (fetch, filtros, exportación, cache)
- NO cambiar la estructura de componentes ni los nombres de clases funcionales
- SÍ cambiar colores, tipografía, border-radius, sombras, espaciado
- El archivo `SUGEF Dashboard Rediseño.html` adjunto es la referencia visual exacta — usalo
  para resolver cualquier ambigüedad sobre colores o espaciados
- Después de los cambios en App.css, revisá que todos los componentes hereden
  correctamente las variables CSS. Los colores hard-codeados como `#0066aa` deben
  reemplazarse por `var(--crimson)` en todos los archivos JSX
```

---

## Overview

Rediseño visual del frontend de `apisugef` — una app React+Vite que consume la API pública de SUGEF para mostrar datos del Sistema Financiero Nacional de Costa Rica. El rediseño aplica la identidad de marca **ECOANALISIS** (consultora económica) sobre la interfaz existente sin alterar ninguna funcionalidad.

## Fidelidad

**Alta fidelidad (hifi).** El archivo `SUGEF Dashboard Rediseño.html` es un prototipo pixel-perfect con colores, tipografía, espaciados e interacciones finales. El desarrollador debe recrear este diseño usando los componentes y patrones existentes del codebase React.

## Cambio principal: eliminar evolución de tipo de cambio

El único cambio funcional (no solo visual) es **eliminar el gráfico/sección de evolución del tipo de cambio** del área principal. El input de tipo de cambio en el `FilterPanel` se mantiene intacto.

## Archivos del repositorio afectados

| Archivo | Cambios |
|---|---|
| `frontend/src/App.css` | Reemplazo completo de tokens + todos los componentes base |
| `frontend/src/App.jsx` | Header rediseñado, sidebar dark, status strip |
| `frontend/src/components/StatsCards.jsx` | Estilo cards KPI |
| `frontend/src/components/FilterPanel.jsx` | Chips, dropdowns, tipo de cambio |
| `frontend/src/components/ChartPanel.jsx` | Paleta PALETTE, tabs, cards |
| `frontend/src/components/DataTable.jsx` | Tabla flat, sin radius |
| `frontend/src/components/TrendChart.jsx` | **Eliminar bloque de evolución TC** |
| `frontend/src/components/CompareChart.jsx` | Panel lateral instituciones |
| `frontend/src/components/BCCRPanel.jsx` | Cards flat, acento crimson |
| `frontend/src/components/RiskAnalysis.jsx` | Tabs, selector grupo |

## Design Tokens

```css
--crimson:    #8B1A1A   /* acento principal */
--crimson-l:  #A52020   /* hover / light */
--crimson-d:  #5C1010   /* dark / pressed */
--gold:       #C9A84C   /* acento secundario */
--ink:        #0F0F0F   /* texto principal */
--charcoal:   #1C1C1C   /* sidebar bg */
--slate:      #2E2E2E   /* texto secundario */
--muted:      #7A7068   /* texto terciario, labels */
--border:     #E2DDD8   /* bordes */
--bg:         #FAF8F5   /* fondo principal */
--warm:       #F5F2EE   /* fondo cálido, tabla head */
--surface:    #FFFFFF   /* cards, superficies */
```

**Tipografía:** `'Helvetica Neue', Helvetica, Arial, sans-serif` (reemplaza Inter)

**Espaciado base:** 4px grid. Padding de cards: 12px 16px. Gap entre secciones: 16px.

**Border radius:** 0–2px en todos los componentes (estilo editorial flat, sin rounded corners).

**Sombras:** Ninguna. Usar `border: 1px solid var(--border)` en su lugar.

## Archivos en este handoff

- `SUGEF Dashboard Rediseño.html` — Prototipo HTML de referencia visual completa
- `README.md` — Este documento con el prompt y especificaciones

## Assets

No se requieren imágenes ni iconos externos. Los íconos son caracteres Unicode tipográficos (◈ ◉ ◆ ◇ ⬡).
