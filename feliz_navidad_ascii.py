#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
feliz_navidad_ascii.py — Árbol de Navidad 3D hecho con caracteres ASCII, en el navegador.

Uso:
    python feliz_navidad_ascii.py                        # busca un .mp3 en la carpeta del script
    python feliz_navidad_ascii.py "ruta/cancion.mp3"     # usa la canción indicada

Qué hace:
    * Levanta un servidor local en 127.0.0.1, en el primer puerto libre a partir del 8000,
      y abre el navegador automáticamente.
    * La página dibuja, letra a letra, un árbol 3D que gira: crece desde abajo, se
      llena de luces que parpadean, se enciende la estrella con un destello, aparecen los
      regalos y finalmente se escribe "¡Feliz Navidad!" en grande, también con letras.
    * Nieve ASCII cayendo y un contador con rotación, luces, letras y fps.
    * Arrastra con el ratón para girar el árbol a mano.
    * Si encuentra un .mp3 (con prioridad para uno cuyo nombre contenga "christmas"),
      lo incrusta como música de fondo. Si no hay mp3, muestra el reproductor de Spotify
      con la canción (así la página se puede publicar sin subir el archivo).
    * Ctrl+C cierra el servidor.

Requisitos:
    Python 3.8 o superior. Solo librería estándar.
"""

import base64
import glob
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
# Los marcadores __AUDIO__ y __CONTROL_MUSICA__ se sustituyen al arrancar.
# ---------------------------------------------------------------------------
PLANTILLA_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>¡Feliz Navidad! — Árbol ASCII</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Mountains+of+Christmas:wght@700&display=swap" rel="stylesheet">
<style>
  * { box-sizing: border-box; }
  html, body {
    margin: 0; height: 100%; overflow: hidden; color: #cbd5e1;
    font-family: "Cascadia Mono", Consolas, Menlo, "DejaVu Sans Mono", monospace;
    background: radial-gradient(ellipse at 50% 35%, #0e1a33 0%, #070b16 55%, #03050a 100%);
    user-select: none; cursor: grab;
  }
  body.arrastrando { cursor: grabbing; }

  /* Dos lienzos: el arte ASCII y una copia difuminada que hace de "resplandor" */
  canvas { position: fixed; inset: 0; width: 100%; height: 100%; }
  #brillo {
    pointer-events: none; mix-blend-mode: screen; opacity: .9;
    filter: blur(6px) saturate(1.5);
  }

  /* Panel de estado, abajo a la izquierda */
  #hud {
    position: fixed; left: 12px; bottom: 10px; z-index: 10;
    font-size: 12px; line-height: 1.5; color: #8b9bb4;
    background: rgba(3, 5, 10, .55); padding: 6px 10px; border-radius: 6px;
    border: 1px solid rgba(148, 163, 184, .18); pointer-events: none;
  }
  #hud .vivo { color: #4ade80; }

  /* Control de música, arriba a la derecha */
  .control-musica {
    position: fixed; top: 12px; right: 12px; z-index: 10;
    background: rgba(3, 5, 10, .6); color: #e2e8f0; font: inherit; font-size: 13px;
    border: 1px solid rgba(148, 163, 184, .3); border-radius: 6px;
    padding: 7px 12px; cursor: pointer; text-decoration: none;
  }
  .control-musica:hover { border-color: #ffd23f; color: #ffd23f; }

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
    display: flex; align-items: center; justify-content: center;
    background: rgba(3, 5, 10, .7); transition: opacity .7s ease;
  }
  #capa.oculta { opacity: 0; pointer-events: none; }
  #boton-abrir {
    font: inherit; font-size: clamp(1.1rem, 2.6vw, 1.6rem); cursor: pointer;
    color: #ffd23f; background: #070b16; padding: 16px 30px; border-radius: 8px;
    border: 2px solid #ffd23f; box-shadow: 0 0 25px rgba(255, 210, 63, .35);
    animation: latido 1.6s ease-in-out infinite;
  }
  #boton-abrir:hover { color: #070b16; background: #ffd23f; }
  @keyframes latido { 50% { box-shadow: 0 0 45px rgba(255, 210, 63, .7); } }
</style>
</head>
<body>
  <canvas id="arte"></canvas>
  <canvas id="brillo"></canvas>

  <div id="hud"></div>
  __CONTROL_MUSICA__

  <div id="capa"><button id="boton-abrir">[ 🎄 Abrir la Navidad ]</button></div>

  __AUDIO__

<script>
(function () {
  "use strict";

  // ============================ Configuración ============================
  const RAMPA = ".,:;=+*#%@";              // de menos a más "tinta"
  const FUENTE = '"Cascadia Mono", Consolas, Menlo, "DejaVu Sans Mono", monospace';
  const R_MAX = 0.6;                        // radio de la base del árbol (alto = 1)
  const PISOS = 5;                          // pisos de ramas
  const INCLINACION = 0.2;                  // la cámara mira un poco desde arriba
  const ST = Math.sin(INCLINACION), CT = Math.cos(INCLINACION);
  const NUM_LUCES = 170;
  const NUM_COPOS = 240;
  const VEL_GIRO = 0.55;                    // radianes por segundo

  // Línea de tiempo (segundos desde que se pulsa el botón)
  const T_CRECER = 3.2, T_GUIRNALDA = 2.4, T_LUCES = 3.0,
        T_REGALOS = 4.6, T_ESTRELLA = 6.2, T_MENSAJE = 7.2;

  const azar = (a, b) => a + Math.random() * (b - a);
  const clip = (v, a, b) => Math.max(a, Math.min(b, v));
  const elegir = (lista) => lista[Math.floor(Math.random() * lista.length)];
  // Ruido fijo (siempre da el mismo valor para la misma celda): textura de agujas
  function hash(i, j) { const x = Math.sin(i * 127.1 + j * 311.7) * 43758.5453; return x - Math.floor(x); }

  // Paletas precalculadas (menos cadenas distintas = dibujo más rápido)
  const VERDES = [], MARRONES = [], NIEVE = [];
  for (let k = 0; k < 12; k++) {
    VERDES.push(`hsl(${118 + k * 2}, ${50 + k * 2}%, ${10 + k * 4.6}%)`);
    MARRONES.push(`hsl(26, 45%, ${12 + k * 3}%)`);
    NIEVE.push(`rgba(225, 236, 255, ${(0.15 + k * 0.07).toFixed(2)})`);
  }

  // ============================ Lienzos ============================
  const lienzo = document.getElementById("arte");
  const ctx = lienzo.getContext("2d");
  const brillo = document.getElementById("brillo");
  const gctx = brillo.getContext("2d");
  const hud = document.getElementById("hud");

  let W, H, tam, cw, chH, cols, rows;
  let bufCh, bufCol, bufZ, bufBrillo;       // "pantalla" de caracteres con z-buffer
  let escala, cx, baseY, filaSuelo, filasBanner;
  let celdasBanner = [], bannerMin = 0, bannerMax = 0;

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

    // Distribución vertical: mensaje arriba, árbol en el centro, suelo abajo
    filasBanner = clip(Math.round(rows * 0.17), 8, 16);
    const arriba = (filasBanner + 3.5) * chH;
    escala = Math.min((H * 0.8 - arriba) / 1.18, W * 0.7);
    cx = W / 2;
    baseY = arriba + escala * 1.1;
    filaSuelo = Math.floor((baseY + (0.1 * CT - 0.85 * ST) * escala) / chH);

    construirBanner();
  }

  // Escribe "¡Feliz Navidad!" en un lienzo oculto y lo convierte en celdas ASCII
  function construirBanner() {
    celdasBanner = []; bannerMin = cols; bannerMax = 0;
    const alto = Math.ceil(filasBanner * chH), ancho = Math.ceil(W);
    const oc = document.createElement("canvas");
    oc.width = ancho; oc.height = alto;
    const o = oc.getContext("2d");
    const texto = "¡Feliz Navidad!";
    let fs = alto * 0.95;
    // Letra gruesa: en ASCII se lee mucho mejor que una cursiva fina
    const fuente = (f) => `900 ${f}px "Arial Black", "Segoe UI Black", Impact, sans-serif`;
    o.font = fuente(fs);
    const m = o.measureText(texto).width;
    if (m > ancho * 0.92) { fs *= ancho * 0.92 / m; o.font = fuente(fs); }
    o.fillStyle = "#fff"; o.textAlign = "center"; o.textBaseline = "middle";
    o.fillText(texto, ancho / 2, alto * 0.55);

    const datos = o.getImageData(0, 0, ancho, alto).data;
    const muestras = [[.3, .3], [.7, .3], [.3, .7], [.7, .7]];
    for (let r = 0; r < filasBanner; r++) {
      for (let c = 0; c < cols; c++) {
        let s = 0;
        for (const [fx, fy] of muestras) {
          const x = Math.floor((c + fx) * cw), y = Math.floor((r + fy) * chH);
          if (x < ancho && y < alto) s += datos[(y * ancho + x) * 4 + 3];
        }
        s /= 4 * 255;
        if (s > 0.2) {
          celdasBanner.push({ c: c, r: r + 1, a: s });
          bannerMin = Math.min(bannerMin, c); bannerMax = Math.max(bannerMax, c);
        }
      }
    }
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
  const COLORES_LUZ = [[255, 59, 59], [255, 210, 63], [74, 168, 255], [255, 106, 213], [255, 255, 255], [120, 255, 120]];
  const luces = [];
  for (let i = 0; i < NUM_LUCES; i++) {
    const h = clip(1 - Math.sqrt(Math.random()), 0.03, 0.93);
    luces.push({
      h: h, a: Math.random() * Math.PI * 2, rgb: elegir(COLORES_LUZ),
      vel: azar(1.5, 4.5), fase: Math.random() * Math.PI * 2,
      aparece: T_LUCES + h * 1.6 + Math.random() * 0.4
    });
  }

  // Regalos alrededor de la base
  const COLORES_REGALO = [["#ef4444", "#a51f1f"], ["#3b82f6", "#1e40af"], ["#22c55e", "#15803d"],
                          ["#a855f7", "#6b21a8"], ["#f59e0b", "#b45309"], ["#ec4899", "#9d174d"]];
  const CINTAS = ["#ffd84a", "#ffffff", "#fca5a5", "#bbf7d0"];
  const regalos = [];
  for (let i = 0; i < 7; i++) {
    regalos.push({
      a: i / 7 * Math.PI * 2 + azar(-0.2, 0.2), d: azar(0.66, 0.8),
      w: azar(0.06, 0.09), h: azar(0.09, 0.14),
      col: elegir(COLORES_REGALO), cinta: elegir(CINTAS)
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

  function dibujarSuelo() {
    const marcas = ".,:;=+*";
    for (let c = 0; c < cols; c++) {
      const borde = filaSuelo + Math.round(1 + Math.sin(c * 0.12) * 1.2 + Math.sin(c * 0.05 + 1) * 1.5);
      for (let r = Math.max(0, borde); r < rows; r++) {
        const d = (r - borde) / Math.max(1, rows - borde);   // 0 arriba, 1 abajo
        const ruido = hash(c, r);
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
        poner(P.c, P.r, RAMPA[Math.floor(b * RAMPA.length)], VERDES[Math.floor(b * 12)], P.z, 0);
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

  function dibujarGuirnalda(t, crecer) {
    const limite = Math.min(crecer, clip((t - T_GUIRNALDA) / 2.2, 0, 1) * 0.9);
    const N = 900;
    for (let n = 0; n < N; n++) {
      const h = 0.03 + n / N * 0.87;
      if (h > limite) break;
      const a = h * 3.2 * Math.PI * 2 + 0.6;          // espiral de 3 vueltas
      const r = radio(h) * 1.03 + 0.004;
      const nz = Math.sin(a - rot);
      if (nz < -0.1) continue;
      proyectar(r * Math.cos(a), h, r * Math.sin(a));
      const vivo = nz > 0.4;
      poner(P.c, P.r, vivo ? "~" : "-", vivo ? "#ffe08a" : "#9c7a22", P.z + 0.001, 0);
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

  const ANIO = new Date().getMonth() >= 9 ? new Date().getFullYear() + 1 : new Date().getFullYear();
  const SUBTITULO = "*  " + Array.from("y próspero " + ANIO).join(" ") + "  *";
  const PALETA_MENSAJE = ["#ff3b3b", "#ffd23f", "#34d058"];

  function dibujarMensaje(t) {
    if (t < T_MENSAJE) return;
    const velocidad = 45;                                   // columnas por segundo
    const limite = bannerMin + (t - T_MENSAJE) * velocidad;
    const desplazamiento = Math.floor(t * 2);
    for (const cel of celdasBanner) {
      if (cel.c > limite) continue;
      const frente = limite - cel.c < 2;                    // chispa donde se va escribiendo
      const ch = frente ? "*" : cel.a > 0.85 ? "@" : cel.a > 0.6 ? "#" : cel.a > 0.4 ? "*" : "+";
      const color = frente ? "#ffffff"
        : PALETA_MENSAJE[(Math.floor((cel.c + cel.r * 2) / 5) + desplazamiento) % 3];
      poner(cel.c, cel.r, ch, color, 200, 1);
    }
    // Subtítulo que se teclea cuando termina el título
    const tFin = T_MENSAJE + (bannerMax - bannerMin) / velocidad + 0.3;
    if (t > tFin) {
      const n = Math.min(SUBTITULO.length, Math.floor((t - tFin) * 14));
      const c0 = Math.floor((cols - SUBTITULO.length) / 2);
      for (let i = 0; i < n; i++) {
        if (SUBTITULO[i] !== " ") poner(c0 + i, filasBanner + 1, SUBTITULO[i], "#ffe9a8", 200, 1);
      }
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

  // ============================ Bucle principal (~30 fps) ============================
  let inicio = null, ultimoCuadro = performance.now(), fps = 30, arrastrando = false;

  function cuadro(ahora) {
    requestAnimationFrame(cuadro);
    const dt = (ahora - ultimoCuadro) / 1000;
    if (dt < 1 / 31) return;
    ultimoCuadro = ahora;
    fps = fps * 0.9 + (1 / dt) * 0.1;

    if (!arrastrando) rot += VEL_GIRO * Math.min(dt, 0.1);
    cosR = Math.cos(rot); sinR = Math.sin(rot);

    bufCh.fill(""); bufZ.fill(-1e9); bufBrillo.fill(0);
    dibujarNieve(Math.min(dt, 0.1));
    dibujarSuelo();

    let encendidas = 0;
    if (inicio !== null) {
      const t = (ahora - inicio) / 1000;
      const crecer = dibujarArbol(t);
      dibujarTronco();
      dibujarGuirnalda(t, crecer);
      encendidas = dibujarLuces(t, crecer);
      dibujarRegalos(t);
      dibujarEstrella(t);
      dibujarMensaje(t);
    }
    const letras = pintar();

    const grados = ((rot * 180 / Math.PI) % 360 + 360) % 360;
    hud.innerHTML = `<span class="vivo">●</span> arbol_navidad · ${Math.round(fps)} fps<br>` +
      `rotación ${grados.toFixed(1)}° · luces ${encendidas} · letras ${letras.toLocaleString("es-ES")}<br>` +
      `arrastra para girar el árbol`;
  }

  // ============================ Interacción ============================
  let xAnterior = 0;
  window.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".control-musica, #capa")) return;
    arrastrando = true; xAnterior = e.clientX; document.body.classList.add("arrastrando");
  });
  window.addEventListener("pointermove", (e) => {
    if (!arrastrando) return;
    rot += (e.clientX - xAnterior) * 0.01; xAnterior = e.clientX;
  });
  window.addEventListener("pointerup", () => { arrastrando = false; document.body.classList.remove("arrastrando"); });

  window.addEventListener("resize", medir);
  medir();
  for (let i = 0; i < NUM_COPOS; i++) copos.push(nuevoCopo(true));
  // Cuando la fuente navideña termine de cargar, se rehace el título
  if (document.fonts && document.fonts.load) {
    document.fonts.load('700 40px "Mountains of Christmas"').then(construirBanner).catch(() => {});
  }
  requestAnimationFrame(cuadro);

  // ============================ Música y capa inicial ============================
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
    if (botonMusica) botonMusica.textContent = (sonando() ? "❚❚ " : "▶ ") + "Last Christmas — Wham!";
  }

  // Si Spotify no carga (sin internet, bloqueado, etc.), queda un enlace a YouTube
  function usarEnlace() {
    if (!cajaSpotify || !cajaSpotify.isConnected) return;
    const enlace = document.createElement("a");
    enlace.className = "control-musica"; enlace.target = "_blank"; enlace.rel = "noopener";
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

  document.getElementById("boton-abrir").addEventListener("click", () => {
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
def buscar_mp3():
    """Devuelve la ruta del mp3 a usar, o None si no hay ninguno."""
    # 1) Si se pasó una ruta como argumento, se usa esa
    if len(sys.argv) > 1:
        ruta = os.path.abspath(sys.argv[1])
        if os.path.isfile(ruta):
            return ruta
        print(f"⚠️  No encontré el archivo «{sys.argv[1]}». Buscaré un .mp3 en la carpeta del script.")

    # 2) Si no, se busca en la carpeta del script (prioridad a "christmas")
    carpeta = os.path.dirname(os.path.abspath(__file__))
    candidatos = sorted(glob.glob(os.path.join(carpeta, "*.mp3")))
    if not candidatos:
        return None
    for ruta in candidatos:
        if "christmas" in os.path.basename(ruta).lower():
            return ruta
    return candidatos[0]


def construir_pagina(ruta_mp3):
    """Genera el HTML final, con el mp3 incrustado en base64 si existe."""
    if ruta_mp3:
        with open(ruta_mp3, "rb") as f:
            datos = base64.b64encode(f.read()).decode("ascii")
        audio = f'<audio id="musica" loop preload="auto" src="data:audio/mpeg;base64,{datos}"></audio>'
        control = '<button id="boton-musica" class="control-musica">▶ Last Christmas — Wham!</button>'
    else:
        # Sin mp3: reproductor de Spotify (con un enlace a YouTube de respaldo)
        audio = (f'<div id="spotify-caja" data-uri="{URI_SPOTIFY}" data-enlace="{ENLACE_YOUTUBE}">'
                 f'<div id="spotify"></div></div>')
        control = '<button id="boton-musica" class="control-musica">▶ Last Christmas — Wham!</button>'
    html = PLANTILLA_HTML.replace("__CONTROL_MUSICA__", control).replace("__AUDIO__", audio)
    return html.encode("utf-8")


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
            if self.path in ("/", "/index.html"):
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


def main():
    # En algunas consolas de Windows los emojis no se pueden mostrar: así no falla
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    print("🎄 Preparando el árbol ASCII...")

    ruta_mp3 = buscar_mp3()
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
