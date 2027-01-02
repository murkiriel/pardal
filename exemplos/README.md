# Exemplos

Rodados contra a release no ar em 02/01/2027. Nenhum precisa de instalação além do que está escrito.

| Arquivo | O que faz | Precisa de |
|---|---|---|
| [`baixar-e-conferir.sh`](baixar-e-conferir.sh) | Baixa o zip de um estado, confere o `sha256` e abre | `bash`, `curl`, `unzip`, `sha256sum` |
| [`radares_perto.py`](radares_perto.py) | Lista os radares ativos perto de um ponto | Python 3.9 ou mais novo |

```
./exemplos/baixar-e-conferir.sh GO
python3 exemplos/radares_perto.py GO -16.6800 -49.2550 1.5
```

Para converter um CSV em GeoJSON: [`scripts/to_geojson.py`](../scripts/to_geojson.py).
