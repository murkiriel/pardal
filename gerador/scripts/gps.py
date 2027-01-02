"""Os radares nos formatos que o aparelho de GPS lê direto: o anexo pardal-gps.zip da release.

    python scripts/gps.py ../estados/GO/radares.csv saida/        # os três arquivos de um radares.csv

No zip há uma pasta para o Brasil e uma por estado, cada uma com:
    speedcam.txt              iGO (e os programas que leem o mesmo formato)
    pardal-<área>-garmin.csv  Garmin, pelo programa POI Loader
    pardal-<área>.ov2         TomTom

Só os radares ativos. Os textos saem sem acento, porque os aparelhos não combinam sobre a codificação.

- speedcam.txt: X (longitude), Y (latitude), TYPE (1 radar fixo, 3 semáforo, 4 trecho), SPEED, DIRTYPE e DIRECTION. Não há
  especificação oficial, e as fontes não concordam se DIRECTION é o rumo do carro ou para onde a câmera olha. Por isso
  DIRTYPE vai sempre 0, avisar nos dois sentidos: avisar a mais é melhor que calar. O rumo do trânsito vai em DIRECTION.
- Garmin: longitude, latitude, nome, comentário, sem cabeçalho. "@60" no fim do nome é o limite do alerta.
- OV2: registro tipo 2 (1 byte do tipo, 4 do tamanho do registro inteiro, longitude e latitude x 100.000 em inteiros de
  4 bytes, o nome e um zero), tudo do byte menos significativo ao mais.
"""
from __future__ import annotations

import csv
import io
import os
import struct
import sys
import zipfile
from typing import Dict, List, Optional, Sequence, Tuple

Row = Dict[str, str]
NAME = "pardal-gps.zip"
_KIND_NAME = {"FIXED": "Radar", "SECTION": "Radar de trecho", "RED_LIGHT": "Avanco de sinal"}
_IGO_TYPE = {"FIXED": 1, "RED_LIGHT": 3, "SECTION": 4}
_ROSE = ("norte", "nordeste", "leste", "sudeste", "sul", "sudoeste", "oeste", "noroeste")
README = """Radares do Brasil para aparelhos de GPS (projeto Pardal)
https://github.com/murkiriel/pardal

Escolha a pasta do seu estado, ou brasil/ para o país inteiro. Só radares ativos.

iGO e parecidos: copie speedcam.txt para a pasta content/speedcam do aparelho e apague o arquivo speedcam.spdb, se houver.
Garmin: instale o programa POI Loader, da Garmin, e aponte para a pasta com o arquivo -garmin.csv. Escolha alerta de
proximidade; o número depois do @ no nome é o limite.
TomTom: copie o arquivo .ov2 para a pasta de pontos de interesse do aparelho (o lugar muda de um modelo para outro).

Os três formatos seguem a descrição publicada deles. Se o seu aparelho não ler, avise numa issue.
O arquivo iGO avisa nos dois sentidos de propósito.

Dados sob a ODbL 1.0, © colaboradores do OpenStreetMap e as fontes listadas no LICENCA-DADOS.txt.
Não é fonte oficial: a sinalização da via sempre prevalece.
"""


def active(rows: Sequence[Row]) -> List[Row]:
    return [r for r in rows if r.get("active", "1") != "0"]


def label(r: Row) -> str:
    name = _KIND_NAME.get(r["kind"], "Radar")
    return f"{name} {int(r['limit_kmh'])} km/h" if r.get("limit_kmh") else name


def comment(r: Row) -> str:
    parts = [f"Fonte: {r.get('source', '')}"]
    if r.get("direction_deg"):
        degrees = int(float(r["direction_deg"])) % 360
        parts.append(f"sentido {_ROSE[int((degrees + 22.5) // 45) % 8]}")
    return ", ".join(parts)


def igo(rows: Sequence[Row]) -> bytes:
    lines = ["X,Y,TYPE,SPEED,DIRTYPE,DIRECTION"]
    for r in active(rows):
        lines.append(f"{float(r['lng']):.6f},{float(r['lat']):.6f},{_IGO_TYPE.get(r['kind'], 1)},"
                     f"{int(r['limit_kmh'] or 0)},0,{int(float(r.get('direction_deg') or 0)) % 360}")
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def garmin(rows: Sequence[Row]) -> bytes:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    for r in active(rows):
        speed = f"@{int(r['limit_kmh'])}" if r.get("limit_kmh") else ""
        w.writerow([f"{float(r['lng']):.6f}", f"{float(r['lat']):.6f}", label(r) + speed, comment(r)])
    return out.getvalue().encode("ascii", "replace")


def ov2(rows: Sequence[Row]) -> bytes:
    out = bytearray()
    for r in active(rows):
        name = label(r).encode("ascii", "replace") + b"\0"
        out += struct.pack("<Biii", 2, 13 + len(name), round(float(r["lng"]) * 100000), round(float(r["lat"]) * 100000))
        out += name
    return bytes(out)


def files_for(area: str, rows: Sequence[Row]) -> List[Tuple[str, bytes]]:
    return [(f"{area}/speedcam.txt", igo(rows)),
            (f"{area}/pardal-{area}-garmin.csv", garmin(rows)),
            (f"{area}/pardal-{area}.ov2", ov2(rows))]


def _read(path: str) -> List[Row]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def areas(root: str) -> List[Tuple[str, str]]:
    """[(área, radares.csv)] do repositório em `root`: o Brasil e cada estado que tem o arquivo."""
    states = os.path.join(root, "estados")
    found = [("brasil", os.path.join(root, "brasil", "radares.csv"))]
    found += [(uf, os.path.join(states, uf, "radares.csv")) for uf in
              (sorted(os.listdir(states)) if os.path.isdir(states) else [])]
    return [(area, path) for area, path in found if os.path.isfile(path)]


def build(root: str, path: str, license_text: str) -> Optional[str]:
    """Grava o zip em `path`. None (sem zip) se não há radar ativo. Arquivo ilegível levanta erro: quem chama decide."""
    entries: List[Tuple[str, bytes]] = []
    for area, source in areas(root):
        rows = _read(source)
        if active(rows):
            entries += files_for(area, rows)
    if not entries:
        return None
    entries = [("LEIA-ME.txt", README.replace("\n", "\r\n").encode("utf-8-sig")),
               ("LICENCA-DADOS.txt", license_text.encode("utf-8")), *entries]
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))     # o mesmo dado dá o mesmo zip
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data, compresslevel=9)
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("uso: python scripts/gps.py radares.csv pasta-de-saida", file=sys.stderr)
        return 2
    rows = _read(args[0])
    area = os.path.basename(os.path.dirname(os.path.abspath(args[0]))) or "brasil"
    os.makedirs(args[1], exist_ok=True)
    for name, data in files_for(area, rows):
        with open(os.path.join(args[1], os.path.basename(name)), "wb") as f:
            f.write(data)
    print(f"{len(active(rows))} radares ativos em {args[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
