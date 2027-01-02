<p align="center"><a href="README.md"><img alt="Español" src="https://img.shields.io/badge/Espa%C3%B1ol-FF5224?style=for-the-badge"></a> <a href="README.en.md"><img alt="English" src="https://img.shields.io/badge/English-1B2233?style=for-the-badge"></a></p>

<p align="center"><img src="docs/capturas/ventana.es.webp" alt="La ventana de Headcrash dice 4.312 fotos: el disco es una ciudad de noche, y se rompió la parte que no tiene otra copia"></p>

<h1 align="center">Headcrash</h1>

<p align="center">
  <a href="https://github.com/FW-MechBoy/headcrash/actions/workflows/pruebas.yml"><img alt="Pruebas" src="https://github.com/FW-MechBoy/headcrash/actions/workflows/pruebas.yml/badge.svg"></a>
  <a href="https://www.python.org/downloads/"><img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-C43A14"></a>
  <a href="#instalarlo-en-windows"><img alt="Windows y Linux" src="https://img.shields.io/badge/Windows%20y%20Linux-C43A14"></a>
  <a href="LICENSE"><img alt="Licencia MIT" src="https://img.shields.io/badge/Licencia-MIT-C43A14"></a>
</p>

Los discos se rompen sin avisar. Headcrash mira el tuyo y te contesta una sola pregunta: **si se muere hoy, ¿qué perdés?** Fotos, documentos, bases de datos y proyectos de Git que no están copiados en ningún otro lado, con la carpeta donde está cada cosa.

El nombre viene de *head crash*: cuando la cabeza de un disco toca el plato y lo raya.

Es gratis, de código abierto y no pide cuentas ni claves. Solo lee: no copia ni cambia nada, y tus datos no salen de tu máquina.

## Cómo se usa

Elegí un disco. Se dibuja como una ciudad que gira, y si perderías algo, esa parte se rompe. Cada archivo queda en uno de tres grupos:

- **Solo acá.** No encontré otra copia: se va con el disco.
- **Con otra copia.** Está igual en otro disco, ya subió a la nube, o es un proyecto de Git con todo subido.
- **Sin comprobar.** Está en una carpeta que se sincroniza, pero nadie confirma que haya terminado de subir.

Dos carpetas en el mismo disco no cuentan como copia. C: y D: tampoco, si son el mismo disco por dentro, ni un disco virtual (VHD) si su archivo está ahí, ni una carpeta de red que comparte esta misma PC.

<img src="docs/capturas/donde.es.webp" alt="Las carpetas con lo que se perdería, cuánto pesa cada una, y los proyectos de Git sin subir">

## Instalarlo en Windows

1. Bajá el [ZIP](https://github.com/FW-MechBoy/headcrash/archive/refs/heads/main.zip) y extraelo completo.
2. Doble clic en `instalar.cmd`. No pide permiso de administrador: queda solo para tu usuario. Como lo bajaste de internet, Windows puede pedirte que confirmes.

No hace falta tener Python: el instalador baja el oficial de python.org (11 MB), comprueba que sea el correcto y lo usa solo para esto. Después, buscá **Headcrash** en el menú Inicio. Para sacarlo: Aplicaciones instaladas, o `instalar.cmd -Quitar`.

También queda el comando `headcrash`, que abre la misma ventana.

## Instalarlo en Linux

```
git clone https://github.com/FW-MechBoy/headcrash.git
sudo sh headcrash/instalar.sh
```

Después escribí `headcrash`. Con escritorio se abre en tu navegador; en un servidor, en la terminal. Usa el Python del sistema, 3.9 o más nuevo. Para sacarlo: `sudo sh /opt/headcrash/instalar.sh --quitar`.

## Probalo sin instalar

Con [Python 3.9](https://www.python.org/downloads/) o más nuevo, desde la carpeta del proyecto:

```
python -m headcrash
```

No hay bibliotecas que instalar. En Linux el comando suele ser `python3`. El idioma es el del sistema; con `--idioma es` o `--idioma en` lo elegís, y en la ventana hay un botón.

## En un servidor Linux

Sin escritorio, la respuesta se ve en la terminal, también por SSH:

```
headcrash --consola
```

Con las flechas elegís cuál, con ENTER lo mira y con la E cambiás de idioma.

<img src="docs/capturas/consola.es.png" alt="La misma ciudad dibujada en una terminal, con lo que se perdería en grande">

O preguntá directo, y te contesta en texto. Esto también sirve en Windows:

```
headcrash C:
headcrash /home
headcrash C: --lista > sin-copia.txt
```

La última guarda la lista completa, un archivo por línea.

## Dónde busca las copias

| Dónde | Cómo lo comprueba |
| --- | --- |
| Otros discos, pendrives y carpetas de red conectados | Compara el tamaño y el contenido, aunque el nombre sea otro. En la red busca hasta un minuto por carpeta |
| OneDrive y otras nubes integradas en Windows | Windows anota, archivo por archivo, si ya subió |
| Dropbox, Google Drive, Nextcloud y Syncthing | Reconoce la carpeta. Si el sistema no confirma la subida, queda «sin comprobar» |
| Git | Todo está en un servidor o en otro disco: sin commits pendientes, cambios sin guardar ni cambios apartados |
| Programas de copia, como File History, Veeam, restic o Borg | Avisa que los encontró. No puede mirar adentro |

Funciona en Windows 10, 11 y Server 2016 en adelante, y en Linux con Python 3.9 o más nuevo. Se probó en Windows 11, Ubuntu 26.04, Debian 12, Fedora 42 y Arch.

## Lo que no puede asegurar

- **«Con otra copia» no es lo mismo que tener un respaldo.** Una carpeta sincronizada también sincroniza lo que borrás.
- **No ve lo que está solo en la web**, como Google Fotos o iCloud, ni un disco que no esté conectado.
- **Adentro de una máquina virtual no ve los discos de verdad.** Dos discos separados ahí pueden ser el mismo por debajo.
- **Si no puede saber dónde está guardado un disco virtual, no lo muestra** ni lo cuenta como copia.
- **No ve qué disco hay detrás de una carpeta de red de otra computadora.** Si es una máquina virtual que corre en esta PC, la cuenta como otra.
- **Una base de datos en marcha necesita su propia copia.** Te dice dónde está, no si la copia sirve.
- **Para ir rápido compara el principio, el medio y el final de cada archivo**, no todo.
- **Lo que tu usuario no puede abrir, no lo cuenta**, y te dice cuántas carpetas fueron.

## Desarrollo

La estructura, las pruebas y las reglas están en [docs/desarrollo.md](docs/desarrollo.md).

## Quién lo hizo

[FW-MechBoy](https://github.com/FW-MechBoy). Si te sirvió o encontraste un error, escribime por [LinkedIn](https://www.linkedin.com/in/landradeit).

## Licencia

Gratis para cualquier uso, también en tu trabajo: [MIT](LICENSE).
