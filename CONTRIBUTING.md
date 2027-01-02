# Como ajudar o Pardal

Três coisas ajudam muito: dizer onde o dado está errado, indicar uma fonte melhor e mandar código. Trate as pessoas com
respeito; quem cuida do projeto faz isso no tempo livre.

## Achei um dado errado

Primeiro, veja de onde ele veio: a coluna `source` da linha, no `radares.csv` ou no `limites.csv` (no GPX e no KML, está na
descrição do ponto).

- **`OSM` sozinho:** o dado é do OpenStreetMap, e o conserto é lá. Vale para o Pardal e para todo mundo que usa o mapa, e
  chega aqui na geração seguinte à atualização do extrato (um ou dois dias). Abra o lugar em
  `https://www.openstreetmap.org/#map=19/LATITUDE/LONGITUDE`, entre e edite. Como marcar um radar:
  [highway=speed_camera](https://wiki.openstreetmap.org/wiki/Pt:Tag:highway%3Dspeed_camera). Radar que saiu: apague o ponto
  ou troque a chave para `disused:highway`. Limite de velocidade: a chave `maxspeed` da via.
- **Outra fonte** (`DNIT`, `ANTT`, `DER-SP`, `INMETRO`…): [abra uma issue](https://github.com/Murkiriel/pardal/issues/new/choose)
  com o lugar, o que o arquivo diz, o que há na rua e como você sabe. Relato não muda o dado sozinho: muda com o que se viu no
  local ou com um documento do órgão. Quando dá para provar, entra uma linha em
  [`gerador/correcoes.csv`](gerador/correcoes.csv) ([como é conferida](gerador/README.md#correções-à-mão)). Vale também
  avisar o órgão: o erro é dele.

Não mande foto com placa de veículo ou rosto, nem o arquivo de viagem de um aplicativo: ele diz onde você estava e quando.

## Conheço uma fonte melhor

Precisa de: ser oficial ou aberta; ter licença que combine com a ODbL (ou ser publicação oficial do órgão sem termo de
reuso, que fica anotada como tal); ter posição (coordenada, endereço ou rodovia e km); e dar para ler por programa. Abra uma
issue de "fonte nova" com o link. O que já foi medido e descartado está em [`gerador/FONTES.md`](gerador/FONTES.md).

## Quero mandar código

O gerador é Python 3.12, na pasta `gerador/`:

```
cd gerador
python3.12 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt
python -m unittest discover -s datakit/tests -t .
python -m ruff check datakit scripts run.py
python -m mypy datakit scripts
```

Conserto vem com um teste que falhava antes. Os testes não usam a rede. Não mude nome, coluna nem sentido do que já é
publicado: há aplicativos lendo; o que for novo entra como acréscimo. Não edite `brasil/`, `estados/` nem `catalogo.json`:
o gerador os escreve. Nada de dado pessoal em código, teste ou commit.

## O que não entra

- Dado copiado de base fechada ou com licença que não permite redistribuir (inclusive mapas comerciais e listas de radares
  de outros projetos).
- Radar sem prova de posição. Radar no lugar errado é pior que radar faltando.
- Blitz, radar móvel visto na hora e outros avisos em tempo real: o Pardal é uma base do que está instalado.

## English

Report wrong data through the issue forms, with the place, what the file says, what is on the street and how you know.
If the `source` is `OSM` only, please fix it in OpenStreetMap: it reaches this dataset within a couple of days. Code is
welcome (Python 3.12, commands above; add a test that fails without your fix; documentation and messages in Portuguese).
