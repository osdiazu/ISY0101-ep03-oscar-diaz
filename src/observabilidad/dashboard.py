"""Dashboard de monitoreo del agente (IL3.1, IE4).

Genera `dashboard/index.html`: un tablero interactivo AUTOCONTENIDO (HTML + SVG + JS sin
dependencias externas ni CDN), con los datos de las campanas incrustados. Se abre con
doble clic en cualquier navegador, sin servidor, lo que facilita la revision del docente.

Filtros: perfil (EP2 antes / EP3 despues), conjunto (ajuste / validacion), escenario y
perturbacion. Pestanas: resumen, precision y consistencia, errores y privacidad,
latencia y recursos, trazas y hallazgos.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import BASE_DIR
from .metricas import leer_jsonl

OBS = BASE_DIR / "evidencias" / "observabilidad"
SALIDA = BASE_DIR / "dashboard" / "index.html"
CORRIDAS = {"ep2": "ep2", "ep3": "ep3", "ep2_validacion": "ep2_validacion", "ep3_validacion": "ep3_validacion"}


def _sesiones(d: Path) -> list[list]:
    """Filas compactas por sesion para los filtros: [esc, pert, form, falla, dur, cpu, estado, n_sesion]."""
    out = []
    for s in leer_jsonl(d / "trazas.jsonl"):
        if s["tipo"] != "sesion":
            continue
        a = s["attrs"]
        out.append([a.get("escenario"), a.get("perturbacion"), a.get("formulario"), a.get("falla"),
                    round(s["dur_ms"], 2), round(s["cpu_ms"], 2), a.get("estado_caso"), a.get("sesion")])
    return out


def _herramientas(d: Path) -> list[list]:
    out = []
    for s in leer_jsonl(d / "trazas.jsonl"):
        if s["tipo"] == "herramienta":
            a = s["attrs"]
            out.append([a.get("escenario"), a.get("perturbacion"), s["nombre"], round(s["dur_ms"], 3),
                        1 if s["estado"] == "error" else 0])
    return out


def recolectar() -> dict:
    datos = {"corridas": {}}
    for clave, carpeta in CORRIDAS.items():
        d = OBS / carpeta
        if not (d / "metricas.json").exists():
            continue
        m = json.loads((d / "metricas.json").read_text(encoding="utf-8"))
        m["precision"].pop("fallos", None)
        m["errores"].pop("manejo_fallas_detalle", None)
        a = json.loads((d / "analisis.json").read_text(encoding="utf-8")) if (d / "analisis.json").exists() else {}
        datos["corridas"][clave] = {"metricas": m, "analisis": a, "sesiones": _sesiones(d), "herramientas": _herramientas(d)}
    esc = OBS / "escalabilidad.json"
    datos["escalabilidad"] = json.loads(esc.read_text(encoding="utf-8")) if esc.exists() else {}
    return datos


def generar(salida: Path = SALIDA) -> Path:
    datos = recolectar()
    html = PLANTILLA.replace("/*__DATOS__*/", json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(html, encoding="utf-8")
    return salida


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Observabilidad · Agente CESFAM</title>
<style>
:root{
  color-scheme: light;
  --page:#f9f9f9; --surface-1:#ffffff; --text-primary:#191919; --text-secondary:#666666;
  --grid:#e7e7e7; --axis:#c2c2c2; --border:rgba(11,11,11,0.10);
  --s1:#257de0; --s2:#f47230; --s3:#00b894;
  --good:#0aac23; --warning:#fbb315; --serious:#f18a59; --critical:#dc3c3d; --good-text:#006c10;
  --seq-0:#f1f6fd; --seq-1:#cce3fd; --seq-2:#9dc8f7; --seq-3:#6aabf1; --seq-4:#338ced; --seq-5:#2370cd; --seq-6:#1757ac; --seq-7:#0e3d7e;
}
@media (prefers-color-scheme: dark){
  :root:where(:not([data-theme="light"])){
    color-scheme: dark;
    --page:#0b0b0b; --surface-1:#191919; --text-primary:#efefef; --text-secondary:#9c9c9c;
    --grid:#303030; --axis:#474747; --border:rgba(255,255,255,0.10);
    --s1:#338ced; --s2:#e76624; --s3:#00a888; --good-text:#53c556;
    --seq-0:#1c2633;
  }
}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--text-primary);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:20px 28px 8px}
h1{font-size:20px;margin:0 0 2px;font-weight:650}
.sub{color:var(--text-secondary);font-size:13px}
.filtros{display:flex;flex-wrap:wrap;gap:14px;align-items:end;padding:10px 28px 6px;position:sticky;top:0;background:var(--page);z-index:5;border-bottom:1px solid var(--border)}
.filtros label{display:flex;flex-direction:column;font-size:11px;color:var(--text-secondary);gap:3px;text-transform:uppercase;letter-spacing:.04em}
select{font:inherit;font-size:13px;padding:5px 8px;border-radius:6px;border:1px solid var(--border);background:var(--surface-1);color:var(--text-primary);min-width:150px}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:7px;overflow:hidden;background:var(--surface-1)}
.seg button{font:inherit;font-size:13px;border:0;background:transparent;color:var(--text-primary);padding:5px 12px;cursor:pointer}
.seg button[aria-pressed="true"]{background:var(--text-primary);color:var(--surface-1)}
nav{display:flex;gap:4px;padding:10px 28px 0;flex-wrap:wrap}
nav button{font:inherit;font-size:13px;border:0;background:transparent;color:var(--text-secondary);padding:8px 12px;border-bottom:2px solid transparent;cursor:pointer}
nav button[aria-selected="true"]{color:var(--text-primary);border-bottom-color:var(--text-primary);font-weight:600}
main{padding:14px 28px 40px}
.panel{display:none}.panel.activo{display:block}
.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:14px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:14px 16px;grid-column:span 6;min-width:0}
.card.w12{grid-column:span 12}.card.w4{grid-column:span 4}.card.w8{grid-column:span 8}
.card h3{margin:0;font-size:14px;font-weight:600}
.card .nota{color:var(--text-secondary);font-size:12px;margin:2px 0 8px}
.cab{display:flex;justify-content:space-between;align-items:start;gap:8px}
.tbtn{font:inherit;font-size:11px;border:1px solid var(--border);background:transparent;color:var(--text-secondary);border-radius:5px;padding:2px 7px;cursor:pointer}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:14px}
.kpi{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.kpi .t{font-size:12px;color:var(--text-secondary)}
.kpi .v{font-size:26px;font-weight:650;margin:2px 0}
.kpi .d{font-size:12px;color:var(--text-secondary)}
.kpi .d b{color:var(--good-text)}
.leyenda{display:flex;gap:14px;font-size:12px;color:var(--text-secondary);margin:4px 0}
.leyenda i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
svg text{fill:var(--text-secondary);font-size:11px;font-family:inherit}
svg .lbl{fill:var(--text-primary)}
table{border-collapse:collapse;width:100%;font-size:12px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--grid)}
th{color:var(--text-secondary);font-weight:600}
.tabla{display:none;margin-top:8px;max-height:260px;overflow:auto}
.tabla.ver{display:block}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--border);box-shadow:0 4px 14px rgba(0,0,0,.12);border-radius:7px;padding:7px 9px;font-size:12px;display:none;z-index:20;max-width:320px}
.badge{display:inline-flex;align-items:center;gap:5px;font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;border:1px solid var(--border)}
.badge i{width:8px;height:8px;border-radius:50%}
.hall td{vertical-align:top}.hall td:nth-child(2){min-width:170px}.hall td:nth-child(4){min-width:150px}
.wf-row{font-size:12px}
@media (max-width:1100px){.card,.card.w4,.card.w8{grid-column:span 12}.kpis{grid-template-columns:repeat(3,1fr)}}
</style>
</head>
<body>
<header>
  <h1>Observabilidad del agente de gestión de casos CESFAM</h1>
  <div class="sub">ISY0101 · Evaluación Parcial N°3 · Oscar Díaz Ulloa · campaña de 44 réplicas × 7 escenarios (440 sesiones) por corrida · datos de <code>evidencias/observabilidad/</code></div>
</header>
<div class="filtros" role="group" aria-label="Filtros">
  <label>Versión del agente<span class="seg" id="f-perfil"><button data-v="ep2">EP2 · antes</button><button data-v="ep3" aria-pressed="true">EP3 · después</button></span></label>
  <label>Conjunto de prueba<span class="seg" id="f-conj"><button data-v="" aria-pressed="true">Ajuste</button><button data-v="_validacion">Validación (no visto)</button></span></label>
  <label>Escenario<select id="f-esc"><option value="">Todos</option></select></label>
  <label>Perturbación de la entrada<select id="f-pert"><option value="">Todas</option></select></label>
</div>
<nav role="tablist">
  <button role="tab" data-p="resumen" aria-selected="true">Resumen</button>
  <button role="tab" data-p="precision">Precisión y consistencia</button>
  <button role="tab" data-p="errores">Errores y privacidad</button>
  <button role="tab" data-p="latencia">Latencia y recursos</button>
  <button role="tab" data-p="trazas">Trazas y hallazgos</button>
</nav>
<main>
<section class="panel activo" id="p-resumen">
  <div class="kpis" id="kpis"></div>
  <div class="grid" style="margin-top:14px">
    <div class="card w8"><div class="cab"><div><h3>Antes y después de las correcciones</h3><div class="nota">Mismas entradas, mismo conjunto de prueba; % sobre los casos de cada métrica (mayor es mejor)</div></div><button class="tbtn" data-t="c-antes">Tabla</button></div><div class="leyenda" id="ley-antes"></div><div id="c-antes"></div></div>
    <div class="card w4"><div class="cab"><div><h3>Hallazgos del análisis de registros</h3><div class="nota">Versión y conjunto seleccionados</div></div></div><div id="c-hall-mini"></div></div>
  </div>
</section>
<section class="panel" id="p-precision">
  <div class="grid">
    <div class="card"><div class="cab"><div><h3>Exactitud por perturbación y formulario</h3><div class="nota">% de casos cuyo resultado coincide con la referencia validada</div></div><button class="tbtn" data-t="c-heat">Tabla</button></div><div id="c-heat"></div></div>
    <div class="card"><div class="cab"><div><h3>Exactitud por perturbación: EP2 vs EP3</h3><div class="nota">Conjunto seleccionado</div></div><button class="tbtn" data-t="c-pert">Tabla</button></div><div class="leyenda ley2"></div><div id="c-pert"></div></div>
    <div class="card"><div class="cab"><div><h3>Precisión por componente de la decisión</h3><div class="nota">Tipo de caso, estados por sesión, prioridad, plazo y eventos</div></div><button class="tbtn" data-t="c-comp">Tabla</button></div><div class="leyenda ley2"></div><div id="c-comp"></div></div>
    <div class="card"><div class="cab"><div><h3>Consistencia entre variantes de un mismo caso</h3><div class="nota">Acuerdo con la decisión más frecuente del grupo (escenario × formulario)</div></div><button class="tbtn" data-t="c-cons">Tabla</button></div><div class="leyenda ley2"></div><div id="c-cons"></div></div>
    <div class="card w12"><div class="cab"><div><h3>Conocimiento (RAG de la EP1) con preguntas perturbadas</h3><div class="nota">Set dorado de 22 preguntas: recall@4, cobertura del dato clave, precisión de citas y abstención en preguntas trampa</div></div></div><div id="c-rag"></div></div>
  </div>
</section>
<section class="panel" id="p-errores">
  <div class="grid">
    <div class="card"><div class="cab"><div><h3>Manejo de fallas inyectadas</h3><div class="nota">Transitoria: mismo resultado tras reintentar · Persistente: escala y no declara éxito</div></div><button class="tbtn" data-t="c-fallas">Tabla</button></div><div class="leyenda ley2"></div><div id="c-fallas"></div></div>
    <div class="card"><div class="cab"><div><h3>Llamadas con error por herramienta</h3><div class="nota">Errores de infraestructura inyectados; filtrable por escenario y perturbación</div></div><button class="tbtn" data-t="c-errtool">Tabla</button></div><div id="c-errtool"></div></div>
    <div class="card"><div class="cab"><div><h3>Casos con fuga de datos personales</h3><div class="nota">PII sembrada encontrada en estado, documentos o memoria (menor es mejor)</div></div><button class="tbtn" data-t="c-pii">Tabla</button></div><div class="leyenda ley2"></div><div id="c-pii"></div></div>
    <div class="card"><div class="cab"><div><h3>Registros por nivel</h3><div class="nota">Logs estructurados en eventos.jsonl</div></div><button class="tbtn" data-t="c-logs">Tabla</button></div><div class="leyenda ley2"></div><div id="c-logs"></div></div>
  </div>
</section>
<section class="panel" id="p-latencia">
  <div class="kpis" id="kpis-lat"></div>
  <div class="grid" style="margin-top:14px">
    <div class="card"><div class="cab"><div><h3>Distribución de la latencia por sesión</h3><div class="nota">Escala logarítmica de tiempo; filtrable por escenario y perturbación</div></div><button class="tbtn" data-t="c-hist">Tabla</button></div><div id="c-hist"></div></div>
    <div class="card"><div class="cab"><div><h3>Latencia por herramienta (p50 y p95)</h3><div class="nota">Milisegundos por invocación</div></div><button class="tbtn" data-t="c-ltool">Tabla</button></div><div class="leyenda" id="ley-ltool"></div><div id="c-ltool"></div></div>
    <div class="card"><div class="cab"><div><h3>Escalabilidad de la memoria de largo plazo</h3><div class="nota">Mediana de una búsqueda (ms) según casos guardados · ejes logarítmicos</div></div><button class="tbtn" data-t="c-esc">Tabla</button></div><div class="leyenda ley2"></div><div id="c-esc"></div></div>
    <div class="card"><div class="cab"><div><h3>Costo de observar</h3><div class="nota">13 sesiones con el mismo agente; solo cambia el exportador de trazas</div></div><button class="tbtn" data-t="c-oh">Tabla</button></div><div id="c-oh"></div></div>
  </div>
</section>
<section class="panel" id="p-trazas">
  <div class="grid">
    <div class="card w12"><div class="cab"><div><h3>Cascada de una traza</h3><div class="nota">Sesión &gt; nodos del grafo &gt; herramientas · <select id="f-traza"></select></div></div></div><div id="c-wf"></div></div>
    <div class="card w12"><h3>Hallazgos detectados automáticamente</h3><div class="nota">src/observabilidad/analisis.py sobre trazas.jsonl, eventos.jsonl y resultados.jsonl</div><div id="c-hall"></div></div>
  </div>
</section>
</main>
<div id="tip" role="tooltip"></div>
<script>
const D = /*__DATOS__*/;
const $ = s => document.querySelector(s);
const st = {perfil:"ep3", conj:"", esc:"", pert:""};
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const NOMBRE = {ep2:"EP2 · antes", ep3:"EP3 · después"};
const PERTS = ["original","parafrasis","typos","informal","mayusculas","pii_extra","largo"];
const PERT_LBL = {original:"original",parafrasis:"paráfrasis",typos:"typos",informal:"informal",mayusculas:"MAYÚSCULAS",pii_extra:"con PII",largo:"relato largo"};
const run = p => D.corridas[(p||st.perfil)+st.conj];
const pctf = x => x==null?"–":(x*100).toFixed(x===1||x===0?0:1)+"%";
const NS="http://www.w3.org/2000/svg";
function el(t,a={},p){const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e}
function txt(p,x,y,s,a={}){const t=el("text",{x,y,...a},p);t.textContent=s;return t}
const tip=$("#tip");
function hover(node,html){node.addEventListener("pointermove",e=>{tip.innerHTML=html;tip.style.display="block";const w=tip.offsetWidth;tip.style.left=Math.min(e.clientX+14,innerWidth-w-8)+"px";tip.style.top=(e.clientY+14)+"px"});node.addEventListener("pointerleave",()=>tip.style.display="none")}
function tabla(id,cab,filas){let c=$("#"+id),t=c.parentElement.querySelector(".tabla");if(!t){t=document.createElement("div");t.className="tabla";c.after(t)}
  t.innerHTML="<table><thead><tr>"+cab.map(h=>"<th>"+h+"</th>").join("")+"</tr></thead><tbody>"+filas.map(r=>"<tr>"+r.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+"</tbody></table>"}
document.addEventListener("click",e=>{const b=e.target.closest(".tbtn");if(b){const t=$("#"+b.dataset.t).parentElement.querySelector(".tabla");if(t)t.classList.toggle("ver")}});
function leyenda(sel,items){document.querySelectorAll(sel).forEach(n=>n.innerHTML=items.map(([c,l])=>`<span><i style="background:${c}"></i>${l}</span>`).join(""))}
function rr(p,x,y,w,h,r,fill){ // barra con extremo de datos redondeado (4px) anclada a la base
  r=Math.min(r,w/2,h); if(h<=0) return el("rect",{x,y,width:w,height:0},p);
  return el("path",{d:`M${x},${y+h}V${y+r}Q${x},${y} ${x+r},${y}H${x+w-r}Q${x+w},${y} ${x+w},${y+r}V${y+h}Z`,fill},p)}
function rrH(p,x,y,w,h,r,fill){r=Math.min(r,h/2,w);if(w<=0)return el("rect",{x,y,width:0,height:h},p);
  return el("path",{d:`M${x},${y}H${x+w-r}Q${x+w},${y} ${x+w},${y+r}V${y+h-r}Q${x+w},${y+h} ${x+w-r},${y+h}H${x}Z`,fill},p)}

/* barras agrupadas verticales */
function barras(id,cats,series,{max=1,fmt=pctf,alto=230,unidad=""}={}){
  const c=$("#"+id);c.innerHTML="";const W=c.clientWidth||520,H=alto,m={l:42,r:8,t:16,b:44};
  const s=el("svg",{width:W,height:H,role:"img"},c);const iw=W-m.l-m.r,ih=H-m.t-m.b;
  const y=v=>m.t+ih-(v/max)*ih;
  for(let i=0;i<=4;i++){const v=max*i/4,yy=y(v);el("line",{x1:m.l,x2:W-m.r,y1:yy,y2:yy,stroke:i?css("--grid"):css("--axis")},s);txt(s,m.l-6,yy+4,fmt(v),{"text-anchor":"end"})}
  const gw=iw/cats.length,bw=Math.min(28,(gw-12)/series.length-2);
  cats.forEach((cat,i)=>{const gx=m.l+i*gw+(gw-(bw+2)*series.length+2)/2;
    series.forEach((se,j)=>{const v=se.values[i];if(v==null)return;const x=gx+j*(bw+2);const b=rr(s,x,y(v),bw,m.t+ih-y(v),4,se.color);
      const hit=el("rect",{x:x-1,y:m.t,width:bw+2,height:ih,fill:"transparent"},s);
      hover(hit,`<b>${cat}</b><br>`+series.map(z=>`<span style="color:${z.color}">■</span> ${z.name}: <b>${fmt(z.values[i])}${unidad}</b>`).join("<br>"))});
    const t=txt(s,m.l+i*gw+gw/2,H-m.b+14,cat,{"text-anchor":"middle"});});
  tabla(id,["Categoría",...series.map(z=>z.name)],cats.map((c,i)=>[c,...series.map(z=>fmt(z.values[i])+unidad)]));
}
/* barras horizontales (una o dos series) */
function barrasH(id,cats,series,{max,fmt=v=>v,unidad=""}={}){
  const c=$("#"+id);c.innerHTML="";const W=c.clientWidth||520,fila=series.length*12+12,m={l:150,r:56,t:6,b:6},H=m.t+m.b+fila*cats.length;
  const s=el("svg",{width:W,height:H,role:"img"},c);const iw=W-m.l-m.r;max=max||Math.max(1e-9,...series.flatMap(z=>z.values.filter(v=>v!=null)));
  cats.forEach((cat,i)=>{const y0=m.t+i*fila;txt(s,m.l-8,y0+fila/2+4,cat,{"text-anchor":"end",class:"lbl"});
    series.forEach((se,j)=>{const v=se.values[i]||0;const y=y0+6+j*12;rrH(s,m.l,y,Math.max(v/max*iw,v>0?2:0),10,4,se.color);
      txt(s,m.l+v/max*iw+5,y+9,fmt(v)+unidad)});
    const hit=el("rect",{x:0,y:y0,width:W,height:fila,fill:"transparent"},s);
    hover(hit,`<b>${cat}</b><br>`+series.map(z=>`<span style="color:${z.color}">■</span> ${z.name}: <b>${fmt(z.values[i]||0)}${unidad}</b>`).join("<br>"))});
  el("line",{x1:m.l,x2:m.l,y1:m.t,y2:H-m.b,stroke:css("--axis")},s);
  tabla(id,["",...series.map(z=>z.name)],cats.map((c,i)=>[c,...series.map(z=>fmt(z.values[i]||0)+unidad)]));
}
/* mapa de calor secuencial (un tono) */
function heat(id,filas,cols,valor){
  const c=$("#"+id);c.innerHTML="";const W=c.clientWidth||520,m={l:110,t:26,r:8,b:4},ch=30,H=m.t+m.b+ch*filas.length;
  const s=el("svg",{width:W,height:H,role:"img"},c);const cw=(W-m.l-m.r)/cols.length;
  const rampa=["--seq-1","--seq-2","--seq-3","--seq-4","--seq-5","--seq-6","--seq-7"].map(css);
  cols.forEach((co,j)=>txt(s,m.l+j*cw+cw/2,m.t-9,co.lbl,{"text-anchor":"middle"}));
  const out=[];
  filas.forEach((f,i)=>{txt(s,m.l-8,m.t+i*ch+ch/2+4,f.lbl,{"text-anchor":"end",class:"lbl"});
    cols.forEach((co,j)=>{const v=valor(f.k,co.k);const k=v==null?-1:Math.round((v-0.5)/0.5*6);const fill=v==null?css("--grid"):rampa[Math.max(0,Math.min(6,k))];
      const r=el("rect",{x:m.l+j*cw+1,y:m.t+i*ch+1,width:cw-2,height:ch-2,rx:4,fill},s);
      const t=txt(s,m.l+j*cw+cw/2,m.t+i*ch+ch/2+4,pctf(v),{"text-anchor":"middle"});t.style.fill=(k>=3)?"#ffffff":css("--text-primary");
      hover(r,`<b>${f.lbl} · ${co.lbl}</b><br>exactitud: <b>${pctf(v)}</b>`);out.push([f.lbl,co.lbl,pctf(v)])})});
  tabla(id,["Perturbación","Formulario","Exactitud"],out);
}
/* histograma de latencia (bins log) */
function hist(id,vals,color){
  const c=$("#"+id);c.innerHTML="";const W=c.clientWidth||520,H=230,m={l:40,r:8,t:12,b:40};
  const s=el("svg",{width:W,height:H,role:"img"},c);if(!vals.length){txt(s,W/2,H/2,"sin datos para el filtro",{"text-anchor":"middle"});return}
  const edges=[];for(let e=Math.log10(5);e<=Math.log10(5000)+1e-9;e+=0.125)edges.push(10**e);
  const cnt=new Array(edges.length-1).fill(0);vals.forEach(v=>{let i=edges.findIndex((e,k)=>k<edges.length-1&&v>=e&&v<edges[k+1]);if(i<0)i=v<edges[0]?0:cnt.length-1;cnt[i]++});
  const max=Math.max(...cnt),iw=W-m.l-m.r,ih=H-m.t-m.b,bw=iw/cnt.length;
  for(let i=0;i<=4;i++){const v=Math.ceil(max*i/4),y=m.t+ih-v/max*ih;el("line",{x1:m.l,x2:W-m.r,y1:y,y2:y,stroke:i?css("--grid"):css("--axis")},s);txt(s,m.l-6,y+4,v,{"text-anchor":"end"})}
  cnt.forEach((n,i)=>{const h=n/max*ih;rr(s,m.l+i*bw+1,m.t+ih-h,bw-2,h,3,color);const hit=el("rect",{x:m.l+i*bw,y:m.t,width:bw,height:ih,fill:"transparent"},s);
    hover(hit,`<b>${edges[i].toFixed(0)}–${edges[i+1].toFixed(0)} ms</b><br>${n} sesiones`)});
  [10,30,100,300,1000,3000].forEach(t=>{const x=m.l+(Math.log10(t)-Math.log10(5))/(Math.log10(5000)-Math.log10(5))*iw;txt(s,x,H-m.b+14,t>=1000?(t/1000)+" s":t+" ms",{"text-anchor":"middle"})});
  txt(s,m.l+iw/2,H-6,"latencia de la sesión",{"text-anchor":"middle"});
  const sv=[...vals].sort((a,b)=>a-b),q=p=>sv[Math.min(sv.length-1,Math.floor(p*(sv.length-1)))];
  tabla(id,["n","p50 (ms)","p95 (ms)","p99 (ms)","máx (ms)"],[[vals.length,q(.5).toFixed(1),q(.95).toFixed(1),q(.99).toFixed(1),sv[sv.length-1].toFixed(1)]]);
}
/* lineas log-log */
function lineas(id,xs,series){
  const c=$("#"+id);c.innerHTML="";const W=c.clientWidth||520,H=230,m={l:48,r:70,t:14,b:36};
  const s=el("svg",{width:W,height:H,role:"img"},c);const iw=W-m.l-m.r,ih=H-m.t-m.b;
  const all=series.flatMap(z=>z.values),lo=Math.log10(Math.min(...all)*0.8),hi=Math.log10(Math.max(...all)*1.2);
  const X=i=>m.l+(Math.log10(xs[i])-Math.log10(xs[0]))/(Math.log10(xs[xs.length-1])-Math.log10(xs[0]))*iw,Y=v=>m.t+ih-(Math.log10(v)-lo)/(hi-lo)*ih;
  [0.5,1,5,10,50,100,500].filter(v=>Math.log10(v)>=lo&&Math.log10(v)<=hi).forEach(v=>{el("line",{x1:m.l,x2:m.l+iw,y1:Y(v),y2:Y(v),stroke:css("--grid")},s);txt(s,m.l-6,Y(v)+4,v+" ms",{"text-anchor":"end"})});
  xs.forEach((x,i)=>txt(s,X(i),H-m.b+16,x.toLocaleString("es-CL"),{"text-anchor":"middle"}));
  txt(s,m.l+iw/2,H-4,"casos en memoria",{"text-anchor":"middle"});
  series.forEach(z=>{el("path",{d:z.values.map((v,i)=>(i?"L":"M")+X(i)+","+Y(v)).join(""),fill:"none",stroke:z.color,"stroke-width":2},s);
    z.values.forEach((v,i)=>{const d=el("circle",{cx:X(i),cy:Y(v),r:4.5,fill:z.color,stroke:css("--surface-1"),"stroke-width":2},s)});
    const lv=z.values[z.values.length-1];txt(s,X(xs.length-1)+8,Y(lv)+4,z.name.split(" ·")[0],{class:"lbl"})});
  xs.forEach((x,i)=>{const hit=el("rect",{x:X(i)-18,y:m.t,width:36,height:ih,fill:"transparent"},s);hover(hit,`<b>${x.toLocaleString("es-CL")} casos</b><br>`+series.map(z=>`<span style="color:${z.color}">■</span> ${z.name}: <b>${z.values[i]} ms</b>`).join("<br>"))});
  tabla(id,["Casos",...series.map(z=>z.name)],xs.map((x,i)=>[x,...series.map(z=>z.values[i]+" ms")]));
}
const SEV={alta:["--critical","Alta"],media:["--warning","Media"],ok:["--good","Resuelto"],info:["--s1","Info"]};
const badge=s=>{const [c,l]=SEV[s]||SEV.info;return `<span class="badge"><i style="background:${css(c)}"></i>${l}</span>`};

function filtrarSes(r){return r.sesiones.filter(x=>(!st.esc||x[0]===st.esc)&&(!st.pert||x[1]===st.pert))}
function render(){
  const A=D.corridas["ep2"+st.conj],B=D.corridas["ep3"+st.conj],R=run();const ma=A.metricas,mb=B.metricas,m=R.metricas;
  const C2=css("--s2"),C1=css("--s1");leyenda(".ley2",[[C2,NOMBRE.ep2],[C1,NOMBRE.ep3]]);leyenda("#ley-antes",[[C2,NOMBRE.ep2],[C1,NOMBRE.ep3]]);
  // KPIs
  const pii=x=>x.errores.pii.casos_con_fuga/x.errores.pii.casos_con_pii_sembrada;
  const k=[["Exactitud de la decisión",pctf(m.precision.exactitud_global),`EP2 ${pctf(ma.precision.exactitud_global)} → EP3 <b>${pctf(mb.precision.exactitud_global)}</b>`],
    ["Consistencia entre variantes",pctf(m.consistencia.acuerdo_entre_variantes),`repetibilidad ${pctf(m.consistencia.repetibilidad)}`],
    ["Fallas persistentes bien manejadas",pctf(m.errores.manejo_fallas.persistente),`EP2 ${pctf(ma.errores.manejo_fallas.persistente)} → EP3 <b>${pctf(mb.errores.manejo_fallas.persistente)}</b>`],
    ["Casos con fuga de PII",pctf(pii(m)),`${m.errores.pii.casos_con_fuga} de ${m.errores.pii.casos_con_pii_sembrada} · en trazas: ${m.errores.pii.pii_en_trazas}`],
    ["Latencia p95 por sesión",m.latencia.sesion.p95.toFixed(0)+" ms",`p50 ${m.latencia.sesion.p50.toFixed(0)} ms · máx ${m.latencia.sesion.max.toFixed(0)} ms`],
    ["Primera sesión (arranque)",(m.latencia.arranque_en_frio_ms/1000).toFixed(2)+" s",`EP2 ${(ma.latencia.arranque_en_frio_ms/1000).toFixed(2)} s → EP3 <b>${(mb.latencia.arranque_en_frio_ms/1000).toFixed(2)} s</b>`]];
  $("#kpis").innerHTML=k.map(([t,v,d])=>`<div class="kpi"><div class="t">${t}</div><div class="v">${v}</div><div class="d">${d}</div></div>`).join("");
  const met=[["Exactitud",x=>x.precision.exactitud_global],["Consistencia",x=>x.consistencia.acuerdo_entre_variantes],
    ["Falla transitoria",x=>x.errores.manejo_fallas.transitoria],["Falla persistente",x=>x.errores.manejo_fallas.persistente],
    ["Casos sin fuga PII",x=>1-pii(x)],["Abstención RAG (con PII)",x=>{const v=x.rag_variabilidad.pii_extra.abstencion_correcta.split("/");return v[0]/v[1]}]];
  barras("c-antes",met.map(z=>z[0]),[{name:NOMBRE.ep2,color:C2,values:met.map(z=>z[1](ma))},{name:NOMBRE.ep3,color:C1,values:met.map(z=>z[1](mb))}]);
  const hs=(R.analisis.hallazgos||[]);
  $("#c-hall-mini").innerHTML="<table class='hall'><tbody>"+hs.map(h=>`<tr><td>${h.id}</td><td>${h.titulo}<br><span class="sub">${h.valor}</span></td><td>${badge(h.severidad)}</td></tr>`).join("")+"</tbody></table>";
  // precision
  heat("c-heat",PERTS.map(p=>({k:p,lbl:PERT_LBL[p]})),[{k:"con",lbl:"con formulario"},{k:"sin",lbl:"sin formulario"}],(p,f)=>m.precision.matriz_pert_form[p+"|"+f]);
  barras("c-pert",PERTS.map(p=>PERT_LBL[p]),[{name:NOMBRE.ep2,color:C2,values:PERTS.map(p=>ma.precision.por_perturbacion[p])},{name:NOMBRE.ep3,color:C1,values:PERTS.map(p=>mb.precision.por_perturbacion[p])}]);
  const comps=["tipo","estados","prioridad","plazo","eventos"];
  barras("c-comp",comps,[{name:NOMBRE.ep2,color:C2,values:comps.map(p=>ma.precision.por_componente[p])},{name:NOMBRE.ep3,color:C1,values:comps.map(p=>mb.precision.por_componente[p])}]);
  const grupos=Object.keys(mb.consistencia.acuerdo_por_grupo);
  barras("c-cons",grupos.map(g=>g.replace("|con"," c/f").replace("|sin"," s/f")),[{name:NOMBRE.ep2,color:C2,values:grupos.map(g=>ma.consistencia.acuerdo_por_grupo[g])},{name:NOMBRE.ep3,color:C1,values:grupos.map(g=>mb.consistencia.acuerdo_por_grupo[g])}]);
  const rg=m.rag_variabilidad;$("#c-rag").innerHTML="<table><thead><tr><th>Pregunta</th><th>Recall@4</th><th>Cobertura dato clave</th><th>Precisión de citas</th><th>Abstención correcta</th><th>Latencia media</th></tr></thead><tbody>"+
    Object.entries(rg).map(([p,v])=>`<tr><td>${PERT_LBL[p]||p}</td><td>${pctf(v["recall@4"])}</td><td>${pctf(v.cobertura_dato_clave)}</td><td>${pctf(v.precision_citas)}</td><td>${v.abstencion_correcta}</td><td>${v.latencia_media_ms} ms</td></tr>`).join("")+"</tbody></table>";
  // errores
  const ft=["transitoria","persistente"];
  barras("c-fallas",["falla transitoria","falla persistente"],[{name:NOMBRE.ep2,color:C2,values:ft.map(f=>ma.errores.manejo_fallas[f])},{name:NOMBRE.ep3,color:C1,values:ft.map(f=>mb.errores.manejo_fallas[f])}]);
  const ht=R.herramientas.filter(x=>(!st.esc||x[0]===st.esc)&&(!st.pert||x[1]===st.pert));const agg={};ht.forEach(x=>{agg[x[2]]=agg[x[2]]||[0,0];agg[x[2]][0]++;agg[x[2]][1]+=x[4]});
  const tn=Object.keys(agg).sort((a,b)=>agg[b][1]-agg[a][1]);
  barrasH("c-errtool",tn,[{name:"llamadas con error",color:C1,values:tn.map(t=>agg[t][1])}],{fmt:v=>v});
  barras("c-pii",PERTS.map(p=>PERT_LBL[p]),[{name:NOMBRE.ep2,color:C2,values:PERTS.map(p=>{const v=(ma.errores.pii.por_perturbacion[p]||"0/1").split("/");return v[0]/v[1]})},{name:NOMBRE.ep3,color:C1,values:PERTS.map(p=>{const v=(mb.errores.pii.por_perturbacion[p]||"0/1").split("/");return v[0]/v[1]})}]);
  const nv=["INFO","WARN","ERROR"];const mx=Math.max(...nv.map(n=>Math.max(ma.errores.logs_por_nivel[n]||0,mb.errores.logs_por_nivel[n]||0)));
  barras("c-logs",nv,[{name:NOMBRE.ep2,color:C2,values:nv.map(n=>ma.errores.logs_por_nivel[n]||0)},{name:NOMBRE.ep3,color:C1,values:nv.map(n=>mb.errores.logs_por_nivel[n]||0)}],{max:Math.ceil(mx/100)*100||1,fmt:v=>Math.round(v)});
  // latencia
  const ses=filtrarSes(R).map(x=>x[4]);const sv=[...ses].sort((a,b)=>a-b),q=p=>sv.length?sv[Math.floor(p*(sv.length-1))]:0;
  const rec=m.recursos;
  $("#kpis-lat").innerHTML=[["Sesiones en el filtro",ses.length,""],["Latencia p50",q(.5).toFixed(1)+" ms",""],["Latencia p95",q(.95).toFixed(1)+" ms",""],
    ["CPU por sesión (p50)",rec.cpu_ms_sesion.p50.toFixed(1)+" ms",`CPU/reloj ${pctf(rec.cpu_sobre_reloj)}`],["Pico de memoria (p50)",(rec.mem_pico_kb_sesion.p50/1024).toFixed(2)+" MB",`RSS ${rec.rss_mb.p50.toFixed(0)} MB`],
    ["Estado persistido",(rec.estado_bytes_por_n_sesion["1"].media/1024).toFixed(1)+" KB",`3ª sesión: ${(rec.estado_bytes_por_n_sesion["3"].media/1024).toFixed(1)} KB`]].map(([t,v,d])=>`<div class="kpi"><div class="t">${t}</div><div class="v">${v}</div><div class="d">${d}</div></div>`).join("");
  hist("c-hist",ses,st.perfil==="ep2"?C2:C1);
  const tools=Object.keys(m.latencia.por_herramienta).sort((a,b)=>m.latencia.por_herramienta[b].p95-m.latencia.por_herramienta[a].p95);
  leyenda("#ley-ltool",[[css("--s3"),"p50"],[st.perfil==="ep2"?C2:C1,"p95"]]);
  barrasH("c-ltool",tools,[{name:"p50",color:css("--s3"),values:tools.map(t=>m.latencia.por_herramienta[t].p50)},{name:"p95",color:st.perfil==="ep2"?C2:C1,values:tools.map(t=>m.latencia.por_herramienta[t].p95)}],{fmt:v=>v.toFixed(2),unidad:" ms"});
  const E=D.escalabilidad.memoria_vs_tamano||{};const xs=Object.keys(E).map(Number);
  if(xs.length)lineas("c-esc",xs,[{name:"EP2 · fila a fila",color:C2,values:xs.map(x=>E[x].ep2.p50_ms)},{name:"EP3 · vectorizada",color:C1,values:xs.map(x=>E[x].ep3.p50_ms)}]);
  const O=D.escalabilidad.sobrecosto_observabilidad;
  if(O){const cats=["sin trazas","EP2: línea + memoria","línea sin memoria","EP3: lotes + muestreo"];
    barrasH("c-oh",cats,[{name:"tiempo total",color:C1,values:[O.sin_trazas_ms,O.ep2_linea_a_linea_con_tracemalloc_ms,O.linea_a_linea_sin_tracemalloc_ms,O.ep3_lotes_tracemalloc_muestreado_ms]}],{fmt:v=>v.toFixed(0),unidad:" ms"});}
  // trazas
  const ej=R.analisis.trazas_ejemplo||{};const selT=$("#f-traza");const prev=selT.value;
  const NOMT={referencia_E1:"Referencia E1 (reclamo GES)",falla_persistente_E3:"Falla persistente en E3",F1:"F1 · ejemplo de falla persistente",F3:"F3 · sesión atípica (más lenta)"};
  selT.innerHTML=Object.keys(ej).map(k=>`<option value="${k}">${NOMT[k]||k}</option>`).join("");if(ej[prev])selT.value=prev;
  cascada(ej[selT.value]||[]);
  $("#c-hall").innerHTML="<table class='hall'><thead><tr><th>Id</th><th>Hallazgo</th><th>Severidad</th><th>Valor</th><th>Detalle</th></tr></thead><tbody>"+hs.map(h=>`<tr><td>${h.id}</td><td>${h.titulo}</td><td>${badge(h.severidad)}</td><td>${h.valor}</td><td style="max-width:520px;word-break:break-word"><code style="font-size:11px">${JSON.stringify(h.detalle).slice(0,300).replace(/</g,"&lt;")}</code></td></tr>`).join("")+"</tbody></table>";
}
function cascada(sp){
  const c=$("#c-wf");c.innerHTML="";if(!sp.length){c.textContent="Sin traza de ejemplo";return}
  const W=c.clientWidth||1000,fila=18,m={l:300,r:70,t:20,b:8},H=m.t+m.b+fila*sp.length;const s=el("svg",{width:W,height:H,role:"img"},c);
  const fin=Math.max(...sp.map(x=>x.inicio_ms+x.dur_ms)),iw=W-m.l-m.r,X=v=>m.l+v/fin*iw;
  for(let i=0;i<=5;i++){const v=fin*i/5;el("line",{x1:X(v),x2:X(v),y1:m.t-4,y2:H-m.b,stroke:css("--grid")},s);txt(s,X(v),m.t-8,v.toFixed(0)+" ms",{"text-anchor":"middle"})}
  const color={sesion:css("--text-secondary"),nodo:css("--s1"),herramienta:css("--s3"),arranque:css("--s2")};
  sp.forEach((x,i)=>{const y=m.t+i*fila;const nombre=(x.attrs.paso?x.attrs.paso+" ":"")+x.nombre+(x.attrs.intento>1?" (intento "+x.attrs.intento+")":"");
    const t=txt(s,8+x.prof*14,y+12,nombre,{class:"lbl"});if(x.estado==="error"){t.style.fill=css("--critical")}
    const fill=x.estado==="error"?css("--critical"):color[x.tipo]||css("--s1");
    el("rect",{x:X(x.inicio_ms),y:y+3,width:Math.max(2,X(x.inicio_ms+x.dur_ms)-X(x.inicio_ms)),height:fila-6,rx:3,fill},s);
    txt(s,Math.min(X(x.inicio_ms+x.dur_ms)+4,W-m.r+4),y+12,x.dur_ms.toFixed(2)+" ms");
    const hit=el("rect",{x:0,y,width:W,height:fila,fill:"transparent"},s);
    hover(hit,`<b>${nombre}</b> · ${x.tipo}<br>inicio +${x.inicio_ms} ms · duración ${x.dur_ms} ms<br>estado: ${x.estado==="error"?"⚠ error":"ok"}${x.error?"<br>"+x.error:""}${Object.keys(x.attrs).length?"<br><code>"+JSON.stringify(x.attrs)+"</code>":""}`)});
  tabla("c-wf",["Span","Tipo","Inicio (ms)","Duración (ms)","Estado"],sp.map(x=>["&nbsp;".repeat(x.prof*3)+x.nombre,x.tipo,x.inicio_ms,x.dur_ms,x.estado]));
}
// filtros
function seg(id,clave){$(id).addEventListener("click",e=>{const b=e.target.closest("button");if(!b)return;$(id).querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",x===b));st[clave]=b.dataset.v;render()})}
seg("#f-perfil","perfil");seg("#f-conj","conj");
["E1","E2","E3","E4","E5","E6","E7"].forEach(e=>$("#f-esc").add(new Option(e,e)));PERTS.forEach(p=>$("#f-pert").add(new Option(PERT_LBL[p],p)));
$("#f-esc").onchange=e=>{st.esc=e.target.value;render()};$("#f-pert").onchange=e=>{st.pert=e.target.value;render()};
$("#f-traza").onchange=()=>render();
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{document.querySelectorAll("nav button").forEach(x=>x.setAttribute("aria-selected",x===b));document.querySelectorAll(".panel").forEach(p=>p.classList.toggle("activo",p.id==="p-"+b.dataset.p));render()});
const pq=new URLSearchParams(location.search);if(pq.get("tab")){const b=document.querySelector(`nav button[data-p="${pq.get("tab")}"]`);if(b)b.click()}
if(pq.get("perfil")){const b=document.querySelector(`#f-perfil button[data-v="${pq.get("perfil")}"]`);if(b)b.click()}
if(pq.get("traza")){render();$("#f-traza").value=pq.get("traza")}
addEventListener("resize",()=>render());render();
</script>
</body>
</html>
"""
