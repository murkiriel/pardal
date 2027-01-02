# Pardal — radares e limites de velocidade do Brasil

[![Gerar dados](https://github.com/Murkiriel/pardal/actions/workflows/gerar-dados.yml/badge.svg)](https://github.com/Murkiriel/pardal/actions/workflows/gerar-dados.yml)
[![Testes](https://github.com/Murkiriel/pardal/actions/workflows/testes.yml/badge.svg)](https://github.com/Murkiriel/pardal/actions/workflows/testes.yml)
**[Release mais recente](https://github.com/Murkiriel/pardal/releases/latest)** · dados [ODbL 1.0](LICENSE) · código [MIT](gerador/LICENSE)

Lista aberta de **radares do Brasil** e dos **limites de velocidade das vias**, para quem usa GPS, faz app de navegação
ou estuda o trânsito. Junta o que DNIT, ANTT, Inmetro, DERs e prefeituras publicam com o que a comunidade do
OpenStreetMap mapeia, com a origem de cada radar. Atualizada todo dia, sem conta e sem limite de download.

![Mapa do Brasil com os radares e um recorte de Goiânia com o limite de cada via](docs/img/mapa.png)

> **Aviso.** Não é fonte oficial e nenhum órgão endossa este trabalho. Os dados podem
> estar desatualizados ou errados. A sinalização da via sempre prevalece.

## Baixar e usar

| Quero | Baixe |
|---|---|
| Só ver no mapa e avisar um erro | [mapa dos radares](https://murkiriel.github.io/pardal/), no navegador |
| Radares no meu GPS (iGO, Garmin, TomTom) | [`pardal-gps.zip`](https://github.com/Murkiriel/pardal/releases/latest/download/pardal-gps.zip) (desde janeiro de 2027) |
| Radares num app de mapa ou no Google Earth | [`radares.gpx`](brasil/radares.gpx) · [`radares.kml`](brasil/radares.kml) |
| Radares numa planilha ou num programa | [`radares.csv`](brasil/radares.csv) · [`radares.geojson`](brasil/radares.geojson) |
| Tudo de um estado, limites inclusive | [`pardal-SP.zip`](https://github.com/Murkiriel/pardal/releases/latest/download/pardal-SP.zip) (troque a sigla no endereço) |
| Tudo do Brasil | [`pardal-brasil.zip`](https://github.com/Murkiriel/pardal/releases/latest/download/pardal-brasil.zip) |
| Um app que atualiza sozinho | [`catalogo.json`](catalogo.json) e `pardal-<UF>.sqlite.zst` ([para quem faz app](docs/PARA_APPS.md)) |

Por exemplo, os radares ativos do Brasil que fiscalizam 40 km/h ou menos:

```
curl -sSL -O https://github.com/Murkiriel/pardal/releases/latest/download/pardal-brasil-radares.zip
unzip -o pardal-brasil-radares.zip
awk -F, 'NR==1 || ($6==1 && $4!="" && $4<=40)' brasil/radares.csv | head
```

Mais exemplos, com a conferência do `sha256` e a busca dos radares perto de um ponto, em [`exemplos/`](exemplos).

Os arquivos estão em dois lugares, no mesmo formato:

- **no repositório** (`brasil/`, `estados/`, `catalogo.json`), atualizado uma vez por semana: bom para baixar um
  arquivo solto pelo navegador ou acompanhar o histórico;
- **na release mais recente**, gerada todo dia em que algum dado muda: `pardal-<UF>.zip` (todos os arquivos do
  estado, inclusive o `limites_trechos.csv`), `pardal-<UF>.sqlite.zst` (o estado num banco SQLite),
  `pardal-brasil.zip`, `pardal-brasil-radares.zip`, `pardal-gps.zip`, `mudancas.csv` (o que mudou desde a anterior),
  `catalogo.json` e `SHA256SUMS.txt`.

**Conferir o que baixou.** `sha256sum -c --ignore-missing SHA256SUMS.txt` diz se o arquivo chegou inteiro. Nas releases
desde janeiro de 2027, `gh attestation verify <arquivo> -R Murkiriel/pardal` diz também que ele saiu do workflow deste
repositório.

### O que tem no repositório

```
brasil/                 o país inteiro
  radares.csv           todos os radares
  radares.gpx           radares ativos, para GPS e apps de navegação
  radares.kml           radares ativos, para Google Earth
  radares.geojson       todos os radares, para mapas web e QGIS
  limites.csv           pontos de limite de velocidade sinalizados
  limites_estimados.csv limites estimados pelo tipo de via (.csv.gz se passar de 95 MB)
  estruturas.csv        pontes, viadutos e túneis
  ufs.geojson           contorno simplificado de cada estado, para escolher o pacote pela posição
estados/<UF>/           um estado (AC, AL, AM … SP, TO)
  radares.csv  radares.gpx  radares.kml  radares.geojson
  limites.csv           limites sinalizados e estimados (coluna `estimated`), em pontos
  (limites_trechos.csv  os mesmos limites como trechos de via: só no zip do estado na release, ver abaixo)
  estruturas.csv
  lombadas.csv          lombadas, quebra-molas, faixas elevadas e sonorizadores
  pontos_atencao.csv    passagens de nível, curvas e cruzamentos perigosos, travessia de animais,
                        áreas escolares, queda de barreira e painéis de velocidade
  pedagios.csv          praças de pedágio e pórticos de free flow
  radar_portatil.csv    trechos de rodovia federal aptos à fiscalização com radar portátil (PRF)
  buracos.csv           trechos de rodovia federal com buracos (panela ruim ou péssima no ICM do DNIT)
  acidentes_moto.csv    trechos de rodovia federal com muitos acidentes com moto (PRF)
  cameras_fiscalizacao.csv  câmeras que fiscalizam outra infração que não velocidade (faixa exclusiva,
                        conversão proibida, rodízio, parada sobre a faixa...)
                        (fora radares e limites, o arquivo que ficaria vazio no estado não sai e não
                        entra no catálogo: cameras_fiscalizacao.csv só existe em SP, MG e PR)
catalogo.json           índice dos pacotes por estado: arquivos, tamanho, sha256,
                        contagens e data de geração
docs/CATALOGO.md        contrato de catálogo comum aos quatro geradores (chave contract); o Pardal na seção #pardal
scripts/to_geojson.py converte qualquer CSV acima para GeoJSON (ver abaixo)
exemplos/               como baixar, conferir e usar
gerador/                código que baixa as fontes e gera todos os arquivos acima
```

Limites e estruturas são publicados só em CSV (os limites do Brasil com os estimados num
arquivo à parte, para caber no limite de 100 MB por arquivo do GitHub). Para ter qualquer um
deles em GeoJSON, use o `scripts/to_geojson.py`.
Limites não saem em GPX nem KML: aparelhos de GPS usam esses formatos para pontos de
interesse, e o limite é um valor da via, não um lugar.

### Converter para GeoJSON

O `scripts/to_geojson.py` converte qualquer CSV do Pardal (radares, limites, limites estimados,
estruturas, inclusive `.csv.gz`) para GeoJSON. Só precisa de Python 3.8 ou mais novo, sem
instalar nada:

```
python scripts/to_geojson.py estados/GO/limites.csv                   # gera estados/GO/limites.geojson
python scripts/to_geojson.py estados/GO/limites.csv --no-estimated   # só os limites sinalizados
python scripts/to_geojson.py brasil/limites_estimados.csv -o estimados.geojson
```

Pontos viram `Point`, estruturas viram `LineString` e as demais colunas viram propriedades
(`active` e `estimated` como verdadeiro/falso). Arquivos grandes são convertidos sem
carregar tudo na memória (o Brasil inteiro, 1,4 milhão de pontos, leva cerca de 10 s).

## Situação

| Item | Como está |
|---|---|
| Release mais recente | [Esta](https://github.com/Murkiriel/pardal/releases/latest): a data dos dados está no nome (`dados-AAAA-MM-DD`), e o link `releases/latest/download/` aponta sempre para a mais nova |
| Arquivos do repositório | Os do último commit semanal (`built_at` do [`catalogo.json`](catalogo.json)) |
| Fonte fora do ar ou geração com falha | Uma [issue](https://github.com/Murkiriel/pardal/issues) aberta diz qual; a última edição boa continua no ar |
| Cadência | Geração todo dia, com release quando algum dado muda; commit no repositório uma vez por semana; releases guardadas por 90 dias, menos as semanais ([Geração e reprodutibilidade](#geração-e-reprodutibilidade)) |
| Qualidade | Radares por estado, com limite, sentido e confirmação: [docs/QUALIDADE.md](docs/QUALIDADE.md) |
| Formato | CSV, GeoJSON, KML e GPX; SQLite (`schema_version` 1) na release; catálogo no `schema` 2 |

## Formato

Coordenadas em **WGS84**, graus decimais. **A ordem muda conforme o formato:** CSV `lat,lng`; GeoJSON `[lng, lat]`; WKT
`lng lat`; KML `lng,lat`.

**Radares (`radares.csv`):** `lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg`

| Coluna | Significado |
|---|---|
| `kind` | `FIXED` (radar ou lombada eletrônica), `RED_LIGHT` (avanço de sinal), `SECTION` (trecho; hoje nenhuma fonte do Brasil traz) |
| `limit_kmh` | Limite fiscalizado, quando a fonte informa (veículo leve) |
| `source` | De onde veio (`OSM`, `DNIT`, `ANTT`, `DER-SP`, `INMETRO`…); várias fontes juntas com `+` |
| `active` | `0` = desativado ou com a aferição do Inmetro vencida |
| `direction_deg` | Rumo do trânsito fiscalizado (0 = norte, 90 = leste). Vazio = os dois sentidos **ou** desconhecido |

Os limites, os pedágios, as lombadas, os pontos de atenção e os demais arquivos, coluna por coluna, estão em
[docs/FORMATO.md](docs/FORMATO.md).

## Para quem faz app de alerta

Baixe por estado e confira o `sha256`, avise pela distância na rota e use o sentido com margem de 60°. As recomendações
inteiras estão em [docs/PARA_APPS.md](docs/PARA_APPS.md).

## Perguntas frequentes

**Achei um radar errado, ou falta um.** [Abra uma issue](https://github.com/Murkiriel/pardal/issues/new/choose) com o lugar
e o que há na rua. Como achar de qual fonte veio o erro: [CONTRIBUTING.md](CONTRIBUTING.md).

**Onde baixar a lista de radares do Brasil atualizada?** Na pasta `brasil/`: `radares.csv`
(planilha), `radares.gpx` (GPS) ou `radares.kml` (Google Earth). Para um estado só, use a
pasta dele, por exemplo `estados/MG/radares.csv`. O repositório é atualizado uma vez por semana;
a versão do dia está na release mais nova (`pardal-brasil-radares.zip`, ou `pardal-<UF>.zip` por
estado).

**Como colocar os radares no GPS ou no celular?** Em aparelho iGO, Garmin ou TomTom, baixe o
[`pardal-gps.zip`](https://github.com/Murkiriel/pardal/releases/latest/download/pardal-gps.zip) (nas releases
desde janeiro de 2027): o `LEIA-ME.txt` dele diz onde copiar cada arquivo. Em app de celular, importe o
`radares.gpx` (do Brasil ou do seu estado) como pontos favoritos ou de interesse. No Google Earth, importe o
`radares.kml`. O Google My Maps aceita até 2.000 pontos por camada, então use o KML de um estado.

**Tem o limite de velocidade de cada rua e rodovia?** Onde existe dado: placas oficiais nas
rodovias federais concedidas, velocidade regulamentada das ruas do Rio de Janeiro e de São
Paulo e o `maxspeed` do OpenStreetMap no resto, mais os estimados na rede principal. Está em
`estados/<UF>/limites.csv`.

**Como abrir os limites no QGIS ou num mapa web?** Converta para GeoJSON com
`python scripts/to_geojson.py estados/<UF>/limites.csv`, ou abra o CSV direto no QGIS como camada
de texto delimitado, com `lng` como X e `lat` como Y. Os trechos (`limites_trechos.csv`, do zip do estado na release) abrem no QGIS como texto
delimitado com "Definição de geometria" em WKT e a coluna `wkt` (o `to_geojson.py` só converte pontos e estruturas).

**O que é limite estimado? Posso ignorar?** Quando a via não tem limite cadastrado, o
Pardal estima pela regra geral do Código de Trânsito para aquele tipo de via e marca a linha
com `estimated=1`. Pode estar errado. Para usar só limites sinalizados, descarte as linhas com
`estimated=1` (no consolidado do Brasil eles já vêm num arquivo separado).

**O radar vale para qual sentido?** Veja a coluna `direction_deg`: é o rumo do trânsito
fiscalizado, em graus (0 = norte, 90 = leste, 180 = sul, 270 = oeste). Compare com o rumo do
veículo: num app de alerta, ignore o radar só se a diferença passar de 60° (com GPS preciso e em
movimento). Vazio quer dizer os dois sentidos **ou** sentido desconhecido, sem como separar: avise
nos dois. De onde vem o sentido, e por que o gerador usa 90° e o app 60°: "Sentido do radar", em
[docs/FORMATO.md](docs/FORMATO.md).

**Como sei se um radar ainda funciona?** A coluna `active` usa a situação informada pela
ANTT e pelos DERs, nas rodovias federais a validade da aferição no Inmetro e, na cidade de São
Paulo, os locais que a CET desativou. De Juiz de Fora, cujo cadastro é antigo, só entra o radar com a
aferição do Inmetro em dia; de Santo André, fica de fora o que só tem aferição vencida. De Joinville, cujos estudos técnicos dizem onde o aparelho é
instalado e não se ele ainda opera, só entra o que o Inmetro confirma no mesmo endereço.

**O que é um radar com fonte `INMETRO`?** O Inmetro registra todo medidor de velocidade aferido
do país, com a velocidade e a validade da aferição, mas sem coordenada: só o endereço. Quando o
endereço é "rua + número" ou um cruzamento, a posição vem do cadastro de endereços do IBGE (Censo
2022); com o número, o ponto fica na rua do endereço, em frente à casa. Se há um radar conhecido a até 100 m, é o mesmo: ele ganha `+INMETRO` na coluna `source`
(aferição válida confirmada) e o limite, se não tinha ou se o que tinha, só do OpenStreetMap, era maior. Se não há, sai um radar novo com
`source=INMETRO`. A posição desses é a do endereço, menos exata que a das outras fontes: medida
nas cinco capitais que têm lista oficial com coordenada, fica a 23 m do radar na mediana e a até
100 m em 89% dos casos; cerca de 1 em cada 10 pode estar a mais de 100 m do lugar certo.

**O mesmo radar aparece duas vezes?** Não: quando o OpenStreetMap e uma fonte oficial trazem o
mesmo radar (a até 30 m), ou dois órgãos publicam o mesmo radar, fica um ponto só, com a
posição, o limite e o sentido da fonte oficial, e a coluna `source` lista as fontes que o
confirmam. Pontos do OpenStreetMap a até 8 m um do outro também viram um só. Radares próximos
do mesmo órgão continuam separados: são equipamentos diferentes (um por pista, por faixa ou por
aproximação de cruzamento).

**Em que estado fica um ponto na divisa ou numa ponte?** Em um só: no estado cujo contorno
(malha oficial do IBGE) contém o ponto; ponte, orla e ilha que ficam fora do contorno vão para o
estado mais perto, a até 5 km. Ponte ou túnel na divisa sai nos dois estados.

**Posso usar no meu app ou projeto?** Pode, seguindo a licença ODbL (abaixo): citar as
fontes e manter a mesma licença em bases derivadas.

## Cobertura e limitações

- **Não é fonte oficial.** O conjunto junta o que os órgãos publicam e o que o OpenStreetMap mapeia: um radar novo,
  removido ou desligado pode demorar a aparecer, e o radar que nenhuma fonte publica não está aqui.
- **A cobertura muda de estado para estado.** Em parte das UFs os radares vêm só das fontes federais e do
  OpenStreetMap, sem órgão estadual nem municipal. Quais, e os números de cada estado, em
  [docs/QUALIDADE.md](docs/QUALIDADE.md); o `coverage` de cada UF no catálogo diz quais fontes entraram.
- **Sentido:** só 15% dos radares ativos têm `direction_deg` (edição de 01/01/2027), e o vazio não separa "os dois
  sentidos" de "desconhecido".
- **Posição aproximada** nos radares que só o Inmetro conhece (pelo endereço: cerca de 1 em 10 fica a mais de 100 m)
  e nos trechos postos pelo km do SNV (radar portátil, buracos, acidentes com moto); o banco SQLite traz essa margem
  em `position_accuracy_m`.
- **Limite estimado** (`estimated=1`) é a regra geral do Código de Trânsito para o tipo de via, não a placa, e só
  existe na rede principal.
- **Câmeras de outras infrações** só em SP, MG e PR (São Paulo, Belo Horizonte, Curitiba e Santo André publicam os locais com
  coordenada); **pedágios sem preço**.
- **O repositório pode estar até uma semana atrás** da release mais nova; o `limites_trechos.csv`, o banco SQLite, o
  `pardal-gps.zip` e o `mudancas.csv` só existem na release.
- **Fonte fora do ar** fica com a última leitura boa; a data do dado de cada fonte está em `source_dates`.
- **Correções à mão** ([`gerador/correcoes.csv`](gerador/correcoes.csv)): um radar conferido no local ou num documento
  do órgão pode sair ou trocar de limite, situação, sentido ou tipo. O `source` continua o da fonte, e a correção deixa de
  valer quando a fonte muda.

## Geração e reprodutibilidade

O código que baixa as fontes, junta, calcula o sentido e gera todos os arquivos está em
[`gerador/`](gerador) (Python). Lá estão como rodar, como funciona cada parte, a
investigação das fontes com as medições ([`FONTES.md`](gerador/FONTES.md)) e o que ainda
falta ([`PENDENCIAS.md`](gerador/PENDENCIAS.md)).

| O quê | Quando | Onde |
|---|---|---|
| Geração completa e **release** `dados-AAAA-MM-DD` (zips por estado, Brasil, bancos SQLite, formatos de GPS, o que mudou, catálogo e sha256) | **todo dia**, se algum arquivo mudou em relação à última release (dia sem dado novo não gera release) | Releases; `releases/latest/download/pardal-<UF>.zip` traz sempre a mais nova |
| **Commit** dos arquivos do repositório (`brasil/`, `estados/`, `catalogo.json`) | **uma vez por semana**: na primeira geração que passar a partir do **domingo** (se o domingo falhar, segunda tenta de novo, e assim por diante) | este repositório |
| **Retenção** | releases com mais de **90 dias** são apagadas, menos as semanais (as que foram para o repositório) e a mais nova | — |

A geração dispara às 03:17 de Brasília e de novo às 09:17, que só gera se a primeira não tiver
passado; o GitHub às vezes atrasa ou pula disparos agendados. Por isso o repositório pode estar até
uma semana atrás da release mais nova: para o dado mais novo, use a release. Arquivo acima de 95 MB
(o GitHub recusa a partir de 100 MB) sai compactado (`.csv.gz`), e o catálogo aponta para ele.

Cada fonte é atualizada quando responde; uma fonte fora do ar fica com a última leitura boa (ou com
o que tinha na edição anterior), e as outras seguem normalmente. A data do dado de cada fonte está no
campo `source_dates` do `catalogo.json`, e a data de cada pacote, no campo `built_at`.

Se uma geração agendada falhar, a release anterior continua no ar e fica aberta uma
[issue](https://github.com/Murkiriel/pardal/issues) "Geração falhando" até a próxima passar. Se a geração
nem rodar, um segundo workflow (`vigia.yml`) abre a issue "Publicação parada" depois de 3 dias sem release nova.
As duas só contam se foi o robô do Actions que as abriu: uma issue de outra pessoa com o mesmo título não cala o aviso.

**Só a geração corrente é reproduzível.** O código, o Python 3.12, as dependências (todas, transitivas incluídas, com
versão exata e hash: `gerador/requirements.in` → `gerador/requirements.txt`, instaladas com
`pip install --require-hashes`) e as actions do GitHub (pelo SHA do commit) ficam travados, mas as fontes são
lidas ao vivo e não são arquivadas, e as cópias guardadas delas ficam só no cache do GitHub Actions, que some depois
de 7 dias sem uso. Uma geração antiga não se refaz: para ter o dado de uma data, guarde a release dela.

## Licença e atribuição

Os **dados** são uma base derivada do OpenStreetMap, distribuída sob a
**Open Database License (ODbL) 1.0** (texto em [`LICENSE`](LICENSE)).

- Cite "© colaboradores do OpenStreetMap" e as fontes da tabela abaixo.
- Se você publicar uma base derivada deste conjunto, ela precisa manter a ODbL.
- Cada zip da release traz um `LICENCA-DADOS.txt` com este aviso e as fontes daquele pacote; o banco SQLite traz
  a atribuição na tabela `meta`.

O **código** (pastas `gerador/` e `scripts/`) é **MIT** ([`gerador/LICENSE`](gerador/LICENSE)).

### Fontes

| Fonte | O que entra | Licença |
|---|---|---|
| OpenStreetMap (extratos da Geofabrik) | Radares, limites (`maxspeed`), pontes e túneis | ODbL 1.0 — © colaboradores do OpenStreetMap |
| DNIT — Controle de Velocidade (PNCV) | Radares das rodovias federais, com o sentido fiscalizado | Dado aberto governamental |
| DNIT — Sistema Nacional de Viação | Quilometragem das BRs, usada para casar com o Inmetro e para converter o sentido (crescente/decrescente) em rumo | Dado aberto governamental |
| PRF — Trechos aptos à fiscalização com radar portátil | A relação vigente (UF, BR, km inicial e final), posta na rodovia pelo SNV | Dado aberto governamental |
| PRF — Infrações | As multas de velocidade (art. 218) dos 12 meses mais novos, só a contagem por trecho apto ao radar portátil | Dado aberto governamental |
| PRF — Acidentes (agrupados por pessoa) | Os km com 5 ou mais acidentes com moto nos 12 meses mais novos, com os motociclistas mortos, só contagens | Dado aberto governamental |
| PRF — Radares fixos (planilha das concessões que a página oficial mostra) | A situação de cada equipamento das concessões federais (ativo, inoperante, estudo ou aferição vencidos) e a coordenada dos ativos; o radar inoperante ou vencido sai inativo, o ativo que nenhuma outra fonte tem entra com `source=PRF` | Sem licença escrita: tabela externa (Apps Script) apontada pela página da PRF |
| SIE-SC — Locais de operação do radar portátil | Rodovia SC, km e sentido; o km posto na via entre os marcos quilométricos do OSM | Dado aberto governamental |
| DNIT — Condições do Pavimento (ICM) | Os km com panela ruim ou péssima do levantamento mais novo, postos na rodovia pelo SNV | Dado aberto governamental |
| ANTT — Radar | Radares das concessões federais, com situação e sentido | CC-BY |
| ANTT — Sinalização | Placas de velocidade máxima das concessões federais, por sentido | CC-BY |
| Inmetro — PSIE, medidores de velocidade | Situação da aferição (ativo/inativo) e, nas rodovias federais e nas estaduais de SP (DER-SP), o limite do radar que não tinha nenhum na fonte dele; nos medidores com endereço urbano, a confirmação do radar, o limite e os radares que nenhuma outra fonte tem | Creative Commons |
| DER-SP / Artesp | Radares das rodovias estaduais, com o sentido fiscalizado e o limite (o da lista da página "Localização de radares" do DER) | Dado aberto governamental; a página "Localização de radares" não declara licença |
| Goinfra (DER-GO) — lista de equipamentos de fiscalização eletrônica ativos | Radares fixos e lombadas eletrônicas das rodovias estaduais de Goiás, com limite e o sentido fiscalizado (PDF da página "Relatório de equipamentos de monitoramento") | Sem licença escrita: publicação oficial da Goinfra, sem termo de reuso (ver `gerador/FONTES.md`) |
| DER-PE | Lombadas e redutores eletrônicos (limite 40 ou 60 km/h) e equipamentos mistos das rodovias estaduais de Pernambuco, em duas listas do site do DER | Dado aberto governamental |
| DER-SE, AGETO-TO, Detran-MA, SEINFRA-BA | Radares e lombadas eletrônicas das rodovias estaduais de Sergipe, Tocantins, Maranhão e Bahia, com limite | Dado aberto governamental |
| DER-MG | Radares fixos das rodovias estaduais e federais delegadas de Minas Gerais (rodovia + km, postos na via pela malha estadual da IDE-Sisema e pelo SNV, conferidos pelo município) | Dado aberto governamental |
| IDE-Sisema (SEMAD-MG) — rodovias estaduais e federais de Minas Gerais | Quilometragem das MG, para pôr os radares do DER-MG na via | Dado aberto governamental |
| Goinfra — malha rodoviária estadual (KMZ do mapa rodoviário) | Quilometragem das rodovias de Goiás, para converter o sentido em rumo | Sem licença escrita: publicação oficial da Goinfra, sem termo de reuso |
| IBGE — malha das unidades da federação (API de malhas) | Contorno de cada estado, para decidir em que estado fica cada ponto | Dado aberto governamental |
| IBGE — CNEFE, cadastro de endereços do Censo 2022 | Coordenada do endereço dos medidores do Inmetro que só informam rua e número ou um cruzamento | Dado aberto governamental |
| Prefeitura do Rio de Janeiro (IPP, SMTR/CET-Rio) | Limite por trecho de rua e radares da cidade | CC-BY 4.0 |
| Prefeitura de São Paulo (GeoSampa, CET) | Limite pela classificação viária (vias de trânsito rápido e arteriais) e os radares ativos da cidade (locais fiscalizados da CET, com limite e sentido centro/bairro; reserva: o CSV que a CET publica no GitHub) | Dado aberto municipal |
| BHTrans (Belo Horizonte) | Radares e detectores de avanço de sinal | CC-BY |
| Detran-DF | Radares e lombadas eletrônicas | Dado aberto governamental |
| Prefeituras de Fortaleza, Recife, João Pessoa e Curitiba | Radares urbanos | Dado aberto governamental |
| EPTC (Porto Alegre) | Radares fixos, lombadas eletrônicas e detectores de avanço de sinal, com limite (relatório público da EPTC) | Dado aberto municipal |
| Transalvador (Salvador) | Radares fixos, com limite (mapa de equipamentos da Transalvador) | Dado aberto municipal |
| SEMTRAN (Porto Velho) | Radares fixos, com a validade da aferição (planilha publicada pela SEMTRAN) | Dado aberto municipal |
| Prefeitura de Mogi das Cruzes (Secretaria de Mobilidade Urbana) | Radares fixos, lombadas eletrônicas e detectores de avanço de sinal, com limite e situação (lista do portal de dados abertos) | Dado aberto municipal (o portal não declara licença) |
| Prefeitura de Juiz de Fora (Secretaria de Mobilidade Urbana) | Radares fixos e mistos, com limite, do servidor de mapas da cidade; só os que o Inmetro confirma no mesmo endereço e sentido | Dado público do órgão (o servidor não declara licença) |
| Prefeitura de Santo André (Semob, Observatório da Mobilidade) | Radares fixos, lombadas eletrônicas e detectores de avanço de sinal, com limite, e os locais de parada sobre a faixa e restrição de caminhões (lista em PDF); o radar de velocidade sem aferição do Inmetro em dia fica de fora | Dado público do órgão (a página não declara licença) |
| Prefeitura de Joinville (Detrans) | Radares, lombadas eletrônicas e radares semafóricos, com limite, dos estudos técnicos (um PDF por local); só os que o Inmetro confirma no mesmo endereço | Dado público do órgão (a página não declara licença) |

## Projetos irmãos

Quatro geradores independentes de dados abertos do Brasil para uso offline, um pacote por UF:

- [**Carcará**](https://github.com/Murkiriel/carcara): o mapa base, em PMTiles.
- [**Andorinha**](https://github.com/Murkiriel/andorinha): as rotas, em tiles do Valhalla.
- [**Sabiá**](https://github.com/Murkiriel/sabia): a busca de lugares e endereços, em SQLite.
- **Pardal** (este): os radares e os limites de velocidade, em CSV, GeoJSON, KML, GPX e SQLite.

Os quatro dividem o país nas mesmas 27 UFs, pelos limites do IBGE, e publicam um `catalogo.json` com o `sha256` de
cada arquivo e o `bbox` de cada UF em `[lat_min, lon_min, lat_max, lon_max]`, no WGS84. Carcará, Andorinha e Sabiá
seguem o mesmo molde de catálogo e de release (`schema` 1, `build_id` como etiqueta da release, `release_url`,
`base` e `states`); o catálogo do Pardal tem formato próprio (`ufs`) e um `bbox` aproximado. O banco SQLite do Pardal
segue as convenções do Sabiá: coordenadas em inteiros × 100.000, latitude primeiro, e a mesma célula do zoom 13.

## English

**Pardal** is an open dataset of **speed cameras in Brazil** (fixed cameras, average-speed
sections, red-light cameras, with the enforced direction as a compass bearing) and **road speed limits**, with coordinates, as CSV, GeoJSON,
KML and GPX, for the whole country (`brasil/`) and per state (`estados/<UF>/`), plus one SQLite database per
state in the GitHub release (`pardal-<UF>.sqlite.zst`), ready-made files for iGO, Garmin and TomTom units
(`pardal-gps.zip`) and a list of what changed since the previous release (`mudancas.csv`). It merges
official Brazilian open data (DNIT, ANTT, Inmetro, state road agencies, city halls) with
OpenStreetMap. Coordinates are WGS84; mind the order: CSV columns are `lat,lng`, GeoJSON is
`[lng, lat]` and WKT is `lng lat`; the catalogue `bbox` is `[lat_min, lon_min, lat_max, lon_max]`. Regenerated daily as a GitHub release (when anything changed);
the files in the repository are updated weekly; releases older than 90 days are pruned, except the
weekly ones. Only the current generation is reproducible: dependencies are locked with hashes and actions
pinned by commit SHA, but the live sources are not archived. Data licensed under the ODbL 1.0; the generator code (`gerador/`, Python) under
MIT. Not an official source; road signs always prevail. Sister projects: basemap
([Carcará](https://github.com/Murkiriel/carcara)), routing ([Andorinha](https://github.com/Murkiriel/andorinha)) and
search ([Sabiá](https://github.com/Murkiriel/sabia)).

Map of all radars, with a link to report a wrong one: <https://murkiriel.github.io/pardal/>.

<sub>Palavras-chave: radares Brasil, lista de radares, localização de radares, base de
radares, radares fixos, pardais, lombada eletrônica, radar de trecho, avanço de sinal,
fiscalização eletrônica, limite de velocidade, velocidade máxima das vias, rodovias
federais, rodovias estaduais, DNIT, ANTT, Inmetro, DER, arquivo de radares para GPS, POI de
radar, sentido do radar, GPX, KML, CSV, GeoJSON, OpenStreetMap, dados abertos, Brazil speed cameras, speed
limits Brazil, open data.</sub>
