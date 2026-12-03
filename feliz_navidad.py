#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
feliz_navidad.py — Una página web navideña servida desde Python.

Uso:
    python feliz_navidad.py                         # busca un .mp3 en la carpeta del script
    python feliz_navidad.py "ruta/cancion.mp3"      # usa la canción indicada

Qué hace:
    * Levanta un servidor local en 127.0.0.1, en el primer puerto libre a partir del 8000.
    * Abre el navegador automáticamente con la página navideña:
      nieve animada, título brillante y regalos que caen y se pueden abrir con un clic.
    * Si encuentra un .mp3 (con prioridad para uno cuyo nombre contenga "christmas"),
      lo incrusta en la página como música de fondo en bucle.
    * Pulsa Ctrl+C en la consola para cerrar el servidor.

Requisitos:
    Python 3.8 o superior. Solo usa la librería estándar.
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


# ---------------------------------------------------------------------------
# Plantilla HTML (con CSS y JavaScript incluidos).
# Los marcadores __AUDIO__ y __CONTROL_MUSICA__ se sustituyen al arrancar.
# ---------------------------------------------------------------------------
PLANTILLA_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>¡Feliz Navidad!</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Mountains+of+Christmas:wght@700&display=swap" rel="stylesheet">
<style>
  /* ---------- Base y cielo nocturno ---------- */
  * { box-sizing: border-box; }
  html, body {
    margin: 0; height: 100%; overflow: hidden;
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    color: #fff;
    background: linear-gradient(to bottom, #020617 0%, #0b1d4a 45%, #1e3a8a 100%);
    user-select: none;
  }

  /* ---------- Nieve (canvas por encima de todo, pero sin bloquear clics) ---------- */
  #nieve {
    position: fixed; inset: 0; width: 100%; height: 100%;
    pointer-events: none; z-index: 20;
  }

  /* ---------- Título y subtítulo ---------- */
  .cabecera {
    position: relative; z-index: 10; text-align: center; margin-top: 8vh;
    pointer-events: none;
  }
  h1 {
    font-family: "Mountains of Christmas", cursive;
    font-size: clamp(3rem, 11vw, 8rem);
    margin: 0; line-height: 1;
    animation: brillo 3s ease-in-out infinite alternate;
  }
  /* Brillo que alterna entre rojo/dorado y verde */
  @keyframes brillo {
    0% {
      color: #fff7d6;
      text-shadow: 0 0 10px #ff3b3b, 0 0 25px #ffcc33, 0 0 50px #ff3b3b, 0 0 80px #ffcc33;
    }
    100% {
      color: #f0fff4;
      text-shadow: 0 0 10px #22c55e, 0 0 25px #4ade80, 0 0 50px #16a34a, 0 0 80px #22c55e;
    }
  }
  .subtitulo {
    font-size: clamp(1rem, 2.6vw, 1.5rem); margin-top: .6rem; opacity: .9;
    text-shadow: 0 2px 6px rgba(0,0,0,.6);
  }

  /* ---------- Suelo nevado ---------- */
  .suelo {
    position: fixed; left: -5%; right: -5%; bottom: 0; height: 80px; z-index: 2;
    background: linear-gradient(to bottom, #ffffff 0%, #e2ecf7 60%, #c9d8ea 100%);
    border-radius: 50% 50% 0 0 / 40px 40px 0 0;
    box-shadow: 0 -6px 25px rgba(255,255,255,.35);
  }

  /* ---------- Contador (arriba a la izquierda) ---------- */
  #contador {
    position: fixed; top: 14px; left: 14px; z-index: 30;
    background: rgba(0,0,0,.35); border: 1px solid rgba(255,255,255,.25);
    padding: 8px 14px; border-radius: 999px; font-weight: 600;
    backdrop-filter: blur(4px);
  }

  /* ---------- Control de música (arriba a la derecha) ---------- */
  .control-musica {
    position: fixed; top: 14px; right: 14px; z-index: 30;
    background: rgba(0,0,0,.35); border: 1px solid rgba(255,255,255,.25);
    color: #fff; padding: 8px 14px; border-radius: 999px; font: inherit; font-weight: 600;
    cursor: pointer; text-decoration: none; backdrop-filter: blur(4px);
    transition: background .2s;
  }
  .control-musica:hover { background: rgba(185,28,28,.55); }

  /* ---------- Regalos hechos solo con CSS ---------- */
  .regalo {
    position: fixed; z-index: 5; cursor: pointer;
    width: var(--ancho); height: calc(var(--ancho) * .85);
    transform: translateX(-50%);
    /* Transición que rebota al llegar al suelo */
    transition: bottom 1.4s cubic-bezier(.34, 1.56, .64, 1),
                transform .35s ease, opacity .35s ease;
  }
  .regalo:hover { filter: brightness(1.12); }
  /* Caja: color al azar mediante la variable --color */
  .regalo .caja {
    position: absolute; left: 0; right: 0; bottom: 0; height: 78%;
    background: var(--color); border-radius: 4px;
    box-shadow: inset -8px -8px 0 rgba(0,0,0,.15), 0 4px 8px rgba(0,0,0,.35);
    overflow: hidden;
  }
  /* Cinta vertical */
  .regalo .caja::before {
    content: ""; position: absolute; top: 0; bottom: 0; left: 50%;
    width: 18%; transform: translateX(-50%); background: var(--cinta);
  }
  /* Cinta horizontal */
  .regalo .caja::after {
    content: ""; position: absolute; left: 0; right: 0; top: 50%;
    height: 18%; transform: translateY(-50%); background: var(--cinta);
  }
  /* Tapa (un poco más ancha que la caja) */
  .regalo .tapa {
    position: absolute; left: -6%; right: -6%; bottom: 74%; height: 22%;
    background: var(--color); border-radius: 4px;
    box-shadow: inset 0 -5px 0 rgba(0,0,0,.2), 0 2px 4px rgba(0,0,0,.3);
  }
  .regalo .tapa::before {          /* cinta de la tapa */
    content: ""; position: absolute; top: 0; bottom: 0; left: 50%;
    width: 17%; transform: translateX(-50%); background: var(--cinta);
  }
  /* Lazo: dos lazadas y un nudo */
  .regalo .lazo {
    position: absolute; left: 50%; bottom: 94%; width: 0; height: 0;
  }
  .regalo .lazo::before, .regalo .lazo::after {
    content: ""; position: absolute; bottom: 0;
    width: calc(var(--ancho) * .32); height: calc(var(--ancho) * .22);
    border: calc(var(--ancho) * .06) solid var(--cinta);
    border-radius: 50%;
  }
  .regalo .lazo::before { right: -2px; transform: rotate(-25deg); transform-origin: right bottom; }
  .regalo .lazo::after  { left: -2px;  transform: rotate(25deg);  transform-origin: left bottom; }
  /* Al abrirlo: se agranda y desaparece */
  .regalo.abriendo {
    transform: translateX(-50%) scale(1.7);
    opacity: 0; pointer-events: none;
  }

  /* ---------- Sorpresa que sale flotando ---------- */
  .sorpresa {
    position: fixed; z-index: 25; font-size: 3rem; pointer-events: none;
    transform: translate(-50%, 0);
    animation: flotar 1.8s ease-out forwards;
  }
  @keyframes flotar {
    0%   { transform: translate(-50%, 0) scale(.4); opacity: 0; }
    15%  { transform: translate(-50%, -30px) scale(1.3); opacity: 1; }
    100% { transform: translate(-50%, -220px) scale(1); opacity: 0; }
  }

  /* ---------- Capa inicial (necesaria por el bloqueo de autoplay) ---------- */
  #capa {
    position: fixed; inset: 0; z-index: 100;
    display: flex; align-items: center; justify-content: center;
    background: rgba(2, 6, 23, .75); backdrop-filter: blur(3px);
    transition: opacity .6s ease;
  }
  #capa.oculta { opacity: 0; pointer-events: none; }
  #boton-abrir {
    font-family: "Mountains of Christmas", cursive; font-weight: 700;
    font-size: clamp(1.6rem, 4vw, 2.4rem);
    padding: 18px 36px; border-radius: 999px; cursor: pointer;
    color: #fff; background: linear-gradient(135deg, #b91c1c, #dc2626);
    border: 3px solid #fde68a;
    box-shadow: 0 0 25px rgba(250, 204, 21, .6), 0 8px 20px rgba(0,0,0,.4);
    animation: latido 1.6s ease-in-out infinite;
  }
  #boton-abrir:hover { background: linear-gradient(135deg, #15803d, #16a34a); }
  @keyframes latido { 50% { transform: scale(1.06); } }
</style>
</head>
<body>
  <canvas id="nieve"></canvas>

  <div id="contador">🎁 0 regalos</div>
  __CONTROL_MUSICA__

  <div class="cabecera">
    <h1>¡Feliz Navidad!</h1>
    <div class="subtitulo">Haz clic en los regalos para abrirlos 🎁</div>
  </div>

  <div class="suelo"></div>

  <div id="capa"><button id="boton-abrir">🎄 Abrir la Navidad</button></div>

  __AUDIO__

<script>
(function () {
  "use strict";

  // ======================= Nieve animada en canvas =======================
  const lienzo = document.getElementById("nieve");
  const ctx = lienzo.getContext("2d");
  const NUM_COPOS = 180;
  let copos = [];

  function ajustarLienzo() {
    lienzo.width = window.innerWidth;
    lienzo.height = window.innerHeight;
  }

  // Crea un copo con tamaño, velocidad y vaivén al azar
  function nuevoCopo(enCualquierAltura) {
    return {
      x: Math.random() * lienzo.width,
      y: enCualquierAltura ? Math.random() * lienzo.height : -10,
      r: 1 + Math.random() * 3.5,              // radio
      vy: 0.4 + Math.random() * 1.6,           // velocidad de caída
      amplitud: 0.3 + Math.random() * 1.2,     // vaivén lateral
      fase: Math.random() * Math.PI * 2,
      vFase: 0.005 + Math.random() * 0.02,
      alfa: 0.5 + Math.random() * 0.5
    };
  }

  function iniciarNieve() {
    ajustarLienzo();
    copos = [];
    for (let i = 0; i < NUM_COPOS; i++) copos.push(nuevoCopo(true));
  }

  function dibujarNieve() {
    ctx.clearRect(0, 0, lienzo.width, lienzo.height);
    for (const c of copos) {
      c.fase += c.vFase;
      c.y += c.vy;
      c.x += Math.sin(c.fase) * c.amplitud;
      // Si sale de la pantalla, vuelve a aparecer arriba
      if (c.y > lienzo.height + 10) Object.assign(c, nuevoCopo(false));
      if (c.x < -10) c.x = lienzo.width + 10;
      if (c.x > lienzo.width + 10) c.x = -10;

      ctx.beginPath();
      ctx.arc(c.x, c.y, c.r, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(255,255,255," + c.alfa + ")";
      ctx.fill();
    }
    requestAnimationFrame(dibujarNieve);
  }

  window.addEventListener("resize", ajustarLienzo);
  iniciarNieve();
  dibujarNieve();

  // ============================ Regalos ============================
  const MAX_REGALOS = 45;
  const ALTURA_SUELO = 55;   // píxeles desde abajo donde se posan los regalos
  const SORPRESAS = ["⭐","🎄","🧸","🍪","🎅","❄️","🔔","🍫","🚂","💝","🦌"];
  const CINTAS = ["#fde68a", "#facc15", "#ffffff", "#fca5a5", "#bbf7d0"];
  const contador = document.getElementById("contador");
  const regalos = [];   // del más antiguo al más nuevo
  let intervaloRegalos = null;

  const azar = (min, max) => min + Math.random() * (max - min);
  const elegir = (lista) => lista[Math.floor(Math.random() * lista.length)];

  function actualizarContador() {
    const n = regalos.length;
    contador.textContent = "🎁 " + n + (n === 1 ? " regalo" : " regalos");
  }

  function quitarRegalo(regalo) {
    const i = regalos.indexOf(regalo);
    if (i !== -1) regalos.splice(i, 1);
    regalo.remove();
    actualizarContador();
  }

  // Crea un regalo arriba de la pantalla y lo deja caer
  function soltarRegalo() {
    const regalo = document.createElement("div");
    regalo.className = "regalo";
    const ancho = Math.round(azar(48, 80));
    regalo.style.setProperty("--ancho", ancho + "px");
    regalo.style.setProperty("--color", "hsl(" + Math.round(azar(0, 360)) + ", 75%, 50%)");
    regalo.style.setProperty("--cinta", elegir(CINTAS));
    regalo.style.left = azar(5, 95) + "%";
    regalo.style.bottom = (window.innerHeight + 60) + "px";   // empieza fuera de la vista
    regalo.innerHTML = '<div class="caja"></div><div class="tapa"></div><div class="lazo"></div>';
    regalo.addEventListener("click", abrirRegalo);
    document.body.appendChild(regalo);

    regalos.push(regalo);
    // Límite de regalos: si hay demasiados, se elimina el más antiguo
    while (regalos.length > MAX_REGALOS) quitarRegalo(regalos[0]);
    actualizarContador();

    // Doble requestAnimationFrame para que la transición arranque bien
    requestAnimationFrame(() => requestAnimationFrame(() => {
      regalo.style.bottom = (ALTURA_SUELO + azar(-8, 22)) + "px";
    }));
  }

  // Al hacer clic: el regalo se agranda, desaparece y sale una sorpresa
  function abrirRegalo(evento) {
    const regalo = evento.currentTarget;
    if (regalo.classList.contains("abriendo")) return;
    regalo.classList.add("abriendo");

    const caja = regalo.getBoundingClientRect();
    const sorpresa = document.createElement("div");
    sorpresa.className = "sorpresa";
    sorpresa.textContent = elegir(SORPRESAS);
    sorpresa.style.left = (caja.left + caja.width / 2) + "px";
    sorpresa.style.top = (caja.top - 20) + "px";
    document.body.appendChild(sorpresa);
    sorpresa.addEventListener("animationend", () => sorpresa.remove());

    setTimeout(() => quitarRegalo(regalo), 400);
  }

  // ======================= Música y capa inicial =======================
  const audio = document.getElementById("musica");
  const botonMusica = document.getElementById("boton-musica");

  function actualizarBotonMusica() {
    if (!botonMusica || !audio) return;
    botonMusica.textContent = (audio.paused ? "▶️ " : "⏸️ ") + "Last Christmas — Wham!";
  }

  if (botonMusica && audio) {
    botonMusica.addEventListener("click", () => {
      if (audio.paused) audio.play().catch(() => {});
      else audio.pause();
    });
    audio.addEventListener("play", actualizarBotonMusica);
    audio.addEventListener("pause", actualizarBotonMusica);
    actualizarBotonMusica();
  }

  document.getElementById("boton-abrir").addEventListener("click", () => {
    document.getElementById("capa").classList.add("oculta");
    if (audio) {
      audio.volume = 0.7;
      audio.play().catch(() => {});   // si el navegador se niega, no pasa nada
    }
    if (!intervaloRegalos) {
      soltarRegalo();
      intervaloRegalos = setInterval(soltarRegalo, 900);
    }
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
        control = '<button id="boton-musica" class="control-musica">▶️ Last Christmas — Wham!</button>'
    else:
        audio = ""
        control = (f'<a class="control-musica" href="{ENLACE_YOUTUBE}" target="_blank" '
                   f'rel="noopener">🎵 Escuchar Last Christmas — Wham!</a>')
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

    print("🎄 Preparando la Navidad...")

    ruta_mp3 = buscar_mp3()
    if ruta_mp3:
        tam_mb = os.path.getsize(ruta_mp3) / (1024 * 1024)
        print(f"🎵 Música encontrada: {os.path.basename(ruta_mp3)} ({tam_mb:.1f} MB)")
    else:
        print("🔇 No encontré ninguna canción .mp3, ¡pero la Navidad sigue en pie!")
        print("   Pon un archivo .mp3 junto a este script (mejor si su nombre contiene «christmas»),")
        print('   o pásalo como argumento:  python feliz_navidad.py "ruta/cancion.mp3"')
        print("   Mientras tanto, la página mostrará un enlace para escucharla en YouTube. 🎶")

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
