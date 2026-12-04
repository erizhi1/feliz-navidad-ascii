# 🎄 ¡Feliz Navidad! — Árbol ASCII

Un árbol de Navidad en 3D dibujado solo con caracteres, que gira en el navegador bajo
una aurora boreal: crece desde abajo, se llena de bolas, guirnaldas y luces que
parpadean, se enciende la estrella con un destello, aparecen los regalos y se escribe
"¡Feliz Navidad!" con letras.

**Verlo:** https://erizhi1.github.io/feliz-navidad-ascii/

![Vista previa](preview.png)

## Saludo especial ♥

Añade el nombre de alguien al final del enlace y la página se lo dedica, con su nombre
en letras grandes, un mensaje y corazones:

```
https://erizhi1.github.io/feliz-navidad-ascii/?para=Ana
https://erizhi1.github.io/feliz-navidad-ascii/?para=Ana&msg=Gracias%20por%20este%20año&de=Erich
```

O usa el botón **♥ Crear saludo** de la página, que arma el enlace y lo copia.

## Ejecutarlo con Python (con tu propia música)

Solo necesita Python 3.8+, sin dependencias:

```
python feliz_navidad_ascii.py                      # busca un .mp3 en la misma carpeta
python feliz_navidad_ascii.py "ruta/cancion.mp3"   # o usa la canción indicada
python feliz_navidad_ascii.py --exportar index.html --url https://erizhi1.github.io/feliz-navidad-ascii/
```

Sin mp3, la música suena desde el reproductor de Spotify.
`feliz_navidad.py` es otra versión con regalos que caen y se abren con un clic.
