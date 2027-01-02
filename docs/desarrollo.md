# Desarrollo

## Estructura

| Archivo | Qué hace |
| --- | --- |
| `headcrash/__main__.py` | El comando y la salida por terminal |
| `headcrash/motor.py` | Las reglas. No lee el equipo: trabaja con lo que le pasan, y así se prueba |
| `headcrash/buscar.py` | Recorre las carpetas, revisa los proyectos de Git y busca copias. Es igual en los dos sistemas |
| `headcrash/windows.py`, `linux.py` | Qué discos hay de verdad, qué nubes y qué programas de copia |
| `headcrash/consola.py` | La ciudad a pantalla completa en la terminal, hecha con medios bloques. Solo en Linux: en Windows siempre se abre la ventana |
| `headcrash/terminal.py` | Lo que manda a la terminal y lee del teclado: cuántos colores hay, solo lo que cambió, y con un tope por segundo para que ande por SSH |
| `headcrash/ventana.py`, `pagina.html` | La ventana: la sirve la propia máquina, solo para sí misma y con una clave al azar, y se abre en Edge o Chrome |
| `headcrash/textos.py` | Todo lo que se lee, en español e inglés |
| `instalar.cmd`, `instalar.ps1` | El instalador de Windows. Para cambiar de Python hay que actualizar la dirección y la huella SHA-256 |
| `instalar.sh` | El instalador de Linux |
| `tests/` | Pruebas con carpetas y repositorios creados al vuelo |
| `docs/fuentes/capturas.py` | Genera las imágenes de `docs/capturas` con un equipo inventado |

## Pruebas

```
python -m unittest
pip install ruff==0.17.8
ruff check .
```

GitHub las corre en Windows y en Linux en cada cambio, junto con el programa leyendo la máquina de verdad, una carpeta de red real en Linux, el instalador de los dos sistemas y cuatro distribuciones: Fedora, Rocky, Arch y Debian.

## Reglas

1. Solo lee. No copia, no borra y no descarga un archivo que esté solo en la nube.
2. Una copia en el mismo disco físico no es una copia.
3. Lo que no se pudo comprobar es una duda, nunca una copia.
4. Git no puede ejecutar nada del proyecto que revisa: ni ganchos, ni filtros, ni avisos de cambios.
5. Ningún dato sale de la máquina, y la página no carga nada de internet.
6. Solo se usa la biblioteca estándar de Python.
7. Todo texto nuevo va en los dos idiomas de `textos.py`. Una prueba falla si falta alguno.
