/**
 * Encuesta de Productos — lógica de la interfaz.
 *
 * Reglas de seguridad que aplica este módulo:
 *  - nunca se inserta contenido del servidor con innerHTML: solo textContent
 *    y createElement, de modo que un dato hostil no puede ejecutar código;
 *  - el detalle crudo del backend no se muestra: los errores que ve la
 *    persona son genéricos; el único texto ajeno al cliente que puede
 *    aparecer es el mensaje de validación 422, que la Lambda construye;
 *  - el token vive en sessionStorage y se borra al cerrar la pestaña.
 */

import {
  API_BASE,
  COMENTARIO_MAX,
  LIMITE_VOTOS,
  PUNTAJE_MAX,
  PUNTAJE_MIN,
  PRODUCTO_MAX,
  PRODUCTO_MIN,
  PRODUCTOS_EJEMPLO,
} from "./config.js";

import {
  ApiError,
  TIPO_ERROR,
  apiConfigurada,
  crearVoto,
  obtenerCatalogo,
  obtenerResultados,
  obtenerSalud,
  obtenerVotos,
  sondear,
} from "./api.js";

/* ------------------------------------------------------------------ */
/* Utilidades                                                          */
/* ------------------------------------------------------------------ */

const $ = (id) => document.getElementById(id);

function crear(etiqueta, clase, texto) {
  const nodo = document.createElement(etiqueta);
  if (clase) nodo.className = clase;
  if (texto !== undefined && texto !== null) nodo.textContent = String(texto);
  return nodo;
}

function vaciar(nodo) {
  if (nodo) nodo.replaceChildren();
}

const fmtDecimal = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const fmtEntero = new Intl.NumberFormat("es-CO");
const fmtHora = new Intl.DateTimeFormat("es-CO", {
  hour: "2-digit",
  minute: "2-digit",
});
const fmtFecha = new Intl.DateTimeFormat("es-CO", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});
const relativoFmt = new Intl.RelativeTimeFormat("es", { numeric: "auto" });

/** Significado de cada puntaje, en el mismo orden que la escala. */
const RUBRO = {
  1: "No aporta nada",
  2: "Cumple a medias",
  3: "Cumple lo esperado",
  4: "Supera lo esperado",
  5: "Recomendable",
};

const OPCION_OTRO = "__otro__";

/** Rutas que comprueba el verificador de la vista de servicio. */
const RUTAS_VERIFICADOR = [
  { ruta: "/salud", metodo: "GET" },
  { ruta: "/health", metodo: "GET" },
  { ruta: "/catalogo", metodo: "GET" },
  { ruta: "/resultados", metodo: "GET" },
  { ruta: "/votos?limite=1", metodo: "GET" },
];

/** Mensaje para cuando la API todavía no tiene la URL definitiva. */
const MENSAJE_SIN_API =
  "La API todavía no está configurada. Define API_BASE en js/config.js para conectar con el servicio.";

/* ------------------------------------------------------------------ */
/* Estado local                                                        */
/* ------------------------------------------------------------------ */

const estado = {
  pestana: "votar",
  catalogo: [],
  usandoEjemplos: false,
};

/* ------------------------------------------------------------------ */
/* Navegación por pestañas (patrón ARIA tabs)                          */
/* ------------------------------------------------------------------ */

const pestanas = Array.from(document.querySelectorAll('[role="tab"]'));
const paneles = {
  votar: $("panel-votar"),
  resultados: $("panel-resultados"),
  actividad: $("panel-actividad"),
  servicio: $("panel-servicio"),
};

function activarPestana(nombre, moverFoco = false) {
  if (!paneles[nombre]) return;
  estado.pestana = nombre;

  pestanas.forEach((pestana) => {
    const activa = pestana.id === `tab-${nombre}`;
    pestana.setAttribute("aria-selected", String(activa));
    pestana.tabIndex = activa ? 0 : -1;
    if (activa && moverFoco) pestana.focus();
  });

  Object.entries(paneles).forEach(([clave, panel]) => {
    panel.hidden = clave !== nombre;
  });

  if (window.location.hash !== `#${nombre}`) {
    history.replaceState(null, "", `#${nombre}`);
  }

  // La tabla de comprobación de rutas se rellena la primera vez que se abre
  // la vista de servicio.
  if (nombre === "servicio" && !$("tabla-rutas-cuerpo").children.length) {
    comprobarRutas();
  }
}

pestanas.forEach((pestana, indice) => {
  pestana.addEventListener("click", () => activarPestana(pestana.id.replace("tab-", "")));

  pestana.addEventListener("keydown", (evento) => {
    const teclas = ["ArrowRight", "ArrowLeft", "Home", "End"];
    if (!teclas.includes(evento.key)) return;
    evento.preventDefault();
    let destino = indice;
    if (evento.key === "ArrowRight") destino = (indice + 1) % pestanas.length;
    if (evento.key === "ArrowLeft") destino = (indice - 1 + pestanas.length) % pestanas.length;
    if (evento.key === "Home") destino = 0;
    if (evento.key === "End") destino = pestanas.length - 1;
    activarPestana(pestanas[destino].id.replace("tab-", ""), true);
  });
});

document.querySelectorAll("[data-ir]").forEach((boton) => {
  boton.addEventListener("click", () => activarPestana(boton.dataset.ir, true));
});

// El enlace profundo (#resultados) también debe funcionar si cambia el hash
// sin recargar la página, por ejemplo al usar el botón de atrás del navegador.
window.addEventListener("hashchange", () => {
  const nombre = window.location.hash.replace("#", "");
  if (paneles[nombre] && nombre !== estado.pestana) activarPestana(nombre);
});

/* ------------------------------------------------------------------ */
/* Mensajes                                                            */
/* ------------------------------------------------------------------ */

function mostrarError(id, texto) {
  const nodo = $(id);
  if (!nodo) return;
  nodo.textContent = texto;
  nodo.hidden = false;
}

function ocultarError(id) {
  const nodo = $(id);
  if (!nodo) return;
  nodo.textContent = "";
  nodo.hidden = true;
}

function mensajeDeError(error) {
  if (error instanceof ApiError) {
    if (error.tipo === TIPO_ERROR.VALIDACION && error.validacion) return error.validacion;
    return error.mensaje;
  }
  return "No se pudo completar la operación. Inténtalo de nuevo.";
}

/* ------------------------------------------------------------------ */
/* Catálogo                                                            */
/* ------------------------------------------------------------------ */

function pintarCatalogo(productos, usandoEjemplos, aviso) {
  estado.catalogo = productos;
  estado.usandoEjemplos = usandoEjemplos;

  const selector = $("sel-producto");
  vaciar(selector);

  const inicial = crear("option", null, usandoEjemplos ? "Productos de ejemplo" : "Elige un producto");
  inicial.value = "";
  selector.appendChild(inicial);

  productos.forEach((producto) => {
    const opcion = crear("option", null, producto);
    opcion.value = producto;
    selector.appendChild(opcion);
  });

  const otro = crear("option", null, "Otro producto (escribe el nombre)");
  otro.value = OPCION_OTRO;
  selector.appendChild(otro);

  selector.disabled = false;

  $("ayuda-producto").textContent = aviso
    ? aviso
    : "Los productos vienen del catálogo del servicio. Puedes escribir otro nombre si falta el tuyo.";
}

async function cargarCatalogo() {
  if (!apiConfigurada()) {
    pintarCatalogo(
      PRODUCTOS_EJEMPLO.slice(),
      true,
      "El catálogo no se puede consultar porque la API no está configurada. Puedes escribir otro nombre.",
    );
    actualizarPrevia();
    return;
  }
  try {
    const datos = await obtenerCatalogo();
    const crudos = Array.isArray(datos?.catalogo) ? datos.catalogo : [];
    const productos = crudos
      .map((item) => String(item?.nombre ?? "").trim())
      .filter((nombre) => nombre.length >= PRODUCTO_MIN && nombre.length <= PRODUCTO_MAX)
      .sort((a, b) => a.localeCompare(b, "es"));

    if (productos.length > 0) {
      pintarCatalogo(productos, false, null);
    } else {
      pintarCatalogo(
        PRODUCTOS_EJEMPLO.slice(),
        true,
        "El catálogo está vacío, así que se ofrecen productos de ejemplo. Puedes escribir otro nombre.",
      );
    }
  } catch {
    pintarCatalogo(
      PRODUCTOS_EJEMPLO.slice(),
      true,
      "No se pudo consultar el catálogo, así que se ofrecen productos de ejemplo. Puedes escribir otro nombre.",
    );
  }
  actualizarPrevia();
}

/* ------------------------------------------------------------------ */
/* Formulario: vista previa, contador y envío                          */
/* ------------------------------------------------------------------ */

function productoSeleccionado() {
  const selector = $("sel-producto");
  if (selector.value === OPCION_OTRO) return $("inp-otro").value.trim();
  return selector.value.trim();
}

function puntajeSeleccionado() {
  const radio = document.querySelector('input[name="puntaje"]:checked');
  return radio ? Number(radio.value) : null;
}

function pintarPuntos(contenedor, puntaje, etiqueta) {
  vaciar(contenedor);
  for (let n = 1; n <= PUNTAJE_MAX; n += 1) {
    const celda = crear("span", puntaje && n <= puntaje ? "puntos__celda puntos__celda--llena" : "puntos__celda");
    celda.setAttribute("aria-hidden", "true");
    contenedor.appendChild(celda);
  }
  contenedor.setAttribute("aria-label", etiqueta);
}

function actualizarPrevia() {
  const producto = productoSeleccionado();
  const puntaje = puntajeSeleccionado();

  const etiquetaProducto = $("previa-producto");
  etiquetaProducto.textContent = producto || "Ningún producto elegido";
  etiquetaProducto.classList.toggle("previa__producto--vacio", !producto);

  const puntos = $("previa-puntos");
  if (puntaje) {
    pintarPuntos(puntos, puntaje, `Puntaje ${puntaje} de 5: ${RUBRO[puntaje]}`);
  } else {
    pintarPuntos(puntos, 0, "Sin puntaje seleccionado");
  }

  const comentario = $("txt-comentario").value.trim();
  const detalle = $("previa-detalle");
  if (!producto && !puntaje) {
    detalle.textContent = "Selecciona un producto y un puntaje para ver el resumen.";
  } else {
    const partes = [];
    if (puntaje) partes.push(`${puntaje} de 5, ${RUBRO[puntaje].toLowerCase()}`);
    if (comentario) partes.push(`“${comentario.slice(0, 90)}${comentario.length > 90 ? "…" : ""}”`);
    detalle.textContent = partes.length ? partes.join(" · ") : "Sin comentario.";
  }
}

function actualizarRubro() {
  const puntaje = puntajeSeleccionado();
  const rubrica = $("rubro-actual");
  if (!puntaje) {
    rubrica.textContent = "Sin puntaje seleccionado.";
    return;
  }
  rubrica.textContent = `${puntaje} de 5. ${RUBRO[puntaje]}.`;
}

$("sel-producto").addEventListener("change", () => {
  const esOtro = $("sel-producto").value === OPCION_OTRO;
  $("grupo-otro").hidden = !esOtro;
  if (esOtro) $("inp-otro").focus();
  actualizarPrevia();
});

$("inp-otro").addEventListener("input", actualizarPrevia);

document.querySelectorAll('input[name="puntaje"]').forEach((radio) => {
  radio.addEventListener("change", () => {
    radio.closest(".escala__opcion")?.setAttribute("data-activo", "true");
    document
      .querySelectorAll(".escala__opcion")
      .forEach((opcion) => {
        if (!opcion.contains(radio)) opcion.removeAttribute("data-activo");
      });
    actualizarRubro();
    actualizarPrevia();
  });
});

$("txt-comentario").addEventListener("input", () => {
  const largo = $("txt-comentario").value.length;
  $("contador-comentario").textContent = String(Math.min(largo, COMENTARIO_MAX));
  actualizarPrevia();
});

$("form-voto").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  ocultarError("error-form");
  $("estado-form").textContent = "";

  const producto = productoSeleccionado();
  if (!producto) {
    mostrarError("error-form", "Elige un producto antes de enviar tu voto.");
    $("sel-producto").focus();
    return;
  }
  if (producto.length < PRODUCTO_MIN || producto.length > PRODUCTO_MAX) {
    mostrarError(
      "error-form",
      `El nombre del producto debe tener entre ${PRODUCTO_MIN} y ${PRODUCTO_MAX} caracteres.`,
    );
    $("inp-otro").focus();
    return;
  }

  const puntaje = puntajeSeleccionado();
  if (!puntaje || puntaje < PUNTAJE_MIN || puntaje > PUNTAJE_MAX) {
    mostrarError("error-form", "Selecciona un puntaje del 1 al 5.");
    document.querySelector('input[name="puntaje"]')?.focus();
    return;
  }

  const comentario = $("txt-comentario").value.trim();
  if (comentario.length > COMENTARIO_MAX) {
    mostrarError(
      "error-form",
      `El comentario no puede superar los ${COMENTARIO_MAX} caracteres.`,
    );
    $("txt-comentario").focus();
    return;
  }

  const boton = $("btn-enviar");
  if (!apiConfigurada()) {
    mostrarError("error-form", MENSAJE_SIN_API);
    return;
  }

  boton.disabled = true;
  boton.textContent = "Enviando…";
  $("estado-form").textContent = "Enviando tu voto…";

  try {
    const respuesta = await crearVoto({ producto, puntaje, comentario });
    const mensaje =
      typeof respuesta?.mensaje === "string" && respuesta.mensaje.length <= 200
        ? respuesta.mensaje
        : "Voto registrado correctamente.";
    $("estado-form").textContent = `${mensaje} Ya aparece en el ranking y en la actividad.`;

    document.querySelectorAll('input[name="puntaje"]').forEach((radio) => {
      radio.checked = false;
      radio.closest(".escala__opcion")?.removeAttribute("data-activo");
    });
    $("txt-comentario").value = "";
    $("contador-comentario").textContent = "0";
    actualizarRubro();
    actualizarPrevia();

    cargarResultados();
    cargarVotos();
  } catch (error) {
    $("estado-form").textContent = "";
    mostrarError("error-form", mensajeDeError(error));
  } finally {
    boton.disabled = false;
    boton.textContent = "Enviar voto";
  }
});

/* ------------------------------------------------------------------ */
/* Resultados                                                           */
/* ------------------------------------------------------------------ */

function normalizarResultado(item) {
  if (!item || typeof item !== "object") return null;
  const producto = String(item.producto ?? "").trim();
  if (!producto) return null;

  const totalCrudo = Number(item.totalVotos);
  const promedioCrudo = Number(item.promedio);
  const distribucion = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
  const cruda = item.distribucion;

  if (cruda && typeof cruda === "object") {
    for (let n = 1; n <= PUNTAJE_MAX; n += 1) {
      const valor = Number(cruda[n] ?? cruda[String(n)] ?? 0);
      distribucion[n] = Number.isFinite(valor) && valor > 0 ? Math.round(valor) : 0;
    }
  }

  return {
    producto,
    total: Number.isFinite(totalCrudo) ? Math.max(0, Math.round(totalCrudo)) : 0,
    promedio: Number.isFinite(promedioCrudo)
      ? Math.min(PUNTAJE_MAX, Math.max(0, promedioCrudo))
      : 0,
    distribucion,
  };
}

function construirMedidor(item) {
  const medidor = crear("div", "medidor");
  medidor.setAttribute("role", "img");
  medidor.setAttribute(
    "aria-label",
    `Promedio ${fmtDecimal.format(item.promedio)} sobre 5`,
  );

  const posicion = Math.max(0, Math.min(100, ((item.promedio - 1) / (PUNTAJE_MAX - 1)) * 100));
  medidor.appendChild(crear("span", "medidor__via"));
  const relleno = crear("span", "medidor__relleno");
  relleno.style.setProperty("--pos", `${posicion}%`);
  medidor.appendChild(relleno);
  const marcador = crear("span", "medidor__marcador");
  marcador.style.setProperty("--pos", `${posicion}%`);
  medidor.appendChild(marcador);

  const marcas = crear("ol", "medidor__marcas");
  for (let n = 1; n <= PUNTAJE_MAX; n += 1) marcas.appendChild(crear("li", null, String(n)));
  medidor.appendChild(marcas);
  return medidor;
}

function construirHistograma(item) {
  const histograma = crear("div", "histograma");
  const partes = [];
  for (let n = 1; n <= PUNTAJE_MAX; n += 1) partes.push(`${n} punto: ${item.distribucion[n]}`);
  histograma.setAttribute("role", "img");
  histograma.setAttribute("aria-label", `Distribución de puntajes. ${partes.join(", ")}.`);

  const maximo = Math.max(1, ...Object.values(item.distribucion));
  for (let n = 1; n <= PUNTAJE_MAX; n += 1) {
    const columna = crear("div", "histograma__columna");
    const pila = crear("div", "histograma__pila");
    const conteo = crear("span", "histograma__conteo", fmtEntero.format(item.distribucion[n]));
    const barra = crear("span", `histograma__barra nivel-${n}`);
    barra.style.setProperty("--factor", String(item.distribucion[n] / maximo));
    pila.append(conteo, barra);
    columna.appendChild(pila);
    columna.appendChild(crear("span", "histograma__marca", String(n)));
    histograma.appendChild(columna);
  }
  return histograma;
}

function construirReparto(item) {
  const reparto = crear("div", "reparto");
  const partes = [];
  for (let n = 1; n <= PUNTAJE_MAX; n += 1) partes.push(`${n}: ${item.distribucion[n]}`);
  reparto.setAttribute("role", "img");
  reparto.setAttribute("aria-label", `Distribución de puntajes. ${partes.join(", ")}.`);

  const total = Object.values(item.distribucion).reduce((suma, valor) => suma + valor, 0);
  for (let n = 1; n <= PUNTAJE_MAX; n += 1) {
    const parte = crear("span", `reparto__parte nivel-${n}`);
    const proporcion = total > 0 ? (item.distribucion[n] / total) * 100 : 0;
    parte.style.setProperty("--proporcion", `${proporcion}%`);
    reparto.appendChild(parte);
  }
  return reparto;
}

function construirLider(item) {
  const tarjeta = crear("article", "lider");

  const cabeza = crear("div", "lider__cabeza");
  cabeza.appendChild(crear("p", "lider__etiqueta", "Mejor promedio"));
  const nombre = crear("h3", "lider__producto", item.producto);
  nombre.id = "lider-producto";
  cabeza.appendChild(nombre);
  tarjeta.appendChild(cabeza);

  const cifra = crear("div", "lider__cifra");
  cifra.appendChild(crear("span", "lider__promedio", fmtDecimal.format(item.promedio)));
  cifra.appendChild(crear("span", "lider__unidad", "de 5"));
  tarjeta.appendChild(cifra);

  tarjeta.appendChild(construirMedidor(item));
  tarjeta.appendChild(construirHistograma(item));
  tarjeta.appendChild(
    crear(
      "p",
      "lider__total",
      item.total === 1
        ? "1 voto registrado"
        : `${fmtEntero.format(item.total)} votos registrados`,
    ),
  );

  return tarjeta;
}

function construirFila(item, posicion) {
  const fila = crear("li", "fila");
  fila.appendChild(crear("span", "fila__puesto", String(posicion)));

  const cuerpo = crear("div", "fila__cuerpo");
  cuerpo.appendChild(crear("h3", "fila__nombre", item.producto));
  cuerpo.appendChild(construirReparto(item));
  fila.appendChild(cuerpo);

  const cifras = crear("div", "fila__cifras");
  cifras.appendChild(crear("span", "fila__promedio", fmtDecimal.format(item.promedio)));
  cifras.appendChild(
    crear("span", "fila__total", item.total === 1 ? "1 voto" : `${fmtEntero.format(item.total)} votos`),
  );
  fila.appendChild(cifras);

  return fila;
}

async function cargarResultados() {
  const cargando = $("resultados-cargando");
  const contenido = $("resultados-contenido");
  const vacio = $("resultados-vacio");
  const ranking = $("ranking");

  ocultarError("error-resultados");
  cargando.hidden = false;
  contenido.hidden = true;
  vacio.hidden = true;

  if (!apiConfigurada()) {
    cargando.hidden = true;
    $("resumen-resultados").textContent = "No se pudo consultar el ranking.";
    mostrarError("error-resultados", MENSAJE_SIN_API);
    return;
  }

  try {
    const datos = await obtenerResultados();
    const crudos = Array.isArray(datos?.resultados) ? datos.resultados : [];
    const items = crudos.map(normalizarResultado).filter(Boolean);

    items.sort((a, b) => b.promedio - a.promedio || b.total - a.total);

    vaciar(ranking);
    vaciar($("resultado-lider"));

    if (items.length === 0) {
      $("resumen-resultados").textContent = "Sin datos todavía.";
      vacio.hidden = false;
      cargando.hidden = true;
      return;
    }

    const totalVotos = items.reduce((suma, item) => suma + item.total, 0);
    const ponderado = items.reduce((suma, item) => suma + item.promedio * item.total, 0);
    const general = totalVotos > 0 ? ponderado / totalVotos : 0;
    $("resumen-resultados").textContent =
      `${fmtEntero.format(totalVotos)} votos en ${fmtEntero.format(items.length)} ` +
      `${items.length === 1 ? "producto" : "productos"}. Promedio general ${fmtDecimal.format(general)}.`;

    $("resultado-lider").appendChild(construirLider(items[0]));
    items.forEach((item, indice) => ranking.appendChild(construirFila(item, indice + 1)));

    contenido.hidden = false;
    cargando.hidden = true;
  } catch (error) {
    cargando.hidden = true;
    contenido.hidden = true;
    vacio.hidden = true;
    $("resumen-resultados").textContent = "No se pudo consultar el ranking.";
    mostrarError("error-resultados", mensajeDeError(error));
  }
}

/* ------------------------------------------------------------------ */
/* Actividad: votos recientes                                           */
/* ------------------------------------------------------------------ */

function fechaRelativa(fecha) {
  if (!(fecha instanceof Date) || Number.isNaN(fecha.getTime())) return "";
  const diferencia = (fecha.getTime() - Date.now()) / 1000;
  const absoluto = Math.abs(diferencia);
  if (absoluto < 60) return relativoFmt.format(Math.round(diferencia), "second");
  if (absoluto < 3600) return relativoFmt.format(Math.round(diferencia / 60), "minute");
  if (absoluto < 86400) return relativoFmt.format(Math.round(diferencia / 3600), "hour");
  if (absoluto < 2592000) return relativoFmt.format(Math.round(diferencia / 86400), "day");
  return fmtFecha.format(fecha);
}

function construirVoto(item) {
  const producto = String(item?.producto ?? "").trim() || "Producto sin nombre";
  const puntaje = Number(item?.puntaje);
  const comentario = String(item?.comentario ?? "").trim();

  const voto = crear("li", "voto");

  const cabecera = crear("div", "voto__cabecera");
  cabecera.appendChild(crear("h3", "voto__producto", producto));

  const fecha = new Date(item?.fecha);
  const tiempo = crear("time", "voto__fecha", fechaRelativa(fecha));
  if (!Number.isNaN(fecha.getTime())) {
    tiempo.setAttribute("datetime", fecha.toISOString());
    tiempo.setAttribute("title", fmtFecha.format(fecha));
  }
  cabecera.appendChild(tiempo);
  voto.appendChild(cabecera);

  const puntos = crear("div", "puntos");
  const valor = Number.isFinite(puntaje) ? Math.min(PUNTAJE_MAX, Math.max(0, Math.round(puntaje))) : 0;
  pintarPuntos(puntos, valor, `Puntaje ${valor} de 5`);
  puntos.appendChild(crear("span", "voto__nota", `${valor} de 5`));
  voto.appendChild(puntos);

  if (comentario) {
    voto.appendChild(crear("p", "voto__comentario", `“${comentario}”`));
  }

  return voto;
}

async function cargarVotos() {
  const cargando = $("actividad-cargando");
  const vacio = $("actividad-vacio");
  const lista = $("lista-votos");

  ocultarError("error-actividad");
  cargando.hidden = false;
  vacio.hidden = true;

  if (!apiConfigurada()) {
    cargando.hidden = true;
    $("resumen-actividad").textContent = "No se pudieron consultar los votos.";
    mostrarError("error-actividad", MENSAJE_SIN_API);
    return;
  }

  try {
    const datos = await obtenerVotos(LIMITE_VOTOS);
    const crudos = Array.isArray(datos?.votos) ? datos.votos : [];

    vaciar(lista);
    crudos.forEach((item) => lista.appendChild(construirVoto(item)));

    if (crudos.length === 0) {
      $("resumen-actividad").textContent = "Sin votos registrados todavía.";
      vacio.hidden = false;
    } else {
      $("resumen-actividad").textContent =
        `${fmtEntero.format(crudos.length)} votos más recientes, del más nuevo al más antiguo.`;
    }
    cargando.hidden = true;
  } catch (error) {
    cargando.hidden = true;
    vacio.hidden = true;
    vaciar(lista);
    $("resumen-actividad").textContent = "No se pudieron consultar los votos.";
    mostrarError("error-actividad", mensajeDeError(error));
  }
}

/* ------------------------------------------------------------------ */
/* Vista de servicio: salud y verificador /health                       */
/* ------------------------------------------------------------------ */

async function cargarSalud() {
  const texto = $("estado-servicio-texto");
  const piloto = $("estado-servicio");
  ocultarError("error-servicio");

  if (!apiConfigurada()) {
    texto.textContent = "El servicio no está configurado";
    piloto.dataset.estado = "error";
    $("salud-estado").textContent = "Sin configurar";
    $("salud-servicio").textContent = "—";
    $("salud-version").textContent = "—";
    $("salud-hora").textContent = "—";
    mostrarError("error-servicio", MENSAJE_SIN_API);
    return;
  }

  try {
    const datos = await obtenerSalud();
    const operativo = datos && datos.status === "ok";
    texto.textContent = operativo
      ? `Servicio operativo (v${datos.version ?? "—"})`
      : "El servicio respondió con alertas";
    piloto.dataset.estado = operativo ? "ok" : "alerta";

    $("salud-estado").textContent = String(datos?.status ?? "—");
    $("salud-servicio").textContent = String(datos?.servicio ?? "—");
    $("salud-version").textContent = String(datos?.version ?? "—");
    $("salud-hora").textContent = fmtHora.format(new Date());
  } catch (error) {
    texto.textContent = "El servicio no responde";
    piloto.dataset.estado = "error";
    $("salud-estado").textContent = "Sin respuesta";
    $("salud-servicio").textContent = "—";
    $("salud-version").textContent = "—";
    $("salud-hora").textContent = fmtHora.format(new Date());
    mostrarError("error-servicio", mensajeDeError(error));
  }
}

function pintarFilaRuta(ruta) {
  const fila = crear("tr");
  const celdaRuta = crear("th", null, ruta.ruta);
  celdaRuta.setAttribute("scope", "row");
  fila.appendChild(celdaRuta);
  fila.appendChild(crear("td", null, ruta.metodo));
  const celdaEstado = crear("td", "celda-estado", "Comprobando…");
  const celdaLatencia = crear("td", "celda-latencia", "—");
  fila.append(celdaEstado);
  fila.appendChild(celdaLatencia);
  return { fila, celdaEstado, celdaLatencia };
}

async function comprobarRutas() {
  const cuerpo = $("tabla-rutas-cuerpo");
  vaciar(cuerpo);

  if (!apiConfigurada()) {
    RUTAS_VERIFICADOR.forEach((ruta) => {
      const { fila, celdaEstado, celdaLatencia } = pintarFilaRuta(ruta);
      celdaEstado.textContent = "Sin configurar";
      celdaEstado.classList.add("celda-estado--error");
      celdaLatencia.textContent = "—";
      cuerpo.appendChild(fila);
    });
    return;
  }

  await Promise.all(
    RUTAS_VERIFICADOR.map(async (ruta) => {
      const { fila, celdaEstado, celdaLatencia } = pintarFilaRuta(ruta);
      cuerpo.appendChild(fila);
      const resultado = await sondear(ruta.ruta);
      if (resultado.ok) {
        celdaEstado.textContent = `Correcto (${resultado.status})`;
        celdaEstado.classList.add("celda-estado--ok");
      } else if (resultado.status > 0) {
        celdaEstado.textContent = `Error (${resultado.status})`;
        celdaEstado.classList.add("celda-estado--error");
      } else {
        celdaEstado.textContent = resultado.motivo === "timeout" ? "Sin respuesta (tiempo agotado)" : "Sin respuesta";
        celdaEstado.classList.add("celda-estado--error");
      }
      celdaLatencia.textContent = `${fmtEntero.format(resultado.ms)} ms`;
    }),
  );
}

async function verificarHealth() {
  const boton = $("btn-verificar-health");
  const estadoTexto = $("verificador-estado");
  boton.disabled = true;
  boton.textContent = "Comprobando…";
  estadoTexto.textContent = "Comprobando /health…";

  const resultado = await sondear("/health");
  if (resultado.ok) {
    estadoTexto.textContent = `/health respondió ${resultado.status} en ${resultado.ms} ms.`;
  } else if (resultado.status > 0) {
    estadoTexto.textContent =
      `/health respondió ${resultado.status} en ${resultado.ms} ms. ` +
      "Esa ruta no está expuesta por la API: el endpoint de salud del contrato es /salud.";
  } else {
    estadoTexto.textContent =
      resultado.motivo === "timeout"
        ? "/health no respondió: se agotó el tiempo de espera."
        : "/health no respondió: no hay conexión con el origen de la API.";
  }

  boton.disabled = false;
  boton.textContent = "Comprobar /health";
  await comprobarRutas();
}


/* ------------------------------------------------------------------ */
/* Acciones manuales                                                    */
/* ------------------------------------------------------------------ */

$("btn-refrescar-resultados").addEventListener("click", () => cargarResultados());
$("btn-refrescar-votos").addEventListener("click", () => cargarVotos());
$("btn-refrescar-salud").addEventListener("click", () => cargarSalud());
$("btn-verificar-health").addEventListener("click", () => verificarHealth());

/* ------------------------------------------------------------------ */
/* Arranque                                                             */
/* ------------------------------------------------------------------ */

$("api-base").textContent = API_BASE;
$("pie-api").textContent = API_BASE;

if (!apiConfigurada()) {
  $("aviso-config").hidden = false;
}

document.getElementById("sesion-estado").textContent = "Participación anónima";
document.getElementById("sesion-detalle").textContent = "Anónimo";
actualizarRubro();
actualizarPrevia();

const inicial = window.location.hash.replace("#", "");
activarPestana(paneles[inicial] ? inicial : "votar");

cargarSalud();
cargarCatalogo();
cargarResultados();
cargarVotos();
