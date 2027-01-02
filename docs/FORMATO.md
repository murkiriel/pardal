# Formato dos arquivos

Colunas e convenções de tudo o que o Pardal publica. O resumo está no [README](../README.md); as medidas por estado, em
[QUALIDADE.md](QUALIDADE.md).

> **Ordem das coordenadas: muda conforme o formato.** Todas estão em **WGS84** (EPSG:4326), em graus
> decimais; os dados oficiais em SIRGAS 2000 entram sem conversão (a diferença para o WGS84 fica abaixo
> de 1 m).
>
> | Formato | Ordem | Exemplo |
> |---|---|---|
> | **CSV** (colunas) | **`lat,lng`** (estruturas: `lat1,lng1,lat2,lng2`) | `-16.680000,-49.250000` |
> | **GeoJSON** (`radares.geojson`, `ufs.geojson`, saída do `to_geojson.py`) | **`[lng, lat]`**, como manda o padrão (RFC 7946), inclusive o `end` dos radares de trecho | `[-49.25, -16.68]` |
> | **WKT** (coluna `wkt` dos CSVs de trechos) | **`lng lat`** (x y), pontos separados por vírgula | `LINESTRING(-49.25000 -16.68000, -49.24800 -16.68100)` |
> | KML | `lng,lat,altitude`, como manda o padrão | `<coordinates>-49.25,-16.68,0</coordinates>` |
> | GPX | atributos `lat` e `lon` | `<wpt lat="-16.68" lon="-49.25">` |
>
> Num mesmo pacote há as duas ordens: o `radares.csv` traz `lat,lng` e o `limites_trechos.csv`, no WKT,
> `lng lat`. Trocar a ordem põe o ponto em outro lugar do planeta sem dar erro.

**Radares (CSV):** `lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg`

| Coluna | Significado |
|---|---|
| `kind` | `FIXED` (radar de velocidade ou lombada eletrônica), `SECTION` (radar de trecho, o que mede a velocidade média entre dois pontos, com o fim em `end_lat,end_lng`; hoje nenhuma fonte do Brasil traz um), `RED_LIGHT` (avanço de sinal) |
| `limit_kmh` | Limite fiscalizado, quando a fonte informa (veículo leve) |
| `source` | De onde veio o ponto (`OSM`, `DNIT`, `ANTT`, `DER-SP`, `RIO`, `INMETRO`, `PRF`…). Quando mais de uma fonte traz o mesmo radar, elas vêm juntas com `+` (ex.: `DNIT+OSM`, confirmado por duas fontes independentes). `INMETRO` sozinho é um radar que só o cadastro de aferições do Inmetro conhece, com a posição tirada do endereço (ver as [perguntas frequentes](../README.md#perguntas-frequentes)) |
| `active` | `0` quando o radar está desativado ou com a aferição do Inmetro vencida |
| `direction_deg` | Sentido fiscalizado: rumo do trânsito que o radar fiscaliza, inteiro de 0 a 359 em graus a partir do norte (0 = norte, 90 = leste, 180 = sul, 270 = oeste). **Vazio não quer dizer "os dois sentidos"**: ver "Sentido do radar" abaixo |

No GPX e no KML entram só os radares ativos, com o nome no formato "Radar 60 km/h" e o
sentido na descrição ("sentido 92° (leste)"). O GeoJSON tem todos, com as mesmas informações nas
propriedades (`direction_deg` vazio vira `null`).

**Sentido do radar (`direction_deg`).** O que o arquivo traz é só o rumo do trânsito fiscalizado; não
traz uma margem de tolerância. O sentido vem das fontes oficiais que o informam ("crescente/decrescente"
do km no DNIT, na ANTT, na planilha das concessões da PRF e no DER-GO, Norte/Sul/Leste/Oeste na
Artesp, faixas por sentido no DER-SP, centro/bairro na CET de São Paulo), convertido em rumo pela
geometria da via no ponto do radar (SNV do DNIT, malha estadual da Goinfra e OpenStreetMap). A tag `direction` dos radares do OpenStreetMap não é
usada: medida contra as fontes oficiais, ela aponta o sentido contrário na maioria das rodovias (muitos
mapeadores marcam para onde a câmera olha). Na edição de 01/01/2027, 15% dos radares ativos têm o campo
preenchido (por estado, em [QUALIDADE.md](QUALIDADE.md)).

- **Vazio mistura dois casos que hoje não dá para separar:** o radar vale para os dois sentidos (a fonte
  diz isso, ou duas fontes trazem o mesmo radar em sentidos opostos) **ou** o sentido é desconhecido (a
  fonte não informa, ou informa mas o rumo não pôde ser calculado). Trate vazio como "pode valer para os
  dois sentidos" e avise nos dois.
- **90° é a regra do gerador, não a do app.** Ao juntar fontes, o gerador considera opostos dois
  sentidos que diferem em mais de 90°: duas fontes com o radar no mesmo ponto e sentidos opostos viram
  um radar sem sentido (os dois), e dois radares próximos (o do OpenStreetMap e o oficial, ou os de dois
  órgãos) só viram um se os sentidos conhecidos diferirem em até 90°.
- **No app, a recomendação é 60°** (ver [Para quem faz app de alerta](PARA_APPS.md)): com o campo preenchido, ignore o
  radar só se o rumo do veículo diferir dele em mais de 60°, e só com GPS preciso e em movimento. É
  uma sugestão, não uma propriedade do dado; a margem é mais estreita que os 90° porque, perto de 90°,
  o veículo está atravessando a via do radar, não seguindo por ela.

**Limites (CSV):** `lat,lng,limit_kmh,source,estimated,limit_low_kmh,direction_deg`. Cada ponto
marca o limite naquele lugar da via; o valor vale até o próximo ponto. Onde há dado oficial
(placas das concessões federais, velocidade regulamentada das ruas do Rio de Janeiro e de São
Paulo), ele substitui o do OpenStreetMap naquele trecho. As placas de 40 km/h ou menos das concessões ficam de
fora: conferidas nos radares, quase nunca são o limite da pista (`gerador/FONTES.md`, "Placas da ANTT").

| Coluna | Significado |
|---|---|
| `source` | `ANTT`, `RIO`, `CET-SP`, `OSM` (valor sinalizado no mapa), `OSM:zone` ou `OSM:class` (estimados) |
| `estimated` | `1` quando o valor **não é sinalizado**: foi estimado pela regra do Código de Trânsito para aquele tipo de via (rodovia, avenida, via local), porque a via não tem limite cadastrado. `0` para valor sinalizado ou oficial |
| `limit_low_kmh` | Só nos estimados: a mesma estimativa pelo lado baixo da faixa legal, para quem prefere errar para o lado cauteloso (ex.: 80 onde o típico é 100) |
| `direction_deg` | Preenchido quando a placa vale só para um sentido (rumo do trânsito em graus, como nos radares). Nas rodovias concedidas em que cada sentido tem um limite diferente, e nas vias do OpenStreetMap marcadas com um limite por sentido (`maxspeed:forward`/`maxspeed:backward`), há um ponto para cada sentido no mesmo lugar. Vazio = vale para os dois sentidos |

Os estimados cobrem só a rede principal (autoestradas, troncos, primárias, secundárias e
terciárias). Estradas rurais sem classificação e ruas de bairro ficam sem estimativa.

**Limites como trechos (CSV, só por estado):** `limit_kmh,source,estimated,limit_low_kmh,direction_deg,highway,oneway,wkt`.
Os mesmos limites do `limites.csv`, mas como a via: cada linha é um trecho (`wkt` = `LINESTRING(lng lat, ...)`, WGS84, cinco
casas, ~1 m) com o limite que vale ao longo dele, para o app encaixar a posição na via mais perto em vez de adivinhar a via
por um ponto (que erra em rua paralela, cruzamento, viaduto e marginal). O `limites.csv` continua igual.

| Coluna | Significado |
|---|---|
| `limit_kmh` | Limite do trecho |
| `source` | Como em `limites.csv`: `ANTT`, `RIO`, `CET-SP`, `OSM`, `OSM:zone` ou `OSM:class` |
| `estimated` | `1` quando o valor foi estimado pelo tipo da via (não é sinalizado), como em `limites.csv`; `limit_low_kmh` é a estimativa do lado baixo |
| `direction_deg` | Preenchido quando o limite vale só para um sentido (placa de um lado, `maxspeed:forward`/`backward` diferentes): rumo médio do trânsito, 0-359. Nesses trechos a linha vem **desenhada no sentido do trânsito**; para casar, use o rumo do segmento da linha mais perto da posição, não só este resumo. Vazio = vale para os dois sentidos |
| `highway` | Classe da via no OpenStreetMap (`motorway`, `primary`, `residential`...); vazia nas fontes oficiais que não a informam (`ANTT`, `RIO`, `CET-SP`). Serve para casar a via do app (ou do roteador) com o trecho e para escolher entre vias paralelas |
| `oneway` | `1` via de mão única (a linha segue o trânsito), `0` mão dupla (o sentido do desenho não quer dizer nada); vazio na fonte oficial que não informa |

Exemplo (uma avenida de mão dupla com 60 km/h sinalizado no OSM, e um sentido de uma via com 40 km/h estimado):

```
limit_kmh,source,estimated,limit_low_kmh,direction_deg,highway,oneway,wkt
60,OSM,0,,,primary,0,"LINESTRING(-49.25000 -16.68000, -49.24800 -16.68100)"
40,OSM:class,1,40,90,tertiary,0,"LINESTRING(-49.30000 -16.70000, -49.29500 -16.70000)"
```

As vias contíguas de mesmo limite, classe e sentido vêm juntas numa linha só (no máximo ~5 km); a geometria é simplificada
a 3 m (as curvas ficam, os vértices de reta saem). Onde há trecho oficial (placas da ANTT sobre a rota do SNV, ruas do Rio de
Janeiro, vias de trânsito rápido e arteriais de São Paulo), a linha do OpenStreetMap que ele cobre (a até 50 m, na mesma
orientação) não entra: se há duas linhas na mesma via, a oficial vale. Uma linha que cruza a divisa de dois estados vem nos
dois pacotes. Não há versão do Brasil inteiro (somados os estados, ~172 MB; o maior estado, Minas Gerais, tem ~31 MB).

**Onde baixar:** o `limites_trechos.csv` **não fica no repositório** (seriam ~172 MB mudando a cada geração). Ele vai só no zip de
cada estado da release (sai todo dia com dado novo): `https://github.com/Murkiriel/pardal/releases/latest/download/pardal-<UF>.zip`, dentro dele
`<UF>/limites_trechos.csv` (comprimido, SP cai de 29 MB para ~6 MB). No `catalogo.json`, a entrada `limit_lines` de cada estado
traz `release_asset` (o nome do zip), `asset_path` (o caminho dentro dele) e `bytes`, `sha256` e `count` do CSV
descompactado, para conferir depois de extrair (pacote no schema 10).

**Câmeras de fiscalização sem velocidade (CSV, só por estado):** `lat,lng,kind,source,active`. Locais oficiais de câmera que
fiscalizam **outra infração** que não excesso de velocidade nem avanço de sinal (esses são os radares do `radares.csv`):
um local com várias infrações vira uma linha por infração. `kind`: `BUS_LANE` (faixa exclusiva de ônibus), `NO_TURN`
(conversão proibida), `NO_U_TURN` (retorno proibido), `MANDATORY_TURN` (conversão obrigatória), `STOP_ON_CROSSWALK` (parada
sobre a faixa de pedestres), `ROAD_ROTATION` (rodízio), `TRUCK_RESTRICTION` (restrição de caminhão: zona, faixa ou peso),
`CHARTER_RESTRICTION` (zona de restrição de fretados), `MOTORCYCLE_RESTRICTION` (restrição a motocicletas) ou `OTHER`.
`source`: `CET-SP:CAM` (São Paulo), `BHTRANS:CAM` (Belo Horizonte), `CURITIBA:CAM` ou `SANTO-ANDRE:CAM`, um código próprio por fonte,
nunca o do radar do mesmo órgão. `active`: só entram locais em operação, então é sempre `1` (a coluna acompanha o `radares.csv`). O
mesmo local pode estar nos dois arquivos, no `radares.csv` por um tipo de infração e aqui por outro. Só São Paulo, Belo
Horizonte, Curitiba e Santo André publicam esses locais com coordenada; para os demais estados o arquivo não existe. No `catalogo.json`,
a entrada `enforcement_cameras` (pacote no schema 11).

**Contornos dos estados (`brasil/ufs.geojson`):** `FeatureCollection` com uma feição por UF (`properties`: `uf`, `name`;
geometria `Polygon` ou `MultiPolygon`), a malha oficial do IBGE simplificada a 0,02° (~2 km; o desvio medido chega a ~3 km)
e com quatro casas decimais: ~130 KB. Serve para o app descobrir em que estado está e quais pacotes baixar, não para dizer se
um ponto está dentro da divisa. O `catalogo.json` aponta para ele na chave `ufs_geojson` (`file`, `bytes`, `sha256`).

**Estruturas (CSV):** `lat1,lng1,lat2,lng2,kind`, com `kind` = `BRIDGE` ou `TUNNEL`.

**Lombadas (CSV, só por estado):** `lat,lng,kind`, do OpenStreetMap (`traffic_calming`): o que faz o veículo
pular, não o que só estreita a via. `kind` = `BUMP` (lombada curta, quebra-molas), `HUMP` (lombada longa), `TABLE`
(faixa elevada), `CUSHION` (almofada, lombada com vãos), `RUMBLE_STRIP` (sonorizador) ou `UNSPECIFIED` (marcada sem
tipo). A faixa elevada desenhada como linha vira o ponto do meio. No `catalogo.json`, a entrada `bumps` de cada
estado que tem alguma (pacote no schema 3; quem lê o schema 2 ignora a chave).

**Pontos de atenção (CSV, só por estado):** `lat,lng,kind`, do OpenStreetMap. `kind` = `LEVEL_CROSSING` (passagem de
nível: a via cruza a linha férrea, `railway=level_crossing`), `CURVE` (curva perigosa), `DANGEROUS_JUNCTION`
(cruzamento perigoso), `ANIMAL_CROSSING` (travessia de animais), `SCHOOL_ZONE` (área escolar), `FALLING_ROCKS` (queda
de barreira), `SPEED_DISPLAY` (painel que mostra a velocidade, `highway=speed_display`) ou `HAZARD` (outro perigo
sinalizado no mapa, `hazard=*`: pista escorregadia, neblina, alagamento...). Um trecho desenhado como linha vira o ponto
do meio. Semáforos não entram (são dezenas de milhares e não pedem aviso). Na geração de 2026-11-08: 19.174 pontos no
Brasil, 17.391 deles passagens de nível; os perigos marcados com `hazard=*` ainda são poucos no OSM do Brasil (cerca de
1.800). No `catalogo.json`, a entrada `hazards` (pacote no schema 9).

**Pedágios (CSV, só por estado):** `lat,lng,kind,name,source`. As praças das rodovias federais concedidas vêm da ANTT
(com o nome da praça, só as ativas) e as demais do OpenStreetMap (`barrier=toll_booth`, `highway=toll_gantry`); o
mesmo pedágio nas duas fontes, a até 300 m, fica um só, com o nome da ANTT. Quando a ANTT dá a coordenada arredondada
(duas casas decimais), a posição é a da praça do OSM que arredonda para o mesmo ponto (`source` = `ANTT+OSM`). `kind` =
`PLAZA` (praça com cabine) ou `FREE_FLOW` (pórtico eletrônico, sem parar). Sem preço: as tabelas de tarifa publicadas estão
desatualizadas. No `catalogo.json`, a entrada `tolls` (pacote no schema 4).

**Trechos aptos ao radar portátil (CSV, só por estado):** `road,km_from,km_to,valid_from,wkt,speed_fines_12m`. A relação que a PRF
publica (Res. Contran 798/2020, art. 7º): os trechos das rodovias federais onde a fiscalização de velocidade com
equipamento portátil **pode** acontecer, não a posição de um radar. `road` é a BR (`BR-060`), `km_from`/`km_to` o
trecho na quilometragem do SNV, `valid_from` o início da validade da lista vigente da PRF e `wkt` a linha da rodovia
entre os dois km (`LINESTRING(lng lat, ...)`, pelo SNV do DNIT; simplificada a 15 m). O trecho que atravessa duas linhas
do SNV vira um pedaço por linha; contornos e acessos ("BR-101 (Contorno viário)") ficam de fora (o km não é o da BR).
`speed_fines_12m` (desde o schema 7) são as multas de velocidade (art. 218 do CTB) que a PRF aplicou nos km do trecho
nos 12 meses mais novos dos dados abertos dela, só a contagem: diz onde a PRF de fato fiscaliza, não onde haverá radar;
vazio quando a fonte faltou na geração, `0` quando não houve multa. Em SC entram também os locais do radar portátil
nas rodovias estaduais que a SIE publica (`road` = `SC-401`...): cada local vira o trecho entre os dois marcos
quilométricos do OSM que o cercam, pelo caminho da rodovia, sem as multas. No `catalogo.json`, a entrada `portable_radar`
(pacote no schema 5).

**Trechos com buracos (CSV, só por estado):** `road,km_from,km_to,direction,level,month,wkt`. Do levantamento mensal
de condições do pavimento do DNIT (ICM), os km com **panela (buraco) ruim ou péssima**, juntados quando seguidos na mesma
rodovia e sentido. `direction` é o sentido avaliado (`INCREASING` ou `DECREASING` do km), `level` = `BAD` (ruim) ou
`VERY_BAD` (péssimo, o pior do trecho), `month` o mês do levantamento e `wkt` a linha da rodovia pelo SNV, desenhada no
sentido do tráfego. Só a malha do DNIT (as concessões não entram no levantamento). No `catalogo.json`, a entrada
`potholes` (pacote no schema 6).

**Trechos com muitos acidentes com moto (CSV, só por estado):** `road,km_from,km_to,accidents,rider_deaths,months,wkt`.
Dos dados abertos de acidentes da PRF (o corte por pessoa), os km de rodovia federal com 5 ou mais acidentes com
motocicleta, motoneta ou ciclomotor nos 12 meses mais novos publicados, juntados quando seguidos na mesma BR.
`accidents` é a soma desses acidentes no trecho, `rider_deaths` os motociclistas mortos neles, `months` a janela
(`AAAA-MM/AAAA-MM`) e `wkt` a linha da rodovia pelo SNV. Só contagens por lugar, sem data, hora nem pessoa. No
`catalogo.json`, a entrada `moto_accidents` (pacote no schema 8).

**Banco SQLite por estado (só na release):** `pardal-<UF>.sqlite.zst`, ao lado do zip de cada
estado na release. Os mesmos
registros de todos os arquivos do estado (inclusive os trechos de limite) numa tabela só, com id estável entre gerações, índice
por célula (zoom 13) para buscar por proximidade, os trechos sem WKT e, por registro, sentido (`direction_scope`), precisão,
confiança e data do dado. Abre no SQLite do Android 10 (3.22). No `catalogo.json`, a entrada `sqlite` de cada estado
(`release_asset`, `bytes`, `sha256`, `uncompressed_bytes`, `schema_version`). Os CSVs continuam iguais. Formato, regra do
id e limitações em [`FORMATO_SQLITE.md`](FORMATO_SQLITE.md).

**Catálogo (`catalogo.json`, `schema` 2):** `built_at` (a geração, em UTC), `source_dates` (a data do dado de cada
fonte), `ufs_geojson` (o contorno dos estados) e `ufs`, com uma entrada por UF e uma `BR` (o Brasil inteiro). Cada
entrada traz `name`, `bbox`, `built_at`, `coverage` (`level`: de que esfera vêm os radares, `federal`, `state` e
`municipal`, juntos com `+`; `sources`: as fontes que entraram no pacote da UF, **inclusive as de órgão de um estado vizinho cujo radar está colado na divisa**, como o `SEINFRA-BA` em PE: o `level` só conta o órgão da própria UF, o `sources` não filtra por UF), `counts` e, para cada arquivo, `file`, `bytes`, `sha256` e
`count`; os que só existem na release (`limit_lines`, `sqlite`) trazem `release_asset` no lugar de `file`. O `bbox` é
`[lat_min, lon_min, lat_max, lon_max]`, **latitude primeiro**, no WGS84, ao contrário do GeoJSON. É um retângulo
aproximado da UF: difere em até 0,07° do retângulo da malha do IBGE e deixa de fora as ilhas oceânicas de PE e do
ES. Serve para uma triagem; para saber em que estado fica um ponto, use o `ufs.geojson`.

Todos em UTF-8, coordenadas em graus decimais WGS84, na ordem de cada formato (ver o quadro no começo
desta seção: CSV `lat,lng`; GeoJSON `[lng, lat]`; WKT `lng lat`).

## Arquivos que vão só na release

Fora do catálogo (o `catalogo.json` não os lista); confira pelo `SHA256SUMS.txt`.

**`pardal-gps.zip`:** os radares ativos prontos para o aparelho, numa pasta para o Brasil e uma por estado:
`speedcam.txt` (iGO), `pardal-<área>-garmin.csv` (Garmin, pelo POI Loader) e `pardal-<área>.ov2` (TomTom). Textos sem
acento. No `speedcam.txt`, `DIRTYPE` é sempre `0` (avisa nos dois sentidos): não há especificação oficial do iGO e as
fontes não concordam sobre o que `DIRECTION` quer dizer.

**`mudancas.csv`:** os radares que mudaram desde a release anterior:
`change,uf,lat,lng,kind,limit_kmh,source,active,direction_deg,before_lat,before_lng,before_kind,before_limit_kmh,before_active,before_direction_deg`.
`change` = `NEW` (novo), `REMOVED` (saiu), `MOVED` (mudou de lugar; a até 300 m, mesmo tipo e fonte em comum) ou `CHANGED`
(a até 30 m, mudou tipo, limite, situação ou sentido). As colunas `before_*` só vêm em `MOVED` e `CHANGED`; em `REMOVED`,
as primeiras colunas são as do radar que saiu. A coluna `uf` é pelo contorno simplificado (erra até ~3 km na divisa).
