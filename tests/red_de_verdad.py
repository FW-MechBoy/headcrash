"""Con una carpeta de red de verdad en /tmp/red: «propia» si la comparte este equipo, «otra» si es de otro. La usa GitHub; para conectarla hace falta ser administrador."""
import sys

from headcrash import buscar, linux

discos = linux.discos()
disco = {**discos[0], "raices": ["/tmp/mia"]}
visto = buscar.mirar(linux, disco, [disco, *(d for d in discos if d["red"])], lambda _: None)
salio = ([d["id"] for d in discos if d["red"]], [a["estado"] for a in visto["archivos"] if a["ruta"] == "/tmp/mia/tesis.pdf"], linux.otro_disco("/tmp/red/web.git", discos[0]))
print(sys.argv[1], salio)
sys.exit(salio != {"propia": ([], ["solo"], False), "otra": (["/tmp/red"], ["copia"], True)}[sys.argv[1]])
