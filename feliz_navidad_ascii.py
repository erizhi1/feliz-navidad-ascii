#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
feliz_navidad_ascii.py — Árbol de Navidad 3D hecho con caracteres ASCII, en el navegador.

Uso:
    python feliz_navidad_ascii.py                        # busca un .mp3 en la carpeta del script
    python feliz_navidad_ascii.py "ruta/cancion.mp3"     # usa la canción indicada

    # Guardar la página como un archivo .html independiente (para publicarla o enviarla):
    python feliz_navidad_ascii.py --exportar index.html --url https://usuario.github.io/repo/
    python feliz_navidad_ascii.py --exportar regalo.html --con-mp3     # con la canción dentro

Saludo especial (se añade al final del enlace de la página):
    ?para=Ana                      -> "¡Feliz Navidad, Ana!" en letras grandes y corazones
    ?para=Ana&msg=Te%20quiero      -> con un mensaje propio
    ?para=Ana&de=Erich             -> con firma
    También hay un botón "♥ Crear saludo" en la página que arma el enlace por ti.

Qué hace:
    * Levanta un servidor local en 127.0.0.1, en el primer puerto libre a partir del 8000,
      y abre el navegador automáticamente.
    * La página dibuja, letra a letra, un árbol 3D que gira bajo una aurora boreal: crece
      desde abajo, se llena de bolas, guirnaldas y luces que parpadean, se enciende la
      estrella con un destello, aparecen los regalos y se escribe "¡Feliz Navidad!".
    * Arrastra con el ratón (o el dedo) para girar el árbol.
    * Música: si encuentra un .mp3 (con prioridad para uno cuyo nombre contenga
      "christmas") lo incrusta en la página; si no, usa el reproductor de Spotify.
    * Ctrl+C cierra el servidor.

Requisitos:
    Python 3.8 o superior. Solo librería estándar.
"""

import argparse
import base64
import glob
import html
import http.server
import os
import socket
import sys
import threading
import webbrowser

HOST = "127.0.0.1"
PUERTO_INICIAL = 8000
ENLACE_YOUTUBE = "https://www.youtube.com/results?search_query=Wham!+Last+Christmas"
URI_SPOTIFY = "spotify:track:2FRnf9qhLbvw8fu4IBXx78"   # Wham! - Last Christmas (1984)


# ---------------------------------------------------------------------------
# Plantilla HTML (CSS y JavaScript incluidos).
# Los marcadores __META__, __AUDIO__ y __CONTROL_MUSICA__ se sustituyen al generar.
# ---------------------------------------------------------------------------
PLANTILLA_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#03050a">
<meta name="description" content="Un árbol de Navidad en 3D hecho solo con letras. Ábrelo y sube el volumen.">
__META__
<title>¡Feliz Navidad! — Árbol ASCII</title>
<style>
  * { box-sizing: border-box; }
  html, body {
    margin: 0; height: 100%; overflow: hidden; color: #cbd5e1;
    font-family: "Cascadia Mono", Consolas, Menlo, "DejaVu Sans Mono", monospace;
    background: radial-gradient(ellipse at 50% 30%, #101d3d 0%, #070b16 55%, #03050a 100%);
    user-select: none; cursor: grab;
    touch-action: none;               /* en el celular, el dedo gira el árbol */
  }
  body.arrastrando { cursor: grabbing; }

  /* Dos lienzos: el arte ASCII y una copia difuminada que hace de "resplandor" */
  canvas { position: fixed; inset: 0; width: 100%; height: 100%; }
  #brillo {
    pointer-events: none; mix-blend-mode: screen; opacity: .9;
    filter: blur(6px) saturate(1.6);
  }

  /* Panel de estado, abajo a la izquierda */
  #hud {
    position: fixed; left: 12px; bottom: 10px; z-index: 10;
    font-size: 12px; line-height: 1.5; color: #8b9bb4;
    background: rgba(3, 5, 10, .55); padding: 6px 10px; border-radius: 6px;
    border: 1px solid rgba(148, 163, 184, .18); pointer-events: none;
  }
  #hud .vivo { color: #4ade80; }

  /* Botones de las esquinas superiores */
  .boton-esquina {
    position: fixed; top: 12px; z-index: 10;
    background: rgba(3, 5, 10, .6); color: #e2e8f0; font: inherit; font-size: 13px;
    border: 1px solid rgba(148, 163, 184, .3); border-radius: 6px;
    padding: 7px 12px; cursor: pointer; text-decoration: none;
  }
  .control-musica { right: 12px; }
  .control-musica:hover { border-color: #ffd23f; color: #ffd23f; }
  #boton-crear { left: 12px; z-index: 60; color: #ff9ec4; }
  #boton-crear:hover { border-color: #ff4d8d; color: #ff4d8d; }

  /* Reproductor de Spotify (cuando no hay mp3), abajo a la derecha */
  #spotify-caja {
    position: fixed; right: 12px; bottom: 12px; z-index: 10;
    width: min(340px, calc(100vw - 24px)); height: 152px;
    border-radius: 12px; overflow: hidden;
    opacity: 0; pointer-events: none; transition: opacity .6s ease;
  }
  #spotify-caja.visible { opacity: 1; pointer-events: auto; }
  #spotify-caja iframe { display: block; border: 0; }

  /* Capa inicial (los navegadores bloquean el autoplay de audio) */
  #capa {
    position: fixed; inset: 0; z-index: 50; cursor: default;
    display: flex; flex-direction: column; gap: 22px;
    align-items: center; justify-content: center; text-align: center; padding: 20px;
    background: rgba(3, 5, 10, .72); transition: opacity .7s ease;
  }
  #capa.oculta { opacity: 0; pointer-events: none; }
  #capa-texto { margin: 0; font-size: clamp(1rem, 3vw, 1.4rem); color: #ffd1e8; }
  #capa-texto b { color: #ff4d8d; }
  #boton-abrir {
    font: inherit; font-size: clamp(1.1rem, 2.6vw, 1.6rem); cursor: pointer;
    color: #ffd23f; background: #070b16; padding: 16px 30px; border-radius: 8px;
    border: 2px solid #ffd23f; box-shadow: 0 0 25px rgba(255, 210, 63, .35);
    animation: latido 1.6s ease-in-out infinite;
  }
  #boton-abrir:hover { color: #070b16; background: #ffd23f; }
  @keyframes latido { 50% { box-shadow: 0 0 45px rgba(255, 210, 63, .7); } }

  /* Ventana para crear un saludo especial */
  dialog {
    width: min(420px, calc(100vw - 32px)); padding: 22px; border-radius: 12px;
    background: #0b1222; color: #e2e8f0; border: 1px solid #ff4d8d;
    box-shadow: 0 0 40px rgba(255, 77, 141, .35); user-select: text; cursor: default;
    font-family: inherit;
  }
  dialog::backdrop { background: rgba(3, 5, 10, .7); }
  dialog h2 { margin: 0 0 14px; font-size: 1.15rem; color: #ff9ec4; }
  dialog label { display: block; margin-bottom: 12px; font-size: .85rem; color: #94a3b8; }
  dialog input, dialog textarea {
    display: block; width: 100%; margin-top: 4px; padding: 8px 10px; border-radius: 6px;
    background: #03050a; color: #fff; border: 1px solid #334155; font: inherit; font-size: .95rem;
    resize: vertical;
  }
  dialog input:focus, dialog textarea:focus { outline: none; border-color: #ff4d8d; }
  dialog .acciones { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }
  dialog .acciones button, dialog .acciones a {
    flex: 1; padding: 9px; border-radius: 6px; font: inherit; font-size: .9rem; cursor: pointer;
    text-align: center; text-decoration: none; border: 1px solid #334155;
    background: #111a2e; color: #e2e8f0;
  }
  dialog .acciones .principal { background: #ff4d8d; border-color: #ff4d8d; color: #fff; }
  dialog #enlace-generado { margin-top: 12px; font-size: .8rem; color: #94a3b8; word-break: break-all; }

  @media (max-width: 600px) {
    #hud { display: none; }
    .boton-esquina { font-size: 12px; padding: 6px 9px; }
    .boton-esquina .largo { display: none; }
  }
</style>
</head>
<body>
  <canvas id="arte"></canvas>
  <canvas id="brillo"></canvas>

  <div id="hud"></div>
  __CONTROL_MUSICA__
  <button id="boton-crear" class="boton-esquina">♥ Crear saludo</button>

  <div id="capa">
    <p id="capa-texto" hidden></p>
    <button id="boton-abrir">[ 🎄 Abrir la Navidad ]</button>
  </div>

  <dialog id="dialogo">
    <form method="dialog">
      <h2>♥ Crea un saludo especial</h2>
      <label>Para
        <input id="in-para" maxlength="20" placeholder="Su nombre" autocomplete="off">
      </label>
      <label>Mensaje
        <textarea id="in-msg" maxlength="120" rows="3"
          placeholder="Que esta Navidad te traiga tanta luz como la que tú me das ♥"></textarea>
      </label>
      <label>De (opcional)
        <input id="in-de" maxlength="24" placeholder="Tu nombre" autocomplete="off">
      </label>
      <div class="acciones">
        <button type="button" id="btn-copiar" class="principal">Copiar enlace</button>
        <a id="btn-ver" target="_blank" rel="noopener">Ver</a>
        <button value="cerrar">Cerrar</button>
      </div>
      <div id="enlace-generado"></div>
    </form>
  </dialog>

  __AUDIO__

<script>
(function () {
  "use strict";

  // ============================ Saludo especial (parámetros del enlace) ============================
  const params = new URLSearchParams(location.search);
  const limpiar = (v, max) => Array.from((v || "").replace(/\s+/g, " ").trim()).slice(0, max).join("");
  const PARA = limpiar(params.get("para"), 20);
  const DE = limpiar(params.get("de"), 24);
  const MENSAJE = limpiar(params.get("msg"), 120) ||
                  (PARA ? "Que esta Navidad te traiga tanta luz como la que tú me das ♥" : "");
  const ESPECIAL = Boolean(PARA || MENSAJE);

  // ============================ Configuración ============================
  const RAMPA = ".,:;=+*#%@";              // de menos a más "tinta"
  const FUENTE = '"Cascadia Mono", Consolas, Menlo, "DejaVu Sans Mono", monospace';
  const R_MAX = 0.6;                        // radio de la base del árbol (alto = 1)
  const PISOS = 5;                          // pisos de ramas
  const INCLINACION = 0.2;                  // la cámara mira un poco desde arriba
  const ST = Math.sin(INCLINACION), CT = Math.cos(INCLINACION);
  const NUM_LUCES = 220, NUM_BOLAS = 45, NUM_COPOS = 240;
  const VEL_GIRO = 0.55;                    // radianes por segundo
  const VEL_BANNER = 45;                    // columnas por segundo al escribir el título
  const VEL_TECLEO = 22;                    // letras por segundo del mensaje

  // Línea de tiempo (segundos desde que se pulsa el botón)
  const T_CRECER = 3.2, T_GUIRNALDA = 2.4, T_LUCES = 3.0,
        T_REGALOS = 4.6, T_ESTRELLA = 6.2, T_MENSAJE = 7.2;

  const azar = (a, b) => a + Math.random() * (b - a);
  const clip = (v, a, b) => Math.max(a, Math.min(b, v));
  const elegir = (lista) => lista[Math.floor(Math.random() * lista.length)];
  // Ruido fijo (siempre da el mismo valor para la misma celda): textura de agujas
  function hash(i, j) { const x = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return x - Math.floor(x); }

  // Paletas precalculadas (menos cadenas distintas = dibujo más rápido)
  // El verde del árbol cambia con la altura: verde azulado abajo, verde lima arriba
  const TONOS_ARBOL = [158, 140, 124, 104];
  const VERDES = TONOS_ARBOL.map((tono) => {
    const fila = [];
    for (let k = 0; k < 12; k++) fila.push(`hsl(${tono}, ${55 + k * 2}%, ${10 + k * 4.8}%)`);
    return fila;
  });
  const MARRONES = [], NIEVE = [];
  for (let k = 0; k < 12; k++) {
    MARRONES.push(`hsl(26, 45%, ${12 + k * 3}%)`);
    NIEVE.push(`rgba(225, 236, 255, ${(0.15 + k * 0.07).toFixed(2)})`);
  }
  const PALETA_TITULO = ["#ff3b3b", "#ff8c1a", "#ffd23f", "#34d058", "#38bdf8", "#f472b6"];
  const PALETA_NOMBRE = ["#ff4d8d", "#ff2e63", "#ffd23f", "#ff9ec4"];
  const ROSAS = ["#ff4d8d", "#ff7aa8", "#ff2e63", "#ffc2d6"];

  // ============================ Lienzos ============================
  const lienzo = document.getElementById("arte");
  const ctx = lienzo.getContext("2d");
  const brillo = document.getElementById("brillo");
  const gctx = brillo.getContext("2d");
  const hud = document.getElementById("hud");

  let W, H, tam, cw, chH, cols, rows;
  let bufCh, bufCol, bufZ, bufBrillo;       // "pantalla" de caracteres con z-buffer
  let escala, cx, baseY, filaSuelo, filasBanner, filaTitulo = 1, textosTitulo = [];
  let celdasBanner = [], lineasBanner = [], finBanner = T_MENSAJE;
  let lineasTexto = [], finTextos = T_MENSAJE;

  // Ajusta la rejilla de caracteres y la escena al tamaño de la ventana
  function medir() {
    const dpr = window.devicePixelRatio || 1;
    W = window.innerWidth; H = window.innerHeight;
    lienzo.width = Math.round(W * dpr); lienzo.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    brillo.width = W; brillo.height = H;

    tam = clip(Math.floor(Math.min(H / 60, W / 110)), 8, 16);
    ctx.font = tam + "px " + FUENTE;
    cw = ctx.measureText("M").width;
    chH = Math.round(tam * 1.18);
    cols = Math.ceil(W / cw); rows = Math.ceil(H / chH);

    const n = cols * rows;
    bufCh = new Array(n); bufCol = new Array(n);
    bufZ = new Float32Array(n); bufBrillo = new Uint8Array(n);

    // De arriba abajo: título, mensaje, árbol (centrado en el espacio libre) y suelo
    // En vertical (celular) el título se parte en más líneas para que las letras sean grandes
    const vertical = W < H;
    if (vertical) textosTitulo = PARA ? ["¡Feliz", "Navidad,", PARA + "!"] : ["¡Feliz", "Navidad!"];
    else textosTitulo = PARA ? ["¡Feliz Navidad,", PARA + "!"] : ["¡Feliz Navidad!"];
    const n1 = textosTitulo.length;
    const porLinea = vertical ? clip(Math.round(rows * 0.1), 6, 14)
                              : clip(Math.round(rows * (n1 === 1 ? 0.17 : 0.14)), 6, 16);
    filasBanner = n1 * porLinea;
    filaTitulo = W < 700 ? Math.ceil(48 / chH) : 1;     // en pantallas angostas, debajo de los botones
    prepararTextos();
    const arriba = (filaTitulo + filasBanner + lineasTexto.length + 4) * chH;
    const abajo = H * 0.86;
    escala = Math.max(40, Math.min((abajo - arriba) / 1.18, W / 1.75));  // los regalos también caben a lo ancho
    const sobra = Math.max(0, (abajo - arriba) - escala * 1.18);
    cx = W / 2;
    baseY = arriba + sobra * 0.5 + escala * 1.1;
    filaSuelo = Math.floor((baseY + (0.1 * CT - 0.85 * ST) * escala) / chH);

    construirBanner();
  }

  // Parte un texto en líneas de como mucho 'ancho' caracteres
  function envolver(texto, ancho) {
    const lineas = []; let actual = "";
    for (const palabra of texto.split(" ")) {
      if (actual && Array.from(actual + " " + palabra).length > ancho) { lineas.push(actual); actual = palabra; }
      else actual = actual ? actual + " " + palabra : palabra;
    }
    if (actual) lineas.push(actual);
    return lineas;
  }

  const ANIO = new Date().getMonth() >= 9 ? new Date().getFullYear() + 1 : new Date().getFullYear();
  const SUBTITULO = "*  " + Array.from("y próspero " + ANIO).join(" ") + "  *";

  // Líneas de texto que se teclean debajo del título
  function prepararTextos() {
    lineasTexto = [];
    const ancho = Math.max(18, Math.min(cols - 6, 64));
    if (MENSAJE) envolver(MENSAJE, ancho).forEach((l) => lineasTexto.push({ texto: l, color: "#ffd1e8" }));
    if (DE) lineasTexto.push({ texto: "— " + DE, color: "#ff9ec4" });
    if (lineasTexto.length) lineasTexto.push({ texto: "", color: "" });
    lineasTexto.push({ texto: SUBTITULO, color: "#ffe9a8" });
  }

  // Escribe el título en un lienzo oculto y lo convierte en celdas ASCII
  function construirBanner() {
    celdasBanner = [];
    const textos = textosTitulo;
    const alto = Math.ceil(filasBanner * chH), ancho = Math.ceil(W);
    const altoLinea = alto / textos.length;
    const oc = document.createElement("canvas");
    oc.width = ancho; oc.height = alto;
    const o = oc.getContext("2d");
    // Letra gruesa: en ASCII se lee mucho mejor que una cursiva fina
    const fuente = (f) => `900 ${f}px "Arial Black", "Segoe UI Black", Impact, sans-serif`;
    o.fillStyle = "#fff"; o.textAlign = "center"; o.textBaseline = "middle";
    let fsPrimera = null;
    textos.forEach((texto, k) => {
      let fs = altoLinea * 0.92;
      o.font = fuente(fs);
      const m = o.measureText(texto).width;
      if (m > ancho * 0.92) fs *= ancho * 0.92 / m;
      if (fsPrimera === null) fsPrimera = fs; else fs = Math.min(fs, fsPrimera * 1.15);
      o.font = fuente(fs);
      o.fillText(texto, ancho / 2, altoLinea * (k + 0.55));
    });

    lineasBanner = textos.map(() => ({ min: cols, max: -1, t0: 0 }));
    const datos = o.getImageData(0, 0, ancho, alto).data;
    const muestras = [[.3, .3], [.7, .3], [.3, .7], [.7, .7]];
    for (let r = 0; r < filasBanner; r++) {
      const k = Math.min(textos.length - 1, Math.floor(r / (filasBanner / textos.length)));
      for (let c = 0; c < cols; c++) {
        let s = 0;
        for (const [fx, fy] of muestras) {
          const x = Math.floor((c + fx) * cw), y = Math.floor((r + fy) * chH);
          if (x < ancho && y < alto) s += datos[(y * ancho + x) * 4 + 3];
        }
        s /= 4 * 255;
        if (s > 0.2) {
          celdasBanner.push({ c: c, r: r + filaTitulo, a: s, k: k });
          lineasBanner[k].min = Math.min(lineasBanner[k].min, c);
          lineasBanner[k].max = Math.max(lineasBanner[k].max, c);
        }
      }
    }
    // Cada línea del título empieza cuando termina la anterior; luego se teclea el mensaje
    let tt = T_MENSAJE;
    for (const l of lineasBanner) {
      l.t0 = tt;
      if (l.max >= l.min) tt += (l.max - l.min) / VEL_BANNER + 0.25;
    }
    finBanner = tt;
    const letras = lineasTexto.reduce((s, l) => s + Array.from(l.texto).length + 4, 0);
    finTextos = finBanner + 0.3 + letras / VEL_TECLEO;
  }

  // Escribe un carácter en la rejilla solo si está más cerca que lo que ya hay
  function poner(c, r, ch, color, z, conBrillo) {
    if (c < 0 || r < 0 || c >= cols || r >= rows) return;
    const i = r * cols + c;
    if (z < bufZ[i]) return;
    bufZ[i] = z; bufCh[i] = ch; bufCol[i] = color; bufBrillo[i] = conBrillo ? 1 : 0;
  }

  // ============================ Proyección 3D ============================
  let rot = 0, cosR = 1, sinR = 0;
  const P = { c: 0, r: 0, z: 0, sx: 0, sy: 0 };
  function proyectar(x, y, z) {
    const xr = x * cosR + z * sinR;
    const zr = -x * sinR + z * cosR;
    P.sx = cx + xr * escala;
    P.sy = baseY - (y * CT - zr * ST) * escala;
    P.c = Math.floor(P.sx / cw); P.r = Math.floor(P.sy / chH);
    P.z = zr * CT + y * ST;          // profundidad: mayor = más cerca
    return P;
  }

  // Radio del árbol a la altura h (0 = base, 1 = punta), con forma de pisos
  function radio(h) {
    if (h >= 1) return 0;
    const k = Math.min(PISOS - 1, Math.floor(h * PISOS));
    const u = h * PISOS - k;
    return R_MAX * (1 - h) * (0.5 + 0.5 * Math.pow(1 - u, 1.4)) + 0.01;
  }

  // ============================ Elementos de la escena ============================
  // Luces: posiciones fijas sobre la superficie del árbol, más abundantes abajo
  const COLORES_LUZ = [[255, 59, 59], [255, 210, 63], [74, 168, 255], [255, 106, 213], [255, 255, 255],
                       [120, 255, 120], [56, 230, 255], [255, 140, 26], [190, 110, 255]];
  const luces = [];
  for (let i = 0; i < NUM_LUCES; i++) {
    const h = clip(1 - Math.sqrt(Math.random()), 0.03, 0.93);
    luces.push({
      h: h, a: Math.random() * Math.PI * 2, rgb: elegir(COLORES_LUZ),
      vel: azar(1.5, 4.5), fase: Math.random() * Math.PI * 2,
      aparece: T_LUCES + h * 1.6 + Math.random() * 0.4
    });
  }

  // Bolas de colores (no parpadean; tienen un lado claro y otro oscuro)
  const COLORES_BOLA = [["#ff3b5c", "#9f1239"], ["#3ba7ff", "#1d4f9e"], ["#c56bff", "#6b21a8"],
                        ["#ffd23f", "#a37a00"], ["#ff7ad1", "#9d174d"], ["#3ff0d2", "#0f766e"]];
  const bolas = [];
  for (let i = 0; i < NUM_BOLAS; i++) {
    const h = clip(1 - Math.sqrt(Math.random()), 0.05, 0.86);
    bolas.push({ h: h, a: Math.random() * Math.PI * 2, col: elegir(COLORES_BOLA),
                 aparece: T_LUCES + 0.4 + h * 1.4 });
  }

  // Regalos alrededor de la base
  const COLORES_REGALO = [["#ef4444", "#a51f1f"], ["#3b82f6", "#1e40af"], ["#22c55e", "#15803d"],
                          ["#a855f7", "#6b21a8"], ["#f59e0b", "#b45309"], ["#ec4899", "#9d174d"],
                          ["#06b6d4", "#0e7490"]];
  const CINTAS = ["#ffd84a", "#ffffff", "#fca5a5", "#bbf7d0", "#f0abfc"];
  const regalos = [];
  for (let i = 0; i < 8; i++) {
    regalos.push({
      a: i / 8 * Math.PI * 2 + azar(-0.2, 0.2), d: azar(0.66, 0.8),
      w: azar(0.06, 0.09), h: azar(0.09, 0.14),
      col: COLORES_REGALO[i % COLORES_REGALO.length], cinta: elegir(CINTAS)
    });
  }

  // Copos de nieve: algunos lejanos (detrás del árbol) y otros cercanos (delante)
  const copos = [];
  function nuevoCopo(enCualquierAltura) {
    const cerca = Math.random() < 0.3;
    return {
      x0: Math.random() * W, y: enCualquierAltura ? Math.random() * H : -10,
      vy: cerca ? azar(40, 80) : azar(15, 40), amp: azar(5, 25),
      fase: Math.random() * 6.28, vf: azar(0.5, 1.5), cerca: cerca,
      ch: cerca ? "*" : (Math.random() < 0.5 ? "." : "·")
    };
  }

  // Corazones que suben cuando hay un saludo especial
  const corazones = [];
  let ultimoCorazon = 0;

  // ============================ Dibujo de cada parte ============================
  function dibujarNieve(dt) {
    for (const k of copos) {
      k.y += k.vy * dt; k.fase += k.vf * dt;
      if (k.y > H + 10) Object.assign(k, nuevoCopo(false));
      const x = k.x0 + Math.sin(k.fase) * k.amp;
      poner(Math.floor(x / cw), Math.floor(k.y / chH), k.ch,
            k.cerca ? NIEVE[11] : NIEVE[5], k.cerca ? 1000 : -2000, 0);
    }
  }

  // Aurora boreal: cortinas de color que ondulan en el cielo, detrás del árbol
  function dibujarAurora(tg) {
    const r0 = filaTitulo + filasBanner + 1, r1 = Math.floor(rows * 0.6);
    const alto = Math.max(6, r1 - r0);
    for (let c = 0; c < cols; c++) {
      const x = c / cols;
      const intensidad = 0.5 + 0.5 * Math.sin(x * 13 + tg * 0.8) * Math.sin(x * 4.1 - tg * 0.3);
      if (intensidad < 0.15) continue;
      const centro = r0 + alto * (0.45 + 0.25 * Math.sin(x * 3.1 + tg * 0.25) + 0.12 * Math.sin(x * 8.3 - tg * 0.4));
      const largo = alto * (0.28 + 0.14 * Math.sin(x * 5.7 + tg * 0.6));
      const tono = Math.round((150 + 130 * x + 40 * Math.sin(tg * 0.2)) / 10) * 10;
      for (let r = Math.floor(centro - largo); r <= Math.floor(centro); r++) {
        const f = (centro - r) / largo;                  // 0 abajo, 1 arriba
        const alfa = Math.round((0.05 + 0.45 * intensidad * (1 - f)) * 20) / 20;
        if (alfa <= 0.05) continue;
        const ch = (f < 0.3 && intensidad > 0.6) ? "|" : f < 0.65 ? ":" : ".";
        poner(c, r, ch, `hsla(${tono}, 90%, 62%, ${alfa})`, -1800, 0);
      }
    }
  }

  function dibujarSuelo(tg) {
    const marcas = ".,:;=+*";
    for (let c = 0; c < cols; c++) {
      const borde = filaSuelo + Math.round(1 + Math.sin(c * 0.12) * 1.2 + Math.sin(c * 0.05 + 1) * 1.5);
      for (let r = Math.max(0, borde); r < rows; r++) {
        const d = (r - borde) / Math.max(1, rows - borde);   // 0 arriba, 1 abajo
        const ruido = hash(c, r);
        // Destellos de colores en la nieve
        if (ruido > 0.985) {
          const b = 0.5 + 0.5 * Math.sin(tg * 3 + hash(c + 1, r) * 20);
          if (b > 0.45) {
            poner(c, r, "*", `hsl(${Math.floor(hash(r, c) * 12) * 30}, 90%, 68%)`, -1500, b > 0.85);
          }
          continue;
        }
        if (ruido > 0.35 + d * 0.6) continue;                 // más disperso cerca del horizonte
        const nivel = clip(d * 0.7 + ruido * 0.3, 0, 0.999);
        poner(c, r, marcas[Math.floor(nivel * marcas.length)],
              NIEVE[Math.floor(1 + nivel * 6)], -1500, 0);
      }
    }
  }

  function dibujarArbol(t) {
    const crecer = 1 - Math.pow(1 - clip(t / T_CRECER, 0, 1), 3);
    if (crecer <= 0) return crecer;
    const pasosH = Math.ceil(escala * CT / chH * 2.6);
    for (let i = 0; i <= pasosH; i++) {
      const h = i / pasosH;
      if (h > crecer) break;
      const r = radio(h);
      const u = h * PISOS - Math.min(PISOS - 1, Math.floor(h * PISOS));
      const verdes = VERDES[Math.min(3, Math.floor(h * 4))];
      const pasosA = Math.max(8, Math.ceil(2 * Math.PI * r * escala / cw * 1.7));
      for (let j = 0; j < pasosA; j++) {
        const a = j / pasosA * Math.PI * 2;
        const phi = a - rot;
        const nz = Math.sin(phi);           // cuánto mira hacia la cámara
        if (nz < -0.3) continue;            // cara trasera: no se ve
        const nx = Math.cos(phi);
        proyectar(r * Math.cos(a), h, r * Math.sin(a));
        const ruido = hash(i, j);
        // Puntas nevadas en el borde inferior de cada piso
        if (u < 0.07 && i > 0 && ruido > 0.55) { poner(P.c, P.r, "*", NIEVE[10], P.z, 0); continue; }
        // Luz que viene de delante y un poco de la izquierda
        const b = clip(0.15 + 0.55 * Math.max(0, nz * 0.75 - nx * 0.35 + 0.2) + 0.3 * ruido - 0.15 * u, 0, 0.999);
        poner(P.c, P.r, RAMPA[Math.floor(b * RAMPA.length)], verdes[Math.floor(b * 12)], P.z, 0);
      }
    }
    return crecer;
  }

  function dibujarTronco() {
    const rT = 0.055;
    const pasosA = Math.max(8, Math.ceil(2 * Math.PI * rT * escala / cw * 2));
    for (let y = -0.1; y <= 0.02; y += chH / escala / 2) {
      for (let j = 0; j < pasosA; j++) {
        const a = j / pasosA * Math.PI * 2;
        const nz = Math.sin(a - rot);
        if (nz < -0.2) continue;
        proyectar(rT * Math.cos(a), y, rT * Math.sin(a));
        const b = clip(0.3 + 0.6 * nz, 0, 0.999);
        poner(P.c, P.r, hash(j, 7) > 0.5 ? "|" : "#", MARRONES[Math.floor(b * 12)], P.z, 0);
      }
    }
  }

  // Dos guirnaldas en espiral: una dorada y otra de bastón de caramelo (rojo y blanco)
  function dibujarGuirnaldas(t, crecer) {
    const limite = Math.min(crecer, clip((t - T_GUIRNALDA) / 2.2, 0, 1) * 0.9);
    const N = 900;
    for (let g = 0; g < 2; g++) {
      for (let n = 0; n < N; n++) {
        const h = 0.03 + n / N * 0.87;
        if (h > limite) break;
        const a = h * 3.2 * Math.PI * 2 + 0.6 + g * Math.PI;
        const r = radio(h) * 1.03 + 0.004;
        const nz = Math.sin(a - rot);
        if (nz < -0.1) continue;
        proyectar(r * Math.cos(a), h, r * Math.sin(a));
        const vivo = nz > 0.4;
        let color;
        if (g === 0) color = vivo ? "#ffe08a" : "#9c7a22";
        else color = Math.floor(n / 7) % 2 ? (vivo ? "#ff4d4d" : "#9b1c1c") : (vivo ? "#ffffff" : "#8a94a6");
        poner(P.c, P.r, vivo ? "~" : "-", color, P.z + 0.001, 0);
      }
    }
  }

  function dibujarBolas(t, crecer) {
    for (const B of bolas) {
      if (t < B.aparece || B.h > crecer) continue;
      const nz = Math.sin(B.a - rot);
      if (nz < -0.1) continue;
      const r = radio(B.h) * 1.09;
      proyectar(r * Math.cos(B.a), B.h, r * Math.sin(B.a));
      poner(P.c, P.r, nz > 0.55 ? "@" : "O", nz > 0.2 ? B.col[0] : B.col[1], P.z + 0.012, nz > 0.5);
    }
  }

  function dibujarLuces(t, crecer) {
    let encendidas = 0;
    for (const L of luces) {
      if (t < L.aparece || L.h > crecer) continue;
      const nz = Math.sin(L.a - rot);
      if (nz < -0.1) continue;
      const aparicion = clip((t - L.aparece) * 4, 0, 1);
      const intensidad = (0.5 + 0.5 * Math.sin(t * L.vel + L.fase)) * aparicion;
      const r = radio(L.h) * 1.07;
      proyectar(r * Math.cos(L.a), L.h, r * Math.sin(L.a));
      const ch = intensidad > 0.8 ? "@" : intensidad > 0.55 ? "O" : intensidad > 0.3 ? "o" : ".";
      const alfa = (0.35 + 0.65 * intensidad).toFixed(1);
      poner(P.c, P.r, ch, `rgba(${L.rgb[0]},${L.rgb[1]},${L.rgb[2]},${alfa})`, P.z + 0.01, intensidad > 0.5);
      encendidas++;
    }
    return encendidas;
  }

  function dibujarRegalos(t) {
    regalos.forEach((g, idx) => {
      if (t < T_REGALOS + idx * 0.2) return;
      proyectar(g.d * Math.cos(g.a), -0.1 + g.h / 2, g.d * Math.sin(g.a));
      const z = P.z + 0.02, sx = P.sx, sy = P.sy;
      const hw = g.w * escala, hh = g.h / 2 * escala * CT;
      const c0 = Math.round((sx - hw) / cw), c1 = Math.round((sx + hw) / cw);
      const r0 = Math.round((sy - hh) / chH), r1 = Math.round((sy + hh) / chH) - 1;
      for (let r = r0; r <= r1; r++) {
        for (let c = c0; c <= c1; c++) {
          const u = ((c + 0.5) * cw - sx) / hw, v = ((r + 0.5) * chH - sy) / hh;
          const cu = Math.abs(u) < 0.16, cv = Math.abs(v) < 0.22;
          let ch, color = g.cinta;
          if (cu && cv) ch = "+";
          else if (cu) ch = "|";
          else if (cv) ch = "=";
          else {
            ch = (Math.abs(u) > 0.85 || Math.abs(v) > 0.8) ? "#" : "%";
            color = u < 0 ? g.col[0] : g.col[1];   // lado izquierdo iluminado
          }
          poner(c, r, ch, color, z, 0);
        }
      }
      // Lazo encima de la caja
      const cc = Math.round(sx / cw - 0.5);
      poner(cc - 1, r0 - 1, "\\", g.cinta, z, 0);
      poner(cc, r0 - 1, "o", g.cinta, z, 1);
      poner(cc + 1, r0 - 1, "/", g.cinta, z, 0);
    });
  }

  function dibujarEstrella(t) {
    if (t < T_ESTRELLA) return;
    const dt = t - T_ESTRELLA;
    const destello = Math.pow(clip(1 - dt / 1.2, 0, 1), 2);
    proyectar(0, 1.06, 0);
    const sx = P.sx, sy = P.sy;
    const R = escala * 0.075 * (1 + 0.6 * destello) * (1 + 0.05 * Math.sin(t * 3)) * clip(dt * 3, 0.05, 1);
    const giro = Math.max(0.25, Math.abs(Math.cos(t * 1.3)));   // gira sobre su eje
    const c0 = Math.floor((sx - R) / cw), c1 = Math.ceil((sx + R) / cw);
    const r0 = Math.floor((sy - R) / chH), r1 = Math.ceil((sy + R) / chH);
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        const dx = ((c + 0.5) * cw - sx) / giro, dy = (r + 0.5) * chH - sy;
        const dist = Math.hypot(dx, dy);
        const ang = Math.atan2(dy, dx) + Math.PI / 2;
        const borde = R * (0.42 + 0.58 * Math.pow(Math.abs(Math.cos(2.5 * ang)), 2.2));  // 5 puntas
        if (dist < borde) {
          const k = dist / borde;
          const ch = k < 0.35 ? "@" : k < 0.7 ? "#" : "*";
          const color = (destello > 0.1 && k < 0.8) ? "#ffffff" : k < 0.4 ? "#fff6c2" : "#ffd23f";
          poner(c, r, ch, color, 100, 1);
        }
      }
    }
    // Chispas de colores que orbitan alrededor de la estrella
    for (let k = 0; k < 6; k++) {
      const ang = t * 1.6 + k * Math.PI / 3;
      if (Math.sin(ang) < -0.2) continue;                  // por detrás de la estrella
      const tono = Math.round((k * 60 + t * 90) % 360 / 15) * 15;
      poner(Math.floor((sx + Math.cos(ang) * R * 1.9) / cw), Math.floor((sy + Math.sin(ang) * R * 0.35) / chH),
            k % 2 ? "+" : "*", `hsl(${tono}, 95%, 68%)`, 100, 1);
    }
    // Rayos del destello inicial
    if (destello > 0.02) {
      const largo = R * (1.5 + 4 * destello);
      const color = `rgba(255,240,200,${destello.toFixed(2)})`;
      for (let k = 0; k < 8; k++) {
        const ang = k * Math.PI / 4, ch = "-\\|/"[k % 4];
        for (let s = R * 1.1; s < largo; s += cw * 0.8) {
          poner(Math.floor((sx + Math.cos(ang) * s) / cw), Math.floor((sy + Math.sin(ang) * s) / chH), ch, color, 100, 1);
        }
      }
    }
  }

  function dibujarMensaje(t) {
    if (t < T_MENSAJE) return;
    const desplazamiento = Math.floor(t * 2);
    for (const cel of celdasBanner) {
      const linea = lineasBanner[cel.k];
      if (t < linea.t0) continue;
      const limite = linea.min + (t - linea.t0) * VEL_BANNER;
      if (cel.c > limite) continue;
      const frente = limite - cel.c < 2 && limite <= linea.max + 2;   // chispa donde se escribe
      const ch = frente ? "*" : cel.a > 0.85 ? "@" : cel.a > 0.6 ? "#" : cel.a > 0.4 ? "*" : "+";
      const paleta = (PARA && cel.k === textosTitulo.length - 1) ? PALETA_NOMBRE : PALETA_TITULO;
      const color = frente ? "#ffffff"
        : paleta[(Math.floor((cel.c + cel.r * 2) / 5) + desplazamiento) % paleta.length];
      poner(cel.c, cel.r, ch, color, 200, 1);
    }
    // Mensaje, firma y subtítulo, tecleados uno tras otro cuando termina el título
    if (t <= finBanner + 0.3) return;
    let quedan = Math.floor((t - finBanner - 0.3) * VEL_TECLEO);
    lineasTexto.forEach((linea, i) => {
      const letras = Array.from(linea.texto);
      const n = Math.min(letras.length, Math.max(0, quedan));
      quedan -= letras.length + 4;
      const c0 = Math.floor((cols - letras.length) / 2);
      for (let j = 0; j < n; j++) {
        if (letras[j] !== " ") poner(c0 + j, filaTitulo + filasBanner + 1 + i, letras[j], linea.color, 3000, 1);  // delante de la nieve
      }
    });
  }

  function dibujarCorazones(t, dt) {
    if (ESPECIAL && t > finTextos && t - ultimoCorazon > 0.3 && corazones.length < 40) {
      ultimoCorazon = t;
      corazones.push({ x: cx + azar(-0.8, 0.8) * escala, y: baseY + azar(-0.05, 0.12) * escala,
                       vy: azar(25, 55), amp: azar(6, 18), fase: azar(0, 6.28),
                       vida: 0, max: azar(4, 7), col: elegir(ROSAS) });
    }
    for (let i = corazones.length - 1; i >= 0; i--) {
      const k = corazones[i];
      k.vida += dt; k.y -= k.vy * dt;
      if (k.vida > k.max || k.y < 0) { corazones.splice(i, 1); continue; }
      const x = k.x + Math.sin(k.fase + k.vida * 2) * k.amp;
      poner(Math.floor(x / cw), Math.floor(k.y / chH), "♥", k.col, 500, 1);
    }
  }

  // Pasa la rejilla de caracteres a los dos lienzos
  function pintar() {
    ctx.clearRect(0, 0, W, H); gctx.clearRect(0, 0, W, H);
    ctx.font = tam + "px " + FUENTE; gctx.font = "bold " + tam + "px " + FUENTE;
    ctx.textBaseline = "top"; gctx.textBaseline = "top";
    let ultimo = null, ultimoG = null, letras = 0;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const i = r * cols + c, ch = bufCh[i];
        if (!ch) continue;
        letras++;
        const color = bufCol[i];
        if (color !== ultimo) { ctx.fillStyle = color; ultimo = color; }
        ctx.fillText(ch, c * cw, r * chH);
        if (bufBrillo[i]) {
          if (color !== ultimoG) { gctx.fillStyle = color; ultimoG = color; }
          gctx.fillText(ch, c * cw, r * chH);
        }
      }
    }
    return letras;
  }

  // ============================ Bucle principal (~60 fps) ============================
  let inicio = null, ultimoCuadro = performance.now(), fps = 60, arrastrando = false;

  function cuadro(ahora) {
    requestAnimationFrame(cuadro);
    const dt = (ahora - ultimoCuadro) / 1000;
    if (dt < 1 / 65) return;  // tope de 60 fps (con margen para el jitter)
    ultimoCuadro = ahora;
    fps = fps * 0.9 + (1 / dt) * 0.1;
    const paso = Math.min(dt, 0.1);
    const tg = ahora / 1000;

    if (!arrastrando) rot += VEL_GIRO * paso;
    cosR = Math.cos(rot); sinR = Math.sin(rot);

    bufCh.fill(""); bufZ.fill(-1e9); bufBrillo.fill(0);
    dibujarNieve(paso);
    dibujarAurora(tg);
    dibujarSuelo(tg);

    let encendidas = 0;
    if (inicio !== null) {
      const t = (ahora - inicio) / 1000;
      const crecer = dibujarArbol(t);
      dibujarTronco();
      dibujarGuirnaldas(t, crecer);
      dibujarBolas(t, crecer);
      encendidas = dibujarLuces(t, crecer);
      dibujarRegalos(t);
      dibujarEstrella(t);
      dibujarMensaje(t);
      dibujarCorazones(t, paso);
    }
    const letras = pintar();

    const grados = ((rot * 180 / Math.PI) % 360 + 360) % 360;
    hud.innerHTML = `<span class="vivo">●</span> arbol_navidad · ${Math.round(fps)} fps<br>` +
      `rotación ${grados.toFixed(1)}° · luces ${encendidas} · letras ${letras.toLocaleString("es-ES")}<br>` +
      `arrastra para girar el árbol`;
  }

  // ============================ Interacción (ratón y dedo) ============================
  let xAnterior = 0;
  window.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".boton-esquina, #capa, dialog, #spotify-caja")) return;
    arrastrando = true; xAnterior = e.clientX; document.body.classList.add("arrastrando");
  });
  window.addEventListener("pointermove", (e) => {
    if (!arrastrando) return;
    rot += (e.clientX - xAnterior) * 0.01; xAnterior = e.clientX;
  });
  const soltar = () => { arrastrando = false; document.body.classList.remove("arrastrando"); };
  window.addEventListener("pointerup", soltar);
  window.addEventListener("pointercancel", soltar);

  window.addEventListener("resize", medir);
  medir();
  for (let i = 0; i < NUM_COPOS; i++) copos.push(nuevoCopo(true));
  requestAnimationFrame(cuadro);

  // ============================ Capa inicial personalizada ============================
  const botonAbrir = document.getElementById("boton-abrir");
  if (PARA) {
    const texto = document.getElementById("capa-texto");
    const nombre = document.createElement("b");
    nombre.textContent = PARA;                       // textContent: el nombre nunca se interpreta como HTML
    texto.append("Un saludo especial para ", nombre, " ♥");
    texto.hidden = false;
    botonAbrir.textContent = "[ 🎁 Abrir mi regalo ]";
    document.title = "¡Feliz Navidad, " + PARA + "! 🎄";
  }

  // ============================ Crear un saludo especial ============================
  const dialogo = document.getElementById("dialogo");
  const botonCrear = document.getElementById("boton-crear");
  const inPara = document.getElementById("in-para"), inMsg = document.getElementById("in-msg"),
        inDe = document.getElementById("in-de");
  const btnCopiar = document.getElementById("btn-copiar"), btnVer = document.getElementById("btn-ver");
  const enlaceGenerado = document.getElementById("enlace-generado");
  if (PARA) botonCrear.textContent = "♥ Crea el tuyo";

  function enlaceSaludo() {
    const p = new URLSearchParams();
    if (inPara.value.trim()) p.set("para", inPara.value.trim());
    if (inMsg.value.trim()) p.set("msg", inMsg.value.trim());
    if (inDe.value.trim()) p.set("de", inDe.value.trim());
    const q = p.toString();
    return location.origin + location.pathname + (q ? "?" + q : "");
  }
  function actualizarEnlace() {
    const url = enlaceSaludo();
    btnVer.href = url; enlaceGenerado.textContent = url;
    btnCopiar.textContent = "Copiar enlace";
  }
  [inPara, inMsg, inDe].forEach((el) => el.addEventListener("input", actualizarEnlace));
  botonCrear.addEventListener("click", () => {
    if (typeof dialogo.showModal !== "function") return;
    actualizarEnlace(); dialogo.showModal(); inPara.focus();
  });
  btnCopiar.addEventListener("click", () => {
    const url = enlaceSaludo();
    const hecho = () => { btnCopiar.textContent = "¡Copiado! ♥"; };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(url).then(hecho, () => {});
    else {                                            // respaldo para páginas abiertas como archivo
      const temp = document.createElement("textarea");
      temp.value = url; dialogo.appendChild(temp); temp.select();
      try { document.execCommand("copy"); hecho(); } catch (err) { /* nada */ }
      temp.remove();
    }
  });

  // ============================ Música ============================
  // Dos fuentes posibles: el mp3 incrustado (<audio>) o el reproductor de Spotify.
  const audio = document.getElementById("musica");
  const cajaSpotify = document.getElementById("spotify-caja");
  let botonMusica = document.getElementById("boton-musica");
  let spotify = null, spotifyPendiente = false, spotifySonando = false;

  const sonando = () => audio ? !audio.paused : spotifySonando;

  function reproducir() {
    if (audio) audio.play().catch(() => {});
    else if (spotify) spotify.resume();
    else spotifyPendiente = true;          // sonará cuando el reproductor esté listo
  }
  function pausar() {
    if (audio) audio.pause();
    else if (spotify) spotify.pause();
    else spotifyPendiente = false;
  }
  function actualizarBotonMusica() {
    if (botonMusica) botonMusica.innerHTML = (sonando() ? "❚❚ " : "▶ ") + 'Last Christmas<span class="largo"> — Wham!</span>';
  }

  // Si Spotify no carga (sin internet, bloqueado, etc.), queda un enlace a YouTube
  function usarEnlace() {
    if (!cajaSpotify || !cajaSpotify.isConnected) return;
    const enlace = document.createElement("a");
    enlace.className = "boton-esquina control-musica"; enlace.target = "_blank"; enlace.rel = "noopener";
    enlace.href = cajaSpotify.dataset.enlace;
    enlace.textContent = "♪ Escuchar Last Christmas — Wham!";
    if (botonMusica) botonMusica.replaceWith(enlace);
    botonMusica = null;
    cajaSpotify.remove();
  }

  if (botonMusica) {
    botonMusica.addEventListener("click", () => {
      if (cajaSpotify) cajaSpotify.classList.add("visible");
      if (sonando()) pausar(); else reproducir();
    });
  }
  if (audio) {
    audio.volume = 0.7;
    audio.addEventListener("play", actualizarBotonMusica);
    audio.addEventListener("pause", actualizarBotonMusica);
  }
  if (cajaSpotify) {
    window.onSpotifyIframeApiReady = function (IFrameAPI) {
      const opciones = { uri: cajaSpotify.dataset.uri, width: "100%", height: 152 };
      IFrameAPI.createController(document.getElementById("spotify"), opciones, (control) => {
        spotify = control;
        control.addListener("playback_update", (e) => {
          spotifySonando = !e.data.isPaused;
          actualizarBotonMusica();
        });
        control.addListener("ready", () => { if (spotifyPendiente) control.play(); });
      });
    };
    const api = document.createElement("script");
    api.src = "https://open.spotify.com/embed/iframe-api/v1";
    api.async = true;
    api.onerror = usarEnlace;
    document.head.appendChild(api);
  }
  actualizarBotonMusica();

  botonAbrir.addEventListener("click", () => {
    document.getElementById("capa").classList.add("oculta");
    if (cajaSpotify) cajaSpotify.classList.add("visible");
    reproducir();
    if (inicio === null) inicio = performance.now();
  });
})();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Búsqueda de la música
# ---------------------------------------------------------------------------
def buscar_mp3(ruta_indicada=None):
    """Devuelve la ruta del mp3 a usar, o None si no hay ninguno."""
    # 1) Si se indicó una ruta, se usa esa
    if ruta_indicada:
        ruta = os.path.abspath(ruta_indicada)
        if os.path.isfile(ruta):
            return ruta
        print(f"⚠️  No encontré el archivo «{ruta_indicada}». Buscaré un .mp3 en la carpeta del script.")

    # 2) Si no, se busca en la carpeta del script (prioridad a "christmas")
    carpeta = os.path.dirname(os.path.abspath(__file__))
    candidatos = sorted(glob.glob(os.path.join(carpeta, "*.mp3")))
    if not candidatos:
        return None
    for ruta in candidatos:
        if "christmas" in os.path.basename(ruta).lower():
            return ruta
    return candidatos[0]


def construir_pagina(ruta_mp3, url_publica=None):
    """Genera el HTML final: con el mp3 incrustado en base64 si existe, o con Spotify si no.

    Si se da la URL pública, se añaden las etiquetas de vista previa para redes sociales.
    """
    if ruta_mp3:
        with open(ruta_mp3, "rb") as f:
            datos = base64.b64encode(f.read()).decode("ascii")
        audio = f'<audio id="musica" loop preload="auto" src="data:audio/mpeg;base64,{datos}"></audio>'
    else:
        # Sin mp3: reproductor de Spotify (con un enlace a YouTube de respaldo)
        audio = (f'<div id="spotify-caja" data-uri="{URI_SPOTIFY}" data-enlace="{ENLACE_YOUTUBE}">'
                 f'<div id="spotify"></div></div>')
    control = '<button id="boton-musica" class="boton-esquina control-musica">▶ Last Christmas — Wham!</button>'

    meta = ""
    if url_publica:
        url = html.escape(url_publica.rstrip("/") + "/", quote=True)
        meta = "\n".join([
            '<meta property="og:type" content="website">',
            '<meta property="og:title" content="¡Feliz Navidad! 🎄">',
            '<meta property="og:description" content="Un árbol de Navidad en 3D hecho solo con letras. Ábrelo y sube el volumen 🎶">',
            f'<meta property="og:url" content="{url}">',
            f'<meta property="og:image" content="{url}preview.png">',
            '<meta property="og:image:width" content="1200">',
            '<meta property="og:image:height" content="630">',
            '<meta name="twitter:card" content="summary_large_image">',
        ])

    pagina = (PLANTILLA_HTML.replace("__META__", meta)
              .replace("__CONTROL_MUSICA__", control)
              .replace("__AUDIO__", audio))
    return pagina.encode("utf-8")


# ---------------------------------------------------------------------------
# Servidor web
# ---------------------------------------------------------------------------
def buscar_puerto_libre(inicio=PUERTO_INICIAL, intentos=100):
    """Busca el primer puerto libre en 127.0.0.1 a partir de 'inicio'."""
    for puerto in range(inicio, inicio + intentos):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, puerto))
                return puerto
            except OSError:
                continue
    raise RuntimeError("No encontré ningún puerto libre. 😢")


def crear_manejador(pagina):
    """Crea la clase que responde a las peticiones con la página navideña."""

    class ManejadorNavidad(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            # Se ignora lo que va después de "?" (el saludo especial lo lee el navegador)
            if self.path.split("?", 1)[0] in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(pagina)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    self.wfile.write(pagina)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # el navegador cerró la conexión; no es un problema
            else:
                self.send_error(404, "No encontrado")  # el mensaje HTTP solo admite latin-1

        def log_message(self, formato, *args):
            pass  # silencia el registro de cada petición para dejar limpia la consola

    return ManejadorNavidad


def leer_argumentos():
    analizador = argparse.ArgumentParser(description="Árbol de Navidad ASCII en el navegador.")
    analizador.add_argument("mp3", nargs="?", help="ruta de la canción .mp3 (opcional)")
    analizador.add_argument("--exportar", metavar="ARCHIVO",
                            help="guarda la página en un .html independiente y termina")
    analizador.add_argument("--url", help="URL pública de la página, para la vista previa al compartir")
    analizador.add_argument("--con-mp3", action="store_true",
                            help="al exportar, incluye la canción dentro del .html")
    return analizador.parse_args()


def main():
    # En algunas consolas de Windows los emojis no se pueden mostrar: así no falla
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    args = leer_argumentos()

    # Modo exportar: solo genera el archivo .html
    if args.exportar:
        ruta_mp3 = buscar_mp3(args.mp3) if args.con_mp3 else None
        if args.con_mp3 and not ruta_mp3:
            print("🔇 No encontré ningún .mp3: la página usará el reproductor de Spotify.")
        with open(args.exportar, "wb") as f:
            f.write(construir_pagina(ruta_mp3, args.url))
        tam_mb = os.path.getsize(args.exportar) / (1024 * 1024)
        print(f"🎁 Página guardada en {args.exportar} ({tam_mb:.2f} MB)")
        return

    print("🎄 Preparando el árbol ASCII...")

    ruta_mp3 = buscar_mp3(args.mp3)
    if ruta_mp3:
        tam_mb = os.path.getsize(ruta_mp3) / (1024 * 1024)
        print(f"🎵 Música encontrada: {os.path.basename(ruta_mp3)} ({tam_mb:.1f} MB)")
    else:
        print("🔇 No encontré ninguna canción .mp3, ¡pero la Navidad sigue en pie!")
        print("   Pon un archivo .mp3 junto a este script (mejor si su nombre contiene «christmas»),")
        print('   o pásalo como argumento:  python feliz_navidad_ascii.py "ruta/cancion.mp3"')
        print("   Mientras tanto, la canción sonará desde el reproductor de Spotify. 🎶")

    pagina = construir_pagina(ruta_mp3)
    puerto = buscar_puerto_libre()
    url = f"http://{HOST}:{puerto}/"

    servidor = http.server.ThreadingHTTPServer((HOST, puerto), crear_manejador(pagina))
    servidor.daemon_threads = True

    print(f"✨ Servidor navideño listo en {url}")
    print(f"   Saludo especial: {url}?para=Nombre")
    print("   Pulsa Ctrl+C para cerrarlo.")

    # Abre el navegador un instante después de arrancar el servidor
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n🎅 Cerrando el servidor... ¡Feliz Navidad y próspero Año Nuevo!")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
