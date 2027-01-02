# Investigação de fontes — radares, limites e estruturas (2026-09-29)

Levantamento para a nova geração dos pacotes antes de publicar o conjunto de dados. Cada
fonte abaixo foi **baixada e aberta** (não só vista num buscador), salvo onde indicado.

Base atual (pacotes de 2026-09-09): 15.702 radares (9.841 OSM, 1.708 DNIT, 1.647 DER-SP,
1.113 ANTT, 1.018 DER-GO, 193 Fortaleza, 79 Recife, 75 João Pessoa, 28 DER-PE), 1,24 milhão
de pontos de limite, 126 mil estruturas.

## Referência nacional: Inmetro (PSIE)

`https://servicos.rbmlq.gov.br/dados-abertos/{UF}/medidores.json` — JSON mensal por UF,
licença Creative Commons (metadados: `dados-abertos/metadados_medidores_velocidade.pdf`).
Todo medidor de velocidade aferido no país, de qualquer órgão: local (`LocalVerificacao`,
rodovia+km ou endereço), município, faixas com sentido e **velocidade**, validade da
aferição e último resultado. **Sem coordenada.** (DF volta vazio; está dentro de GO.)

| | Fixos | Válidos e aprovados em 2026-09-29 | Com rodovia+km |
|---|---|---|---|
| Brasil (26 UFs) | 34.043 | **17.118** | 8.192 |
| GO (inclui Brasília) | 5.433 | 2.760 | 1.709 |
| SP | 8.619 | 4.554 | 1.482 |
| MG | 3.287 | 1.633 | 963 |

Usos: (1) marcar radar ativo/inativo pela aferição, cruzando com as fontes com coordenada;
(2) achar radares que nenhuma outra fonte tem, georreferenciando rodovia+km (ver abaixo) e
endereços (geocodificador).

O km vem escrito de vários jeitos: "KM 027+244M", "KM 181,000" e também com os metros por extenso ou depois de vírgula
e espaço ("KM:081 METROS:890", "KM 275, 130"). Até 2026-12-24 o gerador lia só o km inteiro desses últimos: 292 dos 16.756
medidores fixos com rodovia (cópia de 2026-11-08; 197 deles em SP) ficavam até 1 km fora do lugar. Lidos certos
(`lrs.parse_km`), nenhum dos 1.487 radares de BR que casam com medidor nos sete estados com esses textos muda de situação
nem de limite, e 8 radares do DER-SP, que tomam o limite do medidor pelo km, passam a tomar o do medidor certo.

Os medidores de Brasília estão no arquivo de Goiás, e o km deles é o da rodovia no DF, que recomeça na divisa. Até 2026-12-28 o
gerador os procurava como de Goiás: dos 239 radares do DF em BR (edição de 2026-12-27), nenhum achava medidor. Pela UF do lugar
(`Meter.state`), 42 são confirmados e 18 dos que saíam sem limite ganham o do medidor (nas BRs 020, 040, 070, 080 e 251). Em
Goiás nada muda.

## A — Com coordenada, prontas para o gerador

| Fonte | O que tem | Formato / licença |
|---|---|---|
| **ANTT — sinalização** (`dados.antt.gov.br/dataset/sinalizacao`) | **14.721 placas de velocidade máxima** das concessões federais: lat/lng, limite leve e pesado, sentido, situação | KMZ até 2026-12-08, depois CSV ou JSON (ver "Placas da ANTT"), CC-BY, 2026-09-11 |
| **Prefeitura do Rio — trechos de logradouro** (`pgeo3.rio.rj.gov.br/arcgis/rest/services/CadLog/Trechos_Logradouros/MapServer/0`) | `velocidade_regulamentada` em **111.973 de 132.064 trechos** (85% da cidade) | ArcGIS REST; licença a confirmar |
| **Belo Horizonte — fiscalização eletrônica** (`ckan.pbh.gov.br`, `fiscalizacao-eletronica`) | 448 equipamentos: tipo (velocidade, avanço de sinal, faixa exclusiva), limite | CSV mensal, UTM 31983, CC-BY |
| **Belo Horizonte — redutor de velocidade** | 4.748 lombadas físicas | CSV mensal, CC-BY |
| **DF — Detran (ArcGIS `Base_DETRAN`)** | 1.125 radares (lat/lng, limite) + 1.230 lombadas eletrônicas | ArcGIS REST, dados de 2019 |
| **DF — portal de dados abertos** | versão atual do mesmo cadastro | CSV; o portal bloqueia download automático (baixar no navegador) |
| **Mogi das Cruzes — lista de radares da Prefeitura** (`dados.mogidascruzes.sp.gov.br`, conjunto "Dados sobre radar", desde 2026-11-17) | 39 equipamentos (33 em operação): coordenada, tipo, limite, situação, sentido nominal | CSV Latin-1 (`;`); o CKAN diz "Nenhuma Licença Fornecida" |
| **Curitiba — fiscalização eletrônica da Setran** (`transito.curitiba.pr.gov.br/fiscalizacaoeletronica`, desde 2026-10-05) | 308 pontos em operação: coordenada, identificação, o que fiscaliza (velocidade, avanço de sinal, parada na faixa, conversão), limite | Página HTML (a lista inteira numa página só) |
| **Porto Alegre — EPTC, medidores eletrônicos de velocidade** (relatório Power BI público ligado à página da EPTC, desde 2026-10-05) | 155 medidores: coordenada, sentido, limite, tipo (pardal, lombada, DAS, portátil), situação | Power BI "publicar na web", como o da CET-SP |
| **DER-SE** (`der.se.gov.br/localizacao-de-radares-fixos`, desde 2026-11-08) | 149 radares e lombadas das rodovias estaduais: coordenada, rodovia e km (o limite saiu da lista em dezembro de 2026) | Planilha Google publicada na web (HTML das abas) |
| **AGETO-TO** (`to.gov.br/ageto/lista-de-radares`, desde 2026-11-08) | 58 radares, barreiras eletrônicas e mistos das rodovias estaduais: coordenada, limite, nº Inmetro | PDF |
| **Detran-MA** (página de fiscalização eletrônica, desde 2026-11-08) | 33 radares das rodovias estaduais: coordenada, limite, sentido nominal | PDF |
| **SEINFRA-BA** (`ba.gov.br/infraestrutura/12046/mapas`, desde 2026-11-08) | 78 radares das rodovias estaduais: coordenada, limite, rodovia + km | PDF (o KML vem num RAR) |
| **Transalvador** (mapa de pórticos do transonline, desde 2026-11-08) | 102 radares de Salvador: coordenada, limite, série | Página HTML (marcadores do Google Maps) |
| **SEMTRAN Porto Velho** (página "radares fixos", desde 2026-11-08) | 39 radares: coordenada, validade da aferição | PDF |
| **DER-GO / GOINFRA — lista de equipamentos ativos** (`goias.gov.br/goinfra/relatorio-de-equipamentos-de-monitoramento-da-goinfra`, desde 2026-11-22; antes, dois FeatureServers ArcGIS) | 1.102 linhas (uma por faixa) de radares fixos e lombadas eletrônicas das rodovias estaduais: coordenada, limite, sentido Crescente/Decrescente, rodovia, km e SRE; viram 864 radares | PDF; publicação oficial sem licença nem termo de reuso declarado |
| **Juiz de Fora — cadastro da Prefeitura** (`sisurb.pjf.mg.gov.br/server/rest/services/mob_radares/MapServer/0`, desde 2026-12-25) | 75 pontos (69 de velocidade): coordenada, endereço, sentido nominal, tipo, limite. É a rede de 2022: entram os 32 que o Inmetro confirma | ArcGIS REST, sem token; sem licença declarada |
| **Santo André — lista da Semob** (`portais.santoandre.sp.gov.br/observatoriomob`, "Fiscalização Eletrônica de Trânsito", desde 2026-12-25) | 79 linhas (uma por equipamento e sentido): coordenada, limite, série e o que fiscaliza; viram 67 pontos de velocidade ou avanço de sinal | PDF; dado público do órgão, sem licença declarada |
| **Joinville — estudos técnicos da Prefeitura** (`joinville.sc.gov.br/publicacoes/estudos-tecnicos-equipamentos-de-fiscalizacao-eletronica-radares-e-lombadas`, desde 2026-12-25) | 114 PDFs, um por local e sentido: endereço, coordenada, sentido e velocidade; 3 sem coordenada legível | **Sim, só o que o Inmetro confirma** (105 radares em 2026-12-25; detalhe abaixo) |

## B — Rodovia + km (precisam de referência linear)

- **DER-MG**: 708 radares fixos com limite (tabela HTML, atualizada 2026-09-29).
- **DAER-RS, fixos e lombadas** (conferido em 2026-11-08): ao contrário do que a linha abaixo dizia, a
  página `daer.rs.gov.br/pardais` liga um PDF com cada pardal por rodovia RS + km (60 equipamentos, com
  série e nº Inmetro), e `localizacao-das-lombadas` outro com 131 redutores. Sem coordenada.
- **DER-ES** (`servicos.der.es.gov.br/Radares.aspx`, conferido em 2026-11-08): 392 registros com código,
  endereço com rodovia + km, faixas, tipo, velocidade e série; sem coordenada.
- **DER-RJ, radar portátil** (`sgitp.der.rj.gov.br/radares-portateis`): 41 locais por rodovia + km; o
  certificado do site estava vencido em 2026-11-08.
- **DER-PR, DAER-RS, DER-ES**: listas em PDF (a obrigação vem da Res. Contran 798/2020).
  DAER-RS não publica o ponto exato dos pardais, só os trechos.
  DER-PR (conferido em 2026-10-09): a página "Fiscalização por equipamento fixo" traz um só PDF, o da EPR Litoral
  Pioneiro (12 controladores nas PR-407, PR-151 e PR-092, rodovia + km, sem coordenada). É concessão federal da ANTT:
  nos sete municípios do PDF o pacote do PR já tem os radares da ANTT (Arapoti 4, Sengés 2, Siqueira Campos 2, Castro,
  Carambeí, Piraí do Sul, Paranaguá). Sem ganho; e sem malha estadual do PR com km em aberto, o km não teria onde cair.
  (A malha existe, achada em 2026-11-23 e medida em 2026-12-24: ver "DER-PR — a malha das rodovias estaduais" abaixo.)
- **SIE-SC, radar portátil** (conferido em 2026-10-09): SC não tem radar fixo estadual; a SIE publica os locais de
  operação do radar portátil da PMRv (`sie.sc.gov.br/webdocs/sie/consultamultas/radares/`, PDF de 12 páginas, válido
  desde 16/05/2023): 596 pontos em rodovias SC, cada um com código, rodovia, km, sentido (crescente/decrescente),
  município e limite. Sem coordenada e sem malha estadual com km em aberto; o OSM tem 3.958 marcos quilométricos
  (`highway=milestone` com `distance` e `ref`) em 67 rodovias SC: 462 dos 596 pontos ficam entre dois marcos da própria
  rodovia, 327 com marco a até 5 km dos dois lados (SC-161, SC-157, SC-453, SC-305 sem marcos). Posição: pelo caminho
  das vias `ref=SC-N` entre os dois marcos, não pela reta, e numa pista só quando a rodovia é duplicada (até 28/12/2026 a
  SC-401 saía com 20,5 km de linha entre os marcos do 30 e do 31).
- **Inmetro**: 8.192 válidos com rodovia+km no país.

Referência linear disponível:
- **Federais: SNV Rotas do DNIT** (`servicos.dnit.gov.br/dnitcloud`, pasta "SNV Rotas",
  `rota_202607A.zip`) — 733 rotas PolylineM com o km em cada vértice → interpolação exata.
  A base geométrica (`202607A.zip`, 7.673 trechos) traz `est_coinc` (estadual coincidente).
- **Estaduais**: sem base nacional. Marcos quilométricos no OSM (`highway=milestone`):
  ~11.400 (SC 3.968, SP 1.575, sul federais 1.526; resto esparso). SREs estaduais achados:
  DAER-RS (i3geo), SC (DEINFRA, já importado no OSM); MT (servidor Sinfra fora do ar);
  MG (IDE-Sisema, sem km confirmado).

## C — Só endereço (precisam de geocodificação)

- **Rio de Janeiro** (SMTR/CET-Rio): PDF de 36 páginas com endereço, código e limite
  (atualizado 2026-09-11). A própria prefeitura tem geocodificador com número de porta
  (`pgeo3.../Geocode/Geocode_NP`, `Geocode_Logradouros_WGS84`).
- **Inmetro**: ~8.900 válidos com endereço urbano (Brasília 1.013, Goiânia 291, …).
- CET-SP (mapa), Goiânia (consulta na tela) — sem arquivo aberto. Salvador saiu desta lista em
  2026-11-08 (seção A): o mapa de pórticos da Transalvador traz a coordenada de cada radar.
- Manaus (IMMU, página "Consulta Aferição dos Radares", `immu.manaus.am.gov.br/index.php?r=site%2Finforadar`),
  Aracaju (SMTT, `smtt.aracaju.se.gov.br/wp-json/smtt/v1/radares`, 44 medidores com situação e limite),
  Araguaína-TO (PDF da ASTT): endereço e sentido, sem coordenada (achados em 2026-11-08, ver abaixo).
  Curitiba e Porto Alegre saíram desta lista em 2026-10-05 (seção A): a página da Setran passou a trazer
  a coordenada, e o relatório Power BI da EPTC tem a tabela dos medidores com ela.

## D — Indisponíveis agora

- ~~**Seinfra-BA**~~: voltou depois da eleição; entrou como fonte em 2026-11-08 (seção A, pela lista
  em PDF de 15/09/2026).
- **SC**: sem radar em rodovia estadual há 14 anos; contrato de retomada suspenso em maio/2026.
- DNIT: o portal só tem `controle-de-velocidade` como dado útil (já usado); sem inventário
  de placas das federais não concedidas.

## Descartadas (licença)

MapaRadar (CC BY-NC-ND), radarnobrasil.com e RecursoDeMulta (colaborativos, sem licença de
redistribuição), bases comerciais, Waze/Google (sem API, termos proíbem).

## Recomendação para esta geração

1. **Entrar agora** (baixo esforço, alto ganho): placas de velocidade da ANTT, trechos do Rio,
   BH (radares + lombadas), DF Detran (ArcGIS), e Inmetro como **status ativo/inativo**
   cruzando por município + rodovia + km com as fontes que já têm coordenada.
2. **Referência linear federal (SNV Rotas)**: georreferenciar os registros "BR-xxx km" do
   Inmetro e do DER-MG que não casarem com nenhuma coordenada existente.
3. **Estaduais por marcos do OSM** onde houver densidade (SC, SP); resto fica para quando
   houver SRE com km.
4. **Geocodificação**: Rio pelo geocodificador da prefeitura; o resto depois.
5. Rodar de novo depois da eleição para BA e outros sites suspensos.

## Resultado da implementação (2026-09-29)

| Frente | O que entrou | Medição |
|---|---|---|
| Placas ANTT | `sources/antt_placas.py`: placa projetada na rota do SNV da própria BR, vale até a próxima do mesmo sentido (máx. 10 km), pontos a cada 200 m; sentidos em desacordo não emitiam nada (desde a seção "Sentido" abaixo: um ponto por sentido) | 14.517 placas ativas, 13.421 casadas no SNV, 33.583 pontos (~6.700 km) |
| Rio — trechos | `sources/rio.py`: vértices + preenchimento a 150 m | 208.986 pontos |
| Rio — radares | PDF da SMTR + geocodificador de número de porta da prefeitura (score ≥ 95) | 1.083 itens (599 velocidade, 484 avanço de sinal), 615 geocodificados |
| BH / DF | `sources/bh.py` (UTM 23S, via curl: o WAF da PBH barra o TLS do Python), `sources/df_detran.py` | 396 / 2.355 |
| Inmetro | `inmetro_status.py`: casa por km na mesma BR/UF fora de concessão; só mexe em OSM, DNIT, DER-GO, Detran-DF — num radar juntado, só se todas as fontes oficiais dele forem dessas (`ANTT+OSM` fica com a situação da ANTT; antes bastava uma parte, e 1.393 radares publicados entravam indevidamente na regra). Radar do DNIT casa pelo km da própria planilha (o mesmo do Inmetro; em Itaberaí, BR-070, o SNV punha o radar 1,9 km longe do km 189,8), os outros pelo km do SNV. Radar confirmado sem limite ganha a velocidade nominal do medidor (o de km mais perto; empate, a menor). Desde 2026-10-05 o índice tem também as rodovias estaduais, e o DER-SP (Artesp e planilha própria, com situação própria) casa pelo km das planilhas dele e ganha **só o limite** (ver "Radares sem limite, por fonte") | GO: 71 confirmados / 2 desativados, 58 ganharam limite (dos 69 do DNIT, 8 seguem sem); MG: 129 / 21 (antes do limite) |
| Limites oficiais x OSM | `model.override_limits`: pontos do OSM a < 50 m de um oficial saem, para o valor não alternar entre as duas fontes no mesmo trecho | — |

**Descartado depois de medir:** criar radar novo a partir de "rodovia + km".
- SNV contra os 1.774 radares do DNIT (coordenada + km): mediana 226 m, p75 873 m, só 34% a ≤ 100 m.
- Marcos quilométricos do OSM (por UF): mediana 83 m, mas 25% > 200 m e só ~100 casos fora de SC.
- O km das placas ANTT é o da concessão (PNV antigo): BR-381/MG km 480,5 cai 7 km longe no SNV atual.

## Radares sem limite, por fonte (2026-10-05)

Contagem nos dados publicados em 2026-10-03 (`brasil/radares.csv`, depois do limite do Inmetro
para o DNIT): 4.933 dos 19.020 radares ativos saem sem limite.

| Fonte (ativos) | Total | Sem limite |
|---|---|---|
| DETRAN-DF | 2.196 | 1.326 |
| OSM | 7.281 | 1.294 |
| DER-SP | 1.268 | 1.268 (todos) |
| INMETRO (só endereço) | 1.784 | 325 |
| BHTRANS | 260 | 179 |
| RIO | 290 | 178 |
| DNIT | 1.030 | 174 |
| PMF | 72 | 72 |
| CET-SP | 256 | 36 |
| ANTT, DER-GO, ANTT+OSM, DER-GO+OSM | 2.108 | 0 |

ANTT e DER-GO já trazem o limite de todo radar: casar o km deles com o Inmetro não acrescenta nada.
O buraco grande era o DER-SP: as duas planilhas (Artesp e a do DER) não têm limite, mas têm rodovia
e km ("SP330" + "km 060+550"; "SP 008" + 96,86), o mesmo cadastro do Inmetro, que lista 1.702
medidores fixos em rodovia estadual de SP (1.125 válidos, com velocidade nominal). Casando pelo km
das planilhas, como o DNIT:

- concordância com o OSM nos radares DER-SP+OSM que já tinham limite: 302 de 320 iguais (janela de
  1 km; 225 de 240 a 50 m). Quase toda diferença é OSM 110 e medidor 90 ou 100;
- situação: continua a do DER-SP (status da Artesp, cancelamento do DER); o Inmetro só dá o limite;
- SP gerado localmente: radares DER-SP ativos sem limite de 1.301 para 456 (845 ganharam limite);
  os das outras fontes ficaram iguais (793). No estado, os ativos sem limite foram de 2.094 para 1.249.

Os que sobram no DER-SP: acesso (SPA, SPI, sem km que case), medidor só vencido ou reprovado perto,
ou nenhum medidor no km. (Desde 2026-12-24 o limite do DER-SP vem primeiro da lista do próprio DER: ver "DER-SP — o
limite de cada equipamento".) De passagem: "KM 004" deixou de ser lido como a rodovia "KM-4" (no
Inmetro de SP, "SPA-372/321 KM 004,000"); 618 medidores válidos do país saem dessa falsa rodovia, e
um deles, um cruzamento em Rio Claro, passa a poder ser localizado pelo endereço.

### Curitiba — página da Setran (2026-10-05)

`sources/municipal.py`, fonte `CURITIBA`. Cada item da página de fiscalização eletrônica traz o
ponto (`verNoMapa('lat','lng')`), a identificação ("RADAR AR-15", "Radar MO-07A"), os tipos de
fiscalização (títulos dos ícones) e o limite (classe `icn-velocidade-NN`). Velocidade controlada vira
radar fixo; só avanço de sinal vira avanço de sinal; só conversão proibida fica de fora, como no BH.
Na leitura de 2026-10-05: 308 pontos, 293 de velocidade (274 com limite: 50 km/h 142, 40 km/h 65,
60 km/h 40, 70 km/h 27) e 15 só de sinal. Sem sentido publicado (as letras A, B, C da identificação
separam faixas ou sentidos, sem dizer qual).

PR gerado localmente, área de Curitiba: radares ativos de 420 para 542. Dos 308 pontos, 165 se
juntam a radares que já estavam (111 do OSM, 29 do Inmetro por endereço, 25 dos dois) e 143 entram
novos (128 de velocidade e 15 de sinal). Observação: 25 desses novos têm um radar só do OSM entre
30 e 50 m, fora do raio de junção (30 m, o mesmo para todas as fontes); podem ser o mesmo
equipamento mapeado longe ou o do outro sentido. Fica anotado, sem mudar a regra.

### Porto Alegre — relatório da EPTC (2026-10-05)

`sources/eptc.py`, fonte `EPTC`. A página "Medidores Eletrônicos de Velocidade" da EPTC liga dois
relatórios Power BI públicos. O de localização ("Localização da Fiscalização por Equipamentos
Eletrônicos") tem a tabela `BaseMevFluxo`, lida como a da CET-SP (`_powerbi.py`), com a cópia da última
leitura boa em `data/raw/` se a API falhar. O relatório fica no cluster do norte da Europa do Power BI
(o endereço de roteamento responde 403; achado testando os clusters). O outro relatório (fluxo e
infrações) tem uma tabela de autos com placa de veículo: não é lido.

Na leitura de 2026-10-05: 155 medidores, todos "Ativo": 46 pardais, 39 lombadas eletrônicas, 11 DAS
(detector de avanço de sinal que também mede velocidade) e 59 portáteis. Os três primeiros viram radar
fixo (96, todos com limite: 60 km/h 46, 40 km/h 38, 30 km/h 10, 80 km/h 2); o portátil é ponto de
operação do radar móvel e fica de fora. Limite com dois valores ("40km/h_60km/h"): o menor. O sentido
(BC/CB, NS/SN, IC/CI) ainda não é usado.

RS gerado localmente, área de Porto Alegre: radares ativos de 147 para 192. Dos 96, 47 se juntam a
radares que já estavam (33 do OSM, 8 do Inmetro, 6 dos dois) e 49 entram novos; 6 dos novos têm um
radar só do OSM entre 30 e 50 m (como em Curitiba, fora do raio de junção).

### Órgãos estaduais e capitais achados em 2026-11-08

Origem: a lista de coletores do projeto Bunda-de-Urso (`github.com/Challado/Bunda-de-Urso`, cadastro
de radares de várias fontes oficiais; código "fonte disponível", não livre, e compilação CC BY 4.0).
O projeto serviu só de mapa: cada fonte abaixo foi baixada e lida direto do órgão. Outros projetos
olhados no mesmo dia e descartados por só repetirem fontes que já entram aqui (OSM, DNIT, ANTT, CET,
Inmetro ou os próprios pacotes do Pardal): radar-na-rota, ohm-maps-dados, radarsp (zzzzghst7, que também
usa o radarnobrasil, sem licença), pardal (olegantonov), pardal-teste, Efisc; open-radars-manaus (7
pontos levantados em campo, ODbL) e fiscalizacao-eletronica (8 pontos de São José dos Pinhais de 2023,
sem origem) por serem pequenos demais.

Leitura de 2026-11-08 e distância de cada ponto ao radar mais perto de `brasil/radares.csv` (pacote
publicado antes delas):

| Fonte (`source`) | Módulo | Pontos | Já no pacote a ≤ 50 m | Novos (> 200 m) | Observações |
|---|---|---|---|---|---|
| `AGETO-TO` | `sources/ageto_to.py` | 58 | 0 | 57 | 40 radares fixos, 16 barreiras eletrônicas, 2 mistos; todos com limite |
| `DER-SE` | `sources/der_se.py` | 129 | 5 | 124 | coordenada no link do Maps (`query=` ou `!3d!4d`), em graus/minutos/segundos ou num link curto (9), aberto pelo redirecionamento; limite 50 ou 40 |
| `SEINFRA-BA` | `sources/seinfra_ba.py` | 78 | 5 | 67 | lista de 15/09/2026; um ponto com a longitude sem o "-" (corrigido: a BA inteira é sul/oeste) |
| `DETRAN-MA` | `sources/detran_ma.py` | 33 | 1 | 31 | 68 linhas (uma por sentido e faixa); todos 60 km/h |
| `TRANSALVADOR` | `sources/transalvador.py` | 102 | 27 | 69 | data de aferição velha na página (52 de 2022): não desativa nada |
| `SEMTRAN-PVH` | `sources/semtran_pvh.py` | 39 | 15 | 9 | sem limite; coordenada estragada pela planilha ("-876.651.999.999.999.000" = -8,76652), refeita pelo número de dígitos inteiros; ativo enquanto a validade da aferição não venceu (38) |

Todas entram como FIXED (lombada e barreira eletrônica medem velocidade), sem sentido (o Detran-MA e a
Transalvador dão só o nominal, "LESTE/OESTE", "SENTIDO AEROPORTO"). Cada uma tem a sua entrada no
`OFFICIAL` do `build.py` e, por isso, a sua cópia da última leitura boa (`source_cache`). A UF do órgão
está em `common/ufs.py` (`_drop_far_from_home`); no catálogo, AGETO-TO, Detran-MA e SEINFRA-BA contam
como cobertura estadual e Transalvador e SEMTRAN-PVH como municipal.

Build real de TO, MA, SE, BA e RO em 2026-11-08 (servidores reais, extratos do OSM de 29/09), radares
no pacote antes → depois: TO 77 → 136, MA 145 → 176, SE 131 → 255, BA 463 → 618, RO 35 → 61; nenhuma
falha nem aviso das seis fontes. No pacote: AGETO-TO 58, Detran-MA 33, DER-SE 129 e SEINFRA-BA 77, todos
com limite; Transalvador 102 (98 com limite); SEMTRAN-PVH 38 (12 com limite, vindo da junção, 37 ativos).
Radar novo a 30–100 m de um de outra fonte, fora do raio de junção (30 m): SEINFRA-BA 7, Transalvador 5,
AGETO-TO 1, DER-SE 1. Em Salvador e na BA-526 há também pares da mesma fonte a 30–100 m com o mesmo
limite, nos dois lados da via: são os dois sentidos, publicados como equipamentos separados. Como em
Curitiba e Porto Alegre, fica anotado, sem mudar a regra de junção.

Achadas e **não** integradas (sem coordenada; criar radar a partir de rodovia + km foi descartado depois
de medir, seção "Resultado da implementação", e endereço sem número cai no meio da rua): DAER-RS (fixos e
lombadas, rodovia + km), DER-ES (392, rodovia + km), DER-RJ (radar portátil, rodovia + km), SMTT Aracaju
(44, endereço; API JSON), IMMU Manaus (endereço e sentido), Araguaína-TO (endereço), Cariacica-ES (13
pontos num mapa do Google My Maps ligado pela prefeitura; candidata, não medida). Joinville-SC saiu desta lista
em 2026-12-25 (estudos técnicos com coordenada, seção abaixo). Campo Grande, Macapá, Boa Vista, Cuiabá e Belém só
têm notícia ou portaria, sem lista. Teresina tem lista oficial
(`teresina.pi.gov.br/strans/localizacao-de-radares/`, PDF de 06/2026), mas, pelo que se sabe dela, só com a latitude;
a página não abriu daqui em 2027-01-02. Volta a ser candidata com a coordenada inteira.

### Mogi das Cruzes — lista da Prefeitura (2026-11-17)

A linha antiga desta tabela ("Mogi das Cruzes (ArcGIS `radares`), 14 radares") nunca foi implementada; a lista
em CSV do portal de dados abertos é mais completa e vale no lugar dela. Fonte: conjunto "Dados sobre radar" da
Secretaria Municipal de Mobilidade Urbana (`dados.mogidascruzes.sp.gov.br/dataset/b93af036-8ed9-4442-82e4-7bc8c3d6c64f`),
recurso `localizacao_radares2.csv` (`sources/mogi_sp.py`, código `MOGI-SP`, UF do órgão SP, cobertura municipal).
Latin-1, `;`, CRLF, `justificativa` entre aspas com quebras de linha; colunas `id_radar`, `logradouro2`, `numero`,
`Logradouro`, `subtipo`, `latitude`, `longitude`, `Localizacao`, `Sentido`, `Faixas`, `Velocidade`, `Status`,
`justificativa`. O leitor aceita também UTF-8, tira o acento do `subtipo` antes de comparar e usa a coluna
`Localizacao` se `latitude`/`longitude` vierem vazias; ponto fora da caixa de Mogi das Cruzes sai.

**Licença (conferida em 2026-11-17):** o CKAN não declara nenhuma. A página do conjunto mostra "Nenhuma Licença
Fornecida" e a API traz `license_id` vazio e `isopen: false`. É dado que a Prefeitura publica de propósito no
portal de dados abertos (e no de transparência, segundo a descrição), mas sem licença escrita; entra como "dado
aberto municipal" e fica anotado no README principal, como a tabela das concessões da PRF. Metadados: conjunto
atualizado em 2024-06-03; o arquivo é um upload de 2023-12-28, que o portal não renova.

Leitura de 2026-11-17: 39 linhas, 39 pontos únicos (o `id_radar` é único, de 63 a 134). Situação: 33 "Em
operação" e 6 "Inativo". Tipo: 17 FIXO, 16 REDUTOR DE VELOCIDADE (lombada eletrônica) e 6 AVANÇO DE SINAL. Velocidade:
40 km/h em 15, 50 em 8, 60 em 10 e vazia em 6 (justo os de avanço de sinal). Sentido: só nominal ("Centro-Bairro",
"Bairro-Centro e Centro-Bairro"), sem `direction_deg`, como a Transalvador.

Regras: FIXO e REDUTOR -> FIXED com a `Velocidade` como limite (20 a 130); AVANÇO DE SINAL -> RED_LIGHT sem limite
(como o BHTRANS e a CET: o limite vale para o radar de velocidade); `Status` com "inativ", "desativ", "inoperante" ou
"suspens" -> `active=0` (os 6 inativos entram assim, como na SEMTRAN-PVH), qualquer outro valor -> ativo; subtipo
que não é radar nem avanço de sinal (faixa exclusiva, por exemplo) fica de fora; dois equipamentos no mesmo ponto
viram um (vale o ativo). O `id_radar` vai como `source_id` do SQLite (`docs/FORMATO_SQLITE.md`).

Distância de cada ponto ao radar mais perto de `brasil/radares.csv` publicado em 2026-11-15 (sem as linhas do
próprio `MOGI-SP`):

| Conjunto | Pontos | Já no pacote a ≤ 50 m | De 50 a 200 m | Novos (> 200 m) |
|---|---|---|---|---|
| Todos | 39 | 18 | 5 | 16 |
| Em operação | 33 | 18 | 4 | 11 |
| Em operação, FIXED | 28 | 16 | 4 | 8 |
| Em operação, RED_LIGHT | 5 | 2 | 0 | 3 |

A leitura passou pelo parser do repositório (download direto do CSV, sem `build`): 39 radares, 33 ativos, 33 FIXED
(5 inativos) e 6 RED_LIGHT (1 inativo). O build de SP com a fonte ainda não foi rodado.

O conjunto traz também um recurso de datastore (JSON, "Lista de radares de Mogi das Cruzes", 43 registros, um por
sentido e faixa, 21 FIXO, 16 REDUTOR e 6 AVANÇO DE SEMÁFORO, 40 em operação e 3 "Instalado"). Não é lido: as
colunas são outras (o ponto vem num texto "lat, lng") e os dados anuais são de 2022; a lista de referência é o CSV.

### DER-PE — lista de lombadas e equipamentos mistos (2026-11-17)

A geração de 17/11/2026 caiu para a cópia de 12/11 (`HTTPError: 404`): o DER-PE reorganizou o site e o
endereço antigo do artigo 1392 ("Equipamentos velocidade", 28 radares lidos, sem limite) deixou de existir. O
mesmo artigo abre em `/component/content/article/<id>`, que não muda quando o menu muda; o gerador usa esse
endereço e, se ele falhar ou vier sem a tabela, o do menu. Licença: dado aberto governamental, sem texto de
licença na página (como as outras listas estaduais).

| Artigo | Conteúdo | Pontos | Já no pacote a ≤ 50 m | Novos (> 200 m) |
|---|---|---|---|---|
| 1382, lista de trechos monitorados — lombadas (`sources/der_pe.py`) | EQUIPAMENTO, PROCESSADOR, SÉRIE, TIPO (CEV 74, REV 45), ENDEREÇO, SENTIDO, MUNICÍPIO, VELOCIDADE (60 km/h nos CEV, 40 nos REV), LATITUDE, LONGITUDE | 119 | 53 | 59 |
| 1383, equipamentos mistos | EQP, ENDEREÇO, COORDENADAS | 61 linhas, 51 coordenadas distintas | 0 | 49 |

Leitura de 17/11/2026 e distância ao radar mais perto de `brasil/radares.csv` (publicação de 15/11; os 7 do
1382 e os 2 do 1383 que faltam para o total ficam entre 50 e 200 m). Os 31 equipamentos do 1392 (pelo número)
estão todos no 1382, então o 1392 deixou de ser lido; a leitura antiga só tirava 28 deles (3 vinham sem
coordenada ou com "°"). O 1382 ainda corrige a longitude do EQP 1588 (-35,466325 no 1392, -35,436325 no 1382, onde
o OSM também tem um radar): a leitura antiga punha esse radar a ~3 km do lugar. O limite chega a 8 radares do pacote
que não tinham nenhum. A tabela do 1382 repete o equipamento por sentido/faixa em linhas de continuação
(`rowspan`) que só trazem o processador e o sentido; essas linhas não têm coordenada e são puladas. O sentido
é nominal (a cidade para onde a pista segue), então não vira rumo.

**Equipamentos mistos (1383).** O site não explica o termo. O que mostra que medem velocidade: o DER publica, em
"Levantamento técnico" (equipamentos de fiscalização eletrônica, 2025 e 2026), um levantamento por equipamento
instalado em semáforo, e os 24 deles cujo número consta do 1383 (mesmo número, mesma coordenada, p. ex. EQP 8372)
são todos o formulário "Levantamento técnico — controlador de velocidade", com 60 km/h regulamentados. Nenhum
menciona avanço de sinal ("semáforo" aparece só no nome do ponto). Entram como radar fixo, sem limite (o 1383 não
o traz). Os outros 37 não têm levantamento publicado; seguem a mesma numeração e o mesmo formato, e entram junto.
A rede semafórica (artigo 1386) é só a lista dos semáforos do DER, sem dizer quais fiscalizam, e as câmeras dome
(1391) são monitoramento: ambos fora. Os pontos de coordenada repetida (um equipamento por sentido no mesmo
local; 10 no 1383) viram um só. Dúvida em aberto: se o "misto" também autua avanço de sinal, o tipo certo
seria `RED_LIGHT`; sem isso documentado, fica o fixo.

### Rio — a lista da CET-Rio não chegava ao Actions (2026-11-17)

Nas gerações do Actions (máquinas nos EUA) a fonte RIO falhava com "lista de radares do Rio não encontrada" e
usava a edição publicada (dado de 06/10): `cetrio.prefeitura.rio` respondia sem o link da listagem. De
uma conexão brasileira a página traz o PDF de 23/10/2026, então o host entrou em `TUNNEL_HOSTS` (túnel com saída
no Brasil; o geocodificador e os trechos de rua, em `pgeo3.rio.rj.gov.br`, já funcionam do Actions: a geração
de 17/11 leu 208.988 pontos de limite do Rio). O erro agora diz o que veio no lugar da página (status, endereço
final, tamanho, título e o começo do texto). Leitura de 17/11 pela rede brasileira: 36 páginas, 1.064 itens
(581 velocidade, 483 avanço de sinal), 798 com número de porta (457 consultas distintas), 637 localizados pelo
geocodificador da prefeitura (374 pontos distintos). Contra os 344 radares RIO publicados (`estados/RJ/radares.csv`,
lista de 06/10): 343 ficam a ≤ 50 m de um ponto da leitura nova, 28 pontos novos (> 200 m), 1 publicado some.

**Dois equipamentos no mesmo endereço (2026-12-28).** A lista traz um item por função: o radar de velocidade e o de avanço de
sinal do mesmo cruzamento têm o mesmo endereço, logo o mesmo ponto. A mescla de radares no mesmo ponto (`model.merge_cameras`)
ficava com o avanço de sinal, e o de velocidade sumia com o limite: na leitura de 08/11, 85 dos 413 pontos (132 radares de
velocidade, quase todos de 50 a 80 km/h) saíam só como avanço de sinal. Na edição de 27/12, em que o geocodificador da Prefeitura
já não achava parte dos endereços, eram pelo menos 31. Agora ganha o de velocidade, em qualquer fonte. Na
mesma regra, o ativo ganha do desativado (ganhava o que tivesse limite), e, de dois limites da mesma fonte no mesmo ponto (um
por sentido ou por pista), fica o menor: na leitura de 08/11 eram 3 pontos da ANTT, 2 do DER-GO e 2 de prefeituras.

### DER-GO — lista oficial de equipamentos ativos (2026-11-22)

Desde 19/11/2026 os dois FeatureServers da GOINFRA que o gerador lia (`Controle_de_Subst_de_Radares`, os radares, e
`MalhaEstadual_gdb`, a malha do sentido) pedem token (erro 499); o build usava a cópia guardada. A fonte nova são os
documentos públicos da própria GOINFRA (`sources/der_go.py`):

* **Radares: a lista de equipamentos ativos em PDF.** A página "Relatório de equipamentos de monitoramento da GOINFRA"
  liga duas listas: a de "vigentes a partir de abril de 2026" (`Lista_de_Equipamento_03_11_2026.xlsx-Equipamentos-Ativos.pdf`,
  emitida em 03/11/2026) e a de "vigentes até 30/05/2026" (edição de 11/2025, outra ordem de colunas). O endereço muda a
  cada edição (a pasta do WordPress tem o mês, o nome tem a data), então o gerador pega, entre os links `.pdf` cujo nome
  fala em "equipamento" e em "ativos", o de data mais nova no nome (e, de desempate, na pasta). O PDF avisa que
  coordenadas e km "possuem caráter referencial".
* **Malha: o KMZ do mapa rodoviário** (`cdn.goinfra.go.gov.br/site/assets/paginas/images/SRE-GO_2025.kmz`, 30 MB, 80 MB de KML;
  a página do mapa o liga, e o endereço conhecido fica de reserva): 2.065 Placemarks com `sre`, `km_inicial`, `km_final`
  (1.812 SREs; 48 Placemarks têm duas linhas, e o intervalo de km é repartido entre elas pelo comprimento).
  Cobre 292 dos 321 SREs da lista (115 das 1.096 linhas ficam em SRE que a malha não tem; esses radares saem sem sentido).
* **Camada de conferência (`Pontos_REV_CEM_CEV`, pública, 983 pontos): não é fonte.** 440 deles são `Ponto` = "Novo"
  (estudo, equipamento planejado) e só 62 desses estão na lista oficial (a até 30 m); dos 543 "Existente", 358. A cópia
  anterior da fonte (as 1.026 posições do ArcGIS antigo) era essa mesma camada: 982 dos 983 pontos a menos de 30 m.

**Leitor de PDF: pypdf, `extraction_mode="layout"`.** O `pdftotext -layout` (poppler) dá o mesmo texto (1.102 linhas de
equipamento nos dois), mas é um binário a mais: o `requirements.txt` já fixa o pypdf com hash, as outras listas em PDF (Rio,
AGETO, SEINFRA-BA…) o usam, e instalar o poppler no workflow seria mais um `apt-get` (que já falhou aqui, em 11/11). O modo
padrão do pypdf cola as células ("060EGO0230-16412382-5117987960"); o modo `layout` mantém a tabela no desenho da página
(2,7 s para as 11 páginas), e a linha é lida por âncoras (tipo, código, faixa, Crescente/Decrescente, local, SRE, latitude,
longitude, velocidade), não por posição de coluna. Se a lista mudar de desenho (menos de 300 linhas lidas, ou mais de 10% das
linhas de equipamento fora do formato), a fonte falha em vez de publicar um pedaço, e o build usa a cópia.

**O que a lista de 03/11/2026 tem, e o que o parser faz** (1.102 linhas de equipamento, 1.096 lidas):

| Problema | Linhas | Tratamento |
|---|---|---|
| Coordenada em inteiro de micrograus ("-16412382"), e não em decimal como na edição de 11/2025; algumas com ponto de milhar ("-16.791.786") | todas | `parse_coordinate`: decimal fica como está, inteiro e milhar viram micrograus; dá o mesmo valor nos três jeitos |
| Longitude igual à latitude, ou sem sinal ("49465963") | 6 (3 equipamentos: 010L3B185, 070L4B031, 070L4B041) | fora da caixa de Goiás: descartadas e contadas no log |
| Velocidade 39 e 1362 | 2 | radar mantido, sem limite (só vale 20 a 120 km/h e múltiplo de 10) |
| `Sentido-CD` contradiz a letra da faixa ("1D" com "Crescente") | 1 | radar mantido, sem sentido |
| SRE com 3 dígitos no fim ("221EGO095"), km sem "KM" ou ausente, série com letras, "GO-" ou "GO " | várias | a regex aceita; o SRE ganha o zero |
| Ponto sobre a rodovia errada: o SRE ou a rodovia da lista não é o do lugar da coordenada, ou a coordenada tem erro (um grau de longitude a mais em 174L5R021) | 7 equipamentos (9 pontos) | descartados: a mais de 1,5 km do trecho do próprio SRE e a mais de 150 m de qualquer outro SRE da mesma rodovia |

A distância ao trecho do próprio SRE (972 linhas com SRE na malha): mediana 5,6 m, p90 19 m, p95 36 m, p98 249 m, p99 706 m. Por
isso o corte em 1,5 km: abaixo dele ficam 16 pontos entre 150 m e 1,5 km (6 em `572EGO0010`, 5 em `164EGO0550`, onde a malha
parece desviar de trechos urbanos), que mantêm o radar mas ficam sem sentido. Outro SRE da mesma rodovia a até 150 m e com o km impresso a até 500 m do km da malha
(o SRE da lista está trocado, p. ex. `164L1B128`, km 488,269, que cai no km 488,27 do SRE `164EGO0540`) mantém o radar e o
sentido; sem o km batendo, mantém o radar sem sentido.

**Faixas.** A lista traz uma linha por faixa, e a mesma faixa aparece de novo quando o equipamento é trocado (série nova).
Linhas do mesmo local (rodovia), do mesmo sentido e a até 40 m uma da outra viram um radar, na posição média: as faixas de
uma pista ficam a 1 a 15 m (uma única, a 33 m: 347L1R103/104). Raio de 5, 10, 20, 40 e 60 m: 886, 883, 875, 873 e 873 pontos; fica 40 m. 1.096 linhas viram 873 pontos (674 de uma faixa, 178 de duas, 18 de três, 3 de quatro). Fica um por sentido, como no
resto do Pardal e como a cópia anterior tinha: 137 coordenadas têm os dois sentidos no mesmo ponto exato, e ali a mescla
(`merge_cameras`) junta os dois e apaga o sentido, como num equipamento dos dois sentidos. `LOMBADA ELET` e `RADAR FIXO` viram
`FIXED` (o Pardal não tem tipo à parte para a lombada eletrônica; ver DER-PE, AGETO-TO, Rio).

**Sentido.** Igual ao anterior, com a malha do KMZ. A regra "desenhado do km inicial ao final" vale de novo: dos 655 pontos
com trecho a até 150 m e km impresso, o km impresso cai a até 500 m do km projetado em 599 (91%), só a até 500 m da posição
espelhada em 5, e em nenhuma das duas em 51 (km referencial; mediana do erro 17 m, p90 377 m): 599 de 604 (99,2%) onde dá
para decidir. A inversão pelo km impresso agora só vale se a posição espelhada bate (até 500 m) e a direta não; antes,
bastava a espelhada estar mais perto, e isso invertia 3 pontos (507EGO0014, 507EGO0020 e 050EGO0250 com km muito longe das
duas) com mais risco de errar que de acertar. Conferência do sentido, nos 873 pontos: 768 saem com sentido (89%); sem
sentido ficam 77 em SRE fora da malha, 16 a mais de 150 m do trecho, 3 em outro SRE com km que não bate e 1 de sentido
contraditório.

* contra a cópia anterior (1.026 posições do ArcGIS, calculadas com a malha do ArcGIS), pareando um a um os pontos a até 30 m:
  438 pares, 280 com sentido nos dois: 260 iguais (±20°, 93%), 19 opostos, 1 em outro ângulo. Seis dos 19 são pares de
  sentidos opostos no mesmo ponto (o pareamento pode trocar um pelo outro); o resto é discordância entre a lista de hoje e a
  camada antiga sobre qual é o sentido do equipamento, que a malha não resolve;
* lado da pista (no Brasil se anda pela direita; o radar do sentido dado fica à direita do eixo): 96% (27 de 28) a 25-80 m do
  eixo, 91% (59 de 65) a 15-80 m, 71% (498 de 701) a menos de 15 m, onde o eixo da malha, a 4 m do ponto na mediana, não
  distingue as pistas.

**Comparação com o que estava publicado** (lista de 03/11/2026, 864 radares, contra os 1.026 da cópia anterior e os 1.018
pontos `DER-GO` e `DER-GO+OSM` de `estados/GO/radares.csv` de 22/11, mesmo ponto = a até 100 m; a 30 m a conta muda pouco):

| | Cópia guardada (1.026) | Publicado (1.018) |
|---|---|---|
| Ficam (há ponto da lista a ≤ 100 m) | 516 | 512 |
| Saem | 510 | 506 |
| … dos que saem, `Novo` na camada de conferência (≤ 30 m) | 372 | 368 |
| … `Existente` | 125 | 125 |
| … fora da camada | 13 | 13 |
| Entram (864 − os que casam) | 217 | 217 |
| Mudam de velocidade (os dois com limite) | 25 de 515 | 24 de 511 |

Ou seja, mais de dois terços do que sai é o que a camada de estudo trazia a mais (planejado, não instalado). Os 125 `Existente`
que saem não estão na lista de equipamentos ativos de 03/11; dos 217 que entram, 43 ficam a mais de 10 km de qualquer ponto
antigo, então a lista nova não é só a antiga com as coordenadas revistas. Limites da lista nova:
40 km/h em 386 radares, 60 em 308, 80 em 146, 50 em 14, 110 em 6, 70 em 2, 2 sem limite.

**Cópia guardada e transição.** A cópia de `data/raw/fontes/der_go.pickle` é a lista de `Camera` que a fonte devolve (o
`SourceData`), não o arquivo lido: a cópia da época do ArcGIS tem o mesmo formato e vale como reserva da fonte nova. Se a
página, o PDF (não achado, ou com outro desenho) ou o KMZ falharem, a fonte falha, o `source_cache` usa a última cópia boa com
o aviso "usada a cópia de AAAA-MM-DD" (e "ATENÇÃO" depois de 60 dias) e, sem cópia, a edição publicada. A falha do KMZ
(`DER-GO (malha estadual, sentido)`) também cai na cópia, em vez de publicar radares sem sentido. Sem os dois, vira falha
como as outras fontes. Cuidado na primeira geração: se a leitura nova falhar, a cópia antiga traz de volta os pontos de estudo.
**Trava de queda:** o `publish.py` barra a publicação se um estado perder mais de 5% (e 50 itens) em alguma contagem em relação ao
publicado. Os 154 pontos a menos do DER-GO (1.018 → 864) já são 10% dos 1.521 radares de Goiás, e o OSM só repõe os poucos que
estavam juntados a ele (76); a primeira publicação com a fonte nova deve, portanto, ser barrada, e precisa de `accept_drop`
(Actions, "Run workflow", `publish` e `accept_drop`). As gerações seguintes já comparam com a edição nova.

**Túnel (TUNNEL_HOSTS): não precisa.** `goias.gov.br` (45.183.244.245 e 45.183.245.245, TTL de 1 h) e `cdn.goinfra.go.gov.br`
(CNAME `webproxygoias05.gslb.go.gov.br`, 45.183.244.105, TTL de 19 s, balanceador GSLB) estão no bloco do governo de
Goiás (45.183.244.0/22). Medido em 2026-11-22 pelo check-host.net, em 6 nós do Canadá e dos EUA: a página e o PDF responderam 200 em todos, e o KMZ (30 MB)
chegou à resposta "mensagem grande demais" do próprio verificador, depois de abrir a conexão. A página também respondeu 200 de
nós da Rússia, Suécia, Sérvia, Turquia e Irã (os outros nós não devolveram resultado). Sem bloqueio geográfico visível e
com o IP do CDN mudando a cada poucos segundos, o `AllowedIPs` fixo do túnel só atrapalharia. Sem teste real em máquina do
Actions (IPs da Azure): se a primeira geração cair na cópia com `ConnectTimeout`, o host entra em `TUNNEL_HOSTS`.

**Licença.** A lista e o mapa são publicação oficial da GOINFRA, sem licença nem termo de reuso declarados (a página não
traz, só a nota sobre coordenadas referenciais); entra como "dado aberto governamental", como as outras listas estaduais, e fica
na pendência de autorização escrita das fontes (`PENDENCIAS.md`).

### DER-SP — o limite de cada equipamento (2026-12-24)

As duas listas de radares do DER-SP não dizem o limite; ele vinha do medidor do Inmetro mais perto no km (acima) e, nos
radares juntados, do OSM. Nos dados publicados em 2026-12-20, 447 dos 1.594 radares ativos do DER-SP saíam sem limite.

**A fonte: `https://dersp.der.sp.gov.br/Upload/XML/radares.xml`**, o arquivo que a página oficial "Localização de radares"
(`PesquisaRadar.aspx`) carrega. São 4.050 registros: 1.946 locais de radar portátil (sem coordenada), 434 equipamentos que
não medem velocidade (evasão de pedágio, avanço de sinal) e 1.670 radares fixos, com código, rodovia, km, sentido,
coordenada, situação e a velocidade regulamentada do veículo leve e do pesado ("090/080 Km/h"), que falta em um só. Vale a
do leve, que é a da moto e do carro.

**Por que não as notas da Sala de Imprensa.** O plano era ler as notas "novos radares" (`SalaImprensa.aspx?idNoticia=…`),
em cerca de seis formatos de texto. Lidas as 36 notas com lista (645 linhas): das 551 com velocidade e par no `radares.xml`,
549 trazem o mesmo limite, e as notas só acrescentariam 3 radares (SP-133 km 5,682, SP-055 km 89,1 e SP-107 km 37,69). As
duas diferenças: SP-334 km 449,9 (nota 1856: 110/80; lista: 100/80) e SP-088 km 99,1 (nota 1937: 60; lista: 40). A lista é o
cadastro vivo, com o equipamento que está lá hoje; a nota é a foto do dia, e a seguinte pode ter mudado o limite.

**Casamento.** O radar ganha o limite do equipamento de mesma rodovia com o km a até 0,15 e a posição a até 300 m, nesta
ordem: o de mesmo código em operação; o de mesmo sentido em operação (o DER troca o equipamento e guarda o que saiu na
lista, às vezes com outro limite); o de mesmo código; o de mesmo sentido. Dois limites possíveis: fica sem. A posição
conta mesmo com o código igual: a planilha põe o radar do acesso SPA-032/280 (60 km/h) a 3,4 km dele, em cima da SP-280 (120).
Dos 1.152 radares da planilha com código, rodovia e km iguais aos da lista, 1.076 estão a até 60 m, 32 entre 60 e 300 m e
44 mais longe, quase todos por erro de digitação numa das duas: esses ficam sem.

**Quando o medidor do Inmetro discorda.** 1.097 radares têm o limite da lista e um medidor válido no mesmo km (a até 50 m):
1.086 iguais, 5 com a velocidade do veículo pesado (em 3 lugares; o estudo técnico confirma a lista nos 2 que têm) e 6 com
outro número. Nesses seis o radar sai **sem limite** (`inmetro_status.contradicted`, com uma linha no log): são dois cadastros
oficiais, e o estudo técnico do DER, o PDF assinado que a página liga em cada radar, dá razão ora a um, ora a outro:

| Radar | Lista do DER | Inmetro | Estudo técnico | Saía em 20/12 |
|---|---|---|---|---|
| SP-274 km 34,764 (REV250063) | 60 | 40 | 40 | 40 |
| SP-274 km 49,569 (CEV250447) | 60 | 40 | 40 | 40 |
| SP-332 km 41,957 Norte (REV260102) | 50 | 40 | 40 | 40 |
| SP-304 km 275,0 Leste (17437) | 60 | 100 | 100 | 100 |
| SP-056 km 51,47 (CEC260192) | 40 | 60 | 40 | 60 |
| SP-123 km 5,762 (CEV250297) | 80 | 100 | 80 no Norte, 100 no Sul | 100 |

Os cinco primeiros têm um estudo só para o lugar, e o limite dele entra pelo `correcoes.csv` (2026-12-25, lido na imagem do PDF).
O do km 275 da SP-304 sai desde 2026-12-28 no ponto da Artesp (-22,394750, -48,433069): a lista do DER o punha no lugar do km 278, a
3,1 km dali, em cima dos radares de 60 km/h.
O da SP-123 continua sem limite: o ponto vale para os dois sentidos, e o limite muda de um para o outro.

O estudo não serve de fonte automática: o PDF não tem texto que se extraia (as letras não têm tabela de caracteres), só a imagem.

**Conferência à mão, pelos estudos técnicos:** 24 radares sorteados entre os que ganham limite, 24 iguais; dos 23 que mudam de
limite, os 21 que têm estudo, 21 iguais. Pelo número de série do medidor (Inmetro de 2026-11-08, 1.063 equipamentos): 1.038
iguais, 11 com a velocidade do pesado, 4 com a de uma das faixas e 10 diferentes. O que passa: na SP-310 km 275,13 e na SP-255
km 80,93 e km 81,89 a lista e o medidor dizem 90, e o estudo de 2026 diz 100 (fica o 90, que as duas têm).

**Resultado**, contra os 1.594 radares ativos do DER-SP publicados em 2026-12-20:

| | Radares ativos |
|---|---|
| Ganham limite | 287 |
| Com o mesmo limite | 997 |
| Mudam de limite | 23 |
| Perdem (a tabela acima) | 6 |
| Fora da lista, com o limite de hoje (Inmetro ou OSM) | 121 |
| Sem limite, antes e depois | 160 |

O pacote de São Paulo inteiro, montado com o código de antes e com o de agora sobre as mesmas cópias, confirma: 288 ativos ganham
limite, 21 mudam, 6 perdem (os da tabela acima), e os 3.628 radares das outras fontes saem idênticos.

Os 23 que mudam, do publicado para o da lista: SPA-099/139 km 0,3 (60 → 50), SP-070 km 27,35 (110 → 100), SP-097 km 1,1
(60 → 50), SP-157 km 51,45 (80 → 60), SP-294 km 393,9 (110 → 100), km 434 (90 → 110), km 439,75 (80 → 100) e km 451,48 (80 → 40,
dois), SP-310 km 194 (80 → 90) e km 240,4 (110 → 90), SP-326 km 307,6 (110 → 40) e km 357 (100 → 40, dois), SP-330 km 280,1
(40 → 110, dois), SP-333 km 173,65 (110 → 100), km 326,56 (80 → 60) e km 334,5 (40 → 60), SP-421 km 132,146 (80 → 60), SP-425
km 227,52 e km 227,97 (60 → 40) e SP-563 km 112,626 (100 → 80). O valor antigo era o do medidor vizinho, na janela de 1 km, o
do veículo pesado ou o do OSM.

**Se a lista falhar** (fora do ar, ou com mais de 20% dos radares sem velocidade, sinal de formato novo), a fonte inteira usa a
última cópia boa, que tem os limites, com aviso: os radares não perdem o limite por um dia ruim do site.

**Licença.** Publicação oficial do DER-SP, sem licença nem termo de reuso declarados.

### DER-SP — pontos inativos da Artesp (2026-12-24)

A planilha da Artesp tem, entre os componentes que o gerador lê como radar, o "Ponto Inativo de Operação de Radar Fixo": 169
linhas de lugares que já tiveram radar. A situação delas é "Sem Telemetria", a mesma de parte dos radares que funcionam, e por
isso saíam como radar **ativo**. Três medidas independentes dizem que não há radar ali:

| | Pontos inativos | Radares "Ativo" | Radares "Sem Telemetria" |
|---|---|---|---|
| Radar em operação no `radares.xml` do DER, no mesmo ponto | 5 de 169 | 404 de 416 | 81 de 85 |

e, dos 153 que estavam publicados como ativos e passam a inativos, 151 não têm medidor válido do Inmetro no mesmo km (a até
150 m) e 131 não têm nenhum equipamento em operação do DER a 500 m. Os 2 com medidor válido (SP-330 km 54,39 e SP-351 km 201,23)
têm outro radar ativo publicado a 140 m e a 90 m, que continua.

A regra vale para os dois lados: o ponto que a Artesp dá como inativo (pela descrição ou pela situação "Inativo" e "Desativado")
e que tem um radar em operação na lista do DER, mais nova, sai **ativo**. São 21 radares que voltam, 8 deles sem nenhum radar ativo
publicado a 100 m (SP-304 km 176,45, SP-333 km 357,1 e km 244,95, SP-255 km 81,89 e km 78,95, SP-294 km 631,85, SP-334 km 401,5 e
SPA-228/225 km 3,3). A falta na lista do DER não desliga nenhum radar.

No total, os radares ativos do DER-SP vão de 1.594 para 1.462, e os ativos sem limite, de 447 para 55. Os que saem continuam no
arquivo com `active=0`, como os outros desativados.

### DER-SP — o mesmo radar nas duas listas (2026-12-28)

A lista da Artesp (concessões) e a do DER se sobrepõem: 421 dos 719 radares ativos da Artesp com rodovia e km estão também na do
DER, na mesma rodovia, no mesmo km e no mesmo sentido. A posição quase nunca é igual, e a junção por posição só via os iguais: na
edição de 2026-12-27, 290 saíam em dobro, 196 deles a mais de 30 m um do outro (dois avisos para um radar) e 41 a mais de 1 km (um
dos dois num lugar errado).

Agora o radar ativo listado mais de uma vez no mesmo km (a até 20 m; ou a até 150 m, se as posições estão a até 300 m) e no mesmo
sentido vira um só (`road_check.join_lists`). A linha sem sentido é o mesmo radar das que têm. A posição que fica, nesta ordem:

1. a que não está fora do lugar (a seção "Radar de rodovia no lugar errado");
2. entre posições a mais de 300 m uma da outra, a que menos vizinhos de km deixa perto ou longe demais: a reta até cada um não passa da
   diferença de km mais 500 m, nem fica abaixo de 30% dela (menos 300 m);
3. a que está ao lado da rodovia (a até 60 m): cada lista tem 17 radares ativos com três casas decimais ou menos na coordenada;
4. a do DER, a lista mais nova.

O limite e o rumo que faltarem na posição escolhida vêm da outra. São 79 junções com posições a mais de 300 m, conferidas uma a uma.
Os vizinhos costumam decidir com folga: na SP-333 km 320, a posição da Artesp não casa com nenhum dos 21, e a do DER, com 18. A lista
do DER também erra: no km 76,9 da SP-99 ela repete o lugar do 82,1, e no 275 da SP-304, o do 278.

As linhas ativas com rodovia e km vão de 1.803 para 1.287, e os lugares diferentes, de 1.491 para 1.237.

### Inmetro fora do ar (2026-12-24)

Desde a geração de 2026-12-24 (13:56 UTC) os 26 arquivos de medidores (`servicos.rbmlq.gov.br/dados-abertos/<UF>/medidores.json`)
respondem **HTTP 404**, do Actions e do Brasil (e ainda em 2026-12-28). Endereço novo não foi achado: a página de dados abertos do
órgão não cita os medidores, e o plano dele ia até novembro de 2026 (o seguinte era previsto para dezembro). Não há como dizer daqui se
é passageiro; o caminho é perguntar à Ouvidoria do Inmetro. O build usa a cópia guardada de cada estado, com aviso, e com três dias as 26
entram na issue "Geração falhando".

**A cópia é julgada na data dela.** A aferição vale um ano e é renovada o tempo todo, mas a cópia parada não vê a renovação: com a data
de hoje, os medidores dela venceriam aos poucos e o `inmetro_status` daria por desligados radares que ninguém desligou. Medido com
a cópia de 2026-11-08, entre os 1.222 radares confirmados por medidor:

| Cópia parada há | Radares desligados à toa |
|---|---|
| 30 dias | 43 |
| 60 dias | 50 |
| 90 dias | 90 |
| 180 dias | 280 |

Desde 2026-12-24 a data usada é a do download da cópia (`inmetro.load`), e nenhum radar muda de situação só porque o site está fora. O que se
perde com a fonte parada: o radar novo ou desligado depois dela.

**A cópia só é trocada por resposta que preste.** O arquivo baixado é lido antes de ir para `data/raw/inmetro/`: tem de ser uma lista
de registros, com medidor, e com pelo menos metade dos registros da cópia guardada. Página de bloqueio com código 200, lista vazia ou
arquivo pela metade valem como download que falhou (usa a cópia, com aviso; sem cópia que se leia, é falha e barra a publicação).

**O endereço sumiu, e há uma reserva (2027-01-02).** O domínio `rbmlq.gov.br` deixou de resolver: os servidores de nome dele não
respondem (conferido também pelo DNS público do Google). Não é arquivo mudado de lugar; é o endereço inteiro fora. O Inmetro tem o mesmo
dado em XML no PSIE, `https://psie.inmetro.gov.br/dados-abertos/<UF>/medidores.xml`, com os mesmos campos. Em 02/01/2027 esse endereço
**não respondeu** do Brasil (tempo esgotado), então nada garante que ele volte a atualizar. Se responder (`sources/inmetro.py`, `_Reserve`):

- só é tentado quando o endereço de sempre falha e a cópia guardada tem 3 dias ou mais;
- só troca a cópia se traz uma verificação mais nova que a dela, e passa na mesma conferência de tamanho;
- a cópia fica com a data dos dados, e não com a do download: um espelho parado não faz medidor velho valer como de hoje;
- o primeiro pedido é o de SP; se falha ou não traz novidade, não há outro naquela geração;
- entre um pedido e outro espera 120 s, por cortesia com o servidor;
- sai pelo túnel, sem pesar na escolha do servidor da VPN.

### Placas da ANTT: o arquivo mudou, a placa de 40 e a pista marginal (2026-12-24)

**O arquivo.** O KMZ das placas de velocidade sumiu do conjunto `sinalizacao` entre as gerações de 8 e 9 de dezembro. A leitura parava com
`StopIteration`, sem dizer por quê, e a fonte ficou na cópia. O que o conjunto tem hoje não foi visto: em 2026-12-24 o portal
recusou conexão o dia inteiro. Em outras edições a ANTT publicou as mesmas placas em CSV (a de 2022, 13.671 linhas, foi a que
serviu para medir) e em JSON, os dois com os nomes de campo do dicionário de dados dela. O leitor aceita os três, nesta ordem: KMZ,
CSV e JSON, escolhidos pelo nome, porque o conjunto traz também as placas de proibido ultrapassar. Se nenhum servir, o erro diz o que
o conjunto tem; arquivo sem nenhuma placa é falha, não rodovia sem limite.

**A placa de 40 km/h ou menos não é o limite da pista, e saiu.** São 26% das placas que a ANTT marca como da pista principal
(2.911 de 11.179), e cada uma valia até a próxima do mesmo sentido, por até 10 km. Nas edições publicadas até 2026-12-20, cerca de 4.060
dos 18.900 km de limite da ANTT (por sentido) eram de 40 ou menos. Duas fontes independentes dizem que o limite ali é outro, o radar da própria ANTT e o OSM:

| Placa que manda no lugar | 40 ou menos | 50 a 70 | 80 ou mais |
|---|---|---|---|
| Igual ao limite do radar da ANTT (dado publicado em 2026-12-20, o país) | 19 de 99 | 144 de 202 | 115 de 170 |
| Igual ao do radar da ANTT (CSV de 2022, sul e sudeste) | 4 de 54 | 119 de 159 | 53 de 98 |
| Nos mesmos radares, o `maxspeed` do OSM é igual ao do radar | 40 de 54 | 101 de 159 | 67 de 98 |
| Igual ao OSM, por km, a até 1 km da placa | 9% | 28% | 82% |
| Igual ao OSM, por km, a mais de 2 km da placa | 1% | 6% | 80% |

Dos 99 radares, 20 são de 110 km/h numa pista que saía com 40. Devem ser placas de alça, de acesso e de praça de pedágio, mas o conjunto
não diz. Sem elas fica o limite do OSM, que existe em 93% desses km, e o que sai nos 752 radares da pista principal do sul e
do sudeste passa a ser igual ao do radar em 463 (eram 428), menor em 51 (eram 99) e maior em 211 (eram 199). No pacote de Santa
Catarina, montado com e sem o corte sobre as cópias de 2026-11-08, 281 dos 327 km (por sentido) que saíam com 40 ou menos passam a
100 ou 110, do OSM, e 2 ficam sem limite. O corte vem depois da cópia guardada (`antt_placas.MIN_KMH`, em `context.national`): vale
também para a cópia antiga, e a trava de encolhimento segue comparando leituras inteiras.

**A pista marginal.** O campo `tipo_de_pista` diz se a placa é da pista principal ou da marginal, e o gerador não o lia. A rota do
SNV é uma só para as duas, e a placa da marginal mandava na principal até a próxima placa. Na BR-101 em Balneário Piçarras (SC), a
principal tem 100 km/h no km 101,275 e no km 111,450, e uma placa de 40 da marginal no km 102,492 punha 40 por 9 km. No CSV de 2022,
871 das 10.980 placas que caem numa rota do SNV são da marginal, e elas mudam o limite em 482 dos 15.086 km (por sentido): baixam em
400, sobem em 31 e são as únicas em 51.

Jogar fora a da marginal não basta: na Dutra, a de 40 km/h vem como "Principal" (230 de 453) e a de 90 como "Marginal" (33 de 83). Por
isso **a placa da marginal só confirma**: com o mesmo limite da última da principal, nada muda; com outro, a ANTT não dá limite dali até
a próxima placa (`antt_placas._intervals`), e fica o do OSM, que existe em 98% desses km. Ele dá razão à regra: onde a da marginal baixava
o limite, é igual ao da principal em 293 de 380 km e ao da marginal em nenhum. Esta parte só vale na próxima leitura boa, porque a cópia
antiga não diz de que pista é cada placa. O log conta as da marginal: se um arquivo vier sem o campo, sai zero.

**O que ficou como estava:** o alcance das placas de 50 ou mais, que também parece longo demais (`PENDENCIAS.md`).

### DER-PR — a malha das rodovias estaduais (2026-12-24)

**Não entrou.** A pergunta era se ela dá posição aos medidores do Inmetro que só dizem "PR-xxx km": são cinco lugares no estado
inteiro, e um dos três que dá para conferir sairia a 870 m do radar.

**A malha.** WFS do governo do Paraná (`geoserver.pr.gov.br/geoserver/wfs`, camada `seil_der:sistema_rodoviario_lin_p31982`, em
GeoJSON: 1,7 MB compactado, sem licença escrita). São 2.268 trechos com rodovia, SRE, km inicial, km final, situação e
jurisdição, uma linha por trecho, desenhada do km inicial ao final. Fora os planejados, 1.998 servem, e o comprimento da linha
difere do que o km diz em 32 m na mediana (p90 149 m).

**O que ganharia posição** (Inmetro de 2026-11-08): 79 medidores dizem "PR-xxx", 67 com km, 42 deles válidos, em 27 lugares.

| Lugares com medidor válido | |
|---|---|
| Já têm radar publicado, da ANTT: são as rodovias estaduais que entraram nas concessões federais | 21 |
| Sem trecho na malha (PR-092 km 396,9; ela acaba no km 395,15) | 1 |
| Ganhariam posição (PR-151 km 184,785, km 223,1 e km 304,25; PR-444 km 0,85 e km 1,8) | 5 |

**A posição**, contra os 27 radares da ANTT em rodovia estadual do Paraná, que têm coordenada e km:

| Referência | Mediana | Até 100 m | Até 500 m | Pior |
|---|---|---|---|---|
| Malha do DER-PR | 82 m | 16 de 27 | 27 de 27 | 419 m |
| SNV, contra os radares do DNIT (2026-09-29) | 226 m | 34% | | |
| Marcos do OSM (2026-09-29) | 83 m | | | |

O km é tão bom quanto o da malha da GOINFRA (km impresso a até 500 m do da malha: 27 de 27 aqui, 599 de 604 lá), só que de lá sai o
sentido, não a posição. Os três lugares da PR-151 são praças de pedágio (quatro medidores de 40 km/h, um por faixa), e a praça
publicada pela ANTT está a 13 m do km em Sengés, a 271 m em Jaguariaíva e a **867 m** em Carambeí, onde o OSM já tem os dois
radares: o terceiro sairia repetido e no lugar errado. Radar no lugar errado é pior que radar faltando.

Nas BR do estado a malha não serve: o km dela não é o das concessões (95 de 225 radares da ANTT a até 500 m), e para elas há o SNV.

**Para o que ela serve:** o sentido de 24 radares da ANTT nessas rodovias, que saem sem ele porque o SNV não tem rodovia estadual.
Está no `PENDENCIAS.md`.

### Juiz de Fora — o cadastro da Prefeitura, confirmado pelo Inmetro (2026-12-25)

A Secretaria de Mobilidade Urbana (SMU) publica os radares no servidor de mapas da cidade, camada `mob_radares` (ArcGIS REST, sem
token; `sources/juiz_de_fora.py`, código `JUIZ-DE-FORA`). Abre do Brasil e de fora: 14 de 14 pontos do check-host.net em 2026-12-25,
dois deles nos EUA. São 75 registros: 69 de velocidade (só velocidade, ou velocidade e avanço de sinal), 5 de faixa exclusiva e 1 de
restrição de caminhões. O servidor não declara licença.

**O cadastro é a rede de 2022.** Os pontos são os da lista que a Prefeitura divulgou em 29/04/2022, na instalação. Em 13/08/2026 ela
contava 41 radares funcionando, 6 em mudança de lugar e 13 locais parados, e dois tipos de equipamento, os de velocidade e os mistos.
Lido inteiro, o cadastro traria radar que já não existe e, em 4 pontos, o limite antigo (60 km/h na Rua Paracatu e na Ladeira
Alexandre Leonel, onde o medidor aprovado em agosto de 2026 é de 50).

**A regra:** entra o radar que tem no Inmetro um medidor fixo com a aferição em dia **no mesmo endereço e no mesmo sentido** (mesma
rua, com folga para a grafia e para o nome encurtado, e número a até 10; ou o mesmo cruzamento). O limite é o do cadastro, se o
medidor o confirma; senão o do medidor. Com o Inmetro de 2026-11-08, dos 69:

| Situação no Inmetro | Pontos |
|---|---|
| Aferição em dia no endereço e no sentido: **entram** | 32 |
| Em conserto, à espera de nova verificação ("Reparado") | 15 |
| Aferição vencida em julho ou agosto de 2026 | 4 |
| Sem aferição desde 2024 | 9 |
| Nenhum medidor no endereço | 6 |
| Medidor só no outro sentido (39 e 43) | 2 |
| Endereço sem número nem cruzamento (29, "Atrás do Museu") | 1 |

Os 37 de fora voltam sozinhos quando o Inmetro os aprovar. Ficam **de fora**, e não com `active=0`: inativo, o radar do cadastro
apagaria o do OSM a até 30 m, e em três pontos ele existe. As 6 câmeras sem velocidade também ficam: o Inmetro não as afere, e a
Prefeitura não as contava entre os equipamentos em operação.

Distância ao radar mais perto de `brasil/radares.csv` publicado em 2026-12-20:

| Conjunto | Pontos | A até 50 m | De 50 a 200 m | Novos (> 200 m) | Limites que discordam |
|---|---|---|---|---|---|
| Cadastro inteiro | 69 | 17 | 6 | 46 | 4 |
| Confirmados | 32 | 13 | 3 | 16 | 0 |

**A posição** confere: os 32 estão a até 14 m da rua de mesmo nome no OSM. O endereço deles no cadastro do IBGE fica a 30 m na mediana e
a até 100 m em 22 dos 28 que ele acha, mas erra feio em dois: põe a Rua Coronel Vidal, 580, a 1,5 km e a Av. Deusdedith Salgado, 4895, a
680 m (onde o OSM tem um radar a 39 m do ponto da Prefeitura). Por isso o medidor que confirma um radar do cadastro fica no ponto do
cadastro (`SourceData.meter_spots`, que vai junto na cópia guardada) e não é geocodificado: sem isso sairia um radar a mais, no lugar errado.

O Inmetro responde 404 desde 24/12: enquanto isso, a lista de confirmados fica a da cópia guardada. Se o cadastro ou o Inmetro não
puderem ser lidos, vale a última leitura boa, como nas outras fontes.

### Coordenada errada na lista de uma prefeitura: a rua que a fonte cita (2026-12-25)

Lista digitada à mão tem algarismo trocado: o ponto cai noutro bairro sem sair da cidade, e a caixa do município não percebe. A fonte
que traz o endereço guarda as ruas dele no radar, e a montagem as procura entre as vias do OSM, na mesma leitura do extrato
(`datakit/street_check.py`). Se a rua do radar existe na cidade (a até 10 km) e nem ela nem a que ela cruza passa a até 200 m do
ponto, o ponto sai, com uma linha no registro; o medidor do Inmetro preso a ele volta a ser procurado pelo endereço. Rua que o OSM
não tem com aquele nome não prova nada, e o ponto fica. Com o OSM de novembro, os pontos certos ficam a até 37 m (Santo André),
126 m (São Luís) e 14 m (Juiz de Fora) de uma rua citada, e os errados de Santo André, de 237 m a 2,9 km.

### Radar de rodovia no lugar errado: a rodovia e o km que a fonte cita (2026-12-28)

A ANTT, o DER-SP e a planilha das concessões da PRF dão, para cada radar, a rodovia, o km e a coordenada, digitados à mão. Um
algarismo trocado põe o radar a quilômetros dali, às vezes em cima de uma rua qualquer, onde o aviso é falso. A montagem confere a
posição com duas provas independentes (`datakit/road_check.py`):

* **a rodovia:** a distância até a via mais perto do OSM com o `ref` dela, medida na mesma leitura do extrato que tira os radares;
* **o km:** a reta entre dois radares da mesma rodovia não passa da diferença de km entre eles.

Sai o radar que falha nas duas: a mais de 2 km da rodovia **e** desmentido por pelo menos um vizinho de km. Só é vizinho o radar que
está na rodovia dele; senão um fora do lugar desmentiria os certos. Medido com o OSM de novembro:

| Lista | Com rodovia e km | A mais de 2 km da rodovia | Fora do lugar |
|---|---|---|---|
| DER-SP (Artesp e DER) | 1.883 | 30 | 26 |
| ANTT | 1.180 | 10 | 10 |
| PRF (concessões) | 1.250 | 12 | 12 |

Os 48 foram conferidos um a um e estão a 2,5 km ou mais. Os outros quatro do DER-SP estão certos: ficam no trecho urbano da SP-225 em
Jaú, onde o OSM não põe o `ref`, a 2,3 km no máximo, e nenhum vizinho os desmente. Rodovia que o OSM da região não tem não prova nada.
O DNIT fica fora: as BRs dele que coincidem com rodovia estadual estão no OSM com o `ref` do estado, e nenhum dos 1.774 radares da
lista está longe de uma via.

**O km sozinho não tira radar.** Na BR-101 de Santa Catarina o "116,501" de Biguaçu é o 196,5 (o errado é o km, não o lugar), e o
Contorno de Florianópolis também é BR-101, com um km 40,9 como o de Joinville. Por isso fica o radar que está na rodovia citada, mas
num ponto que nenhum vizinho confirma. No DER-SP são oito, e não dá para saber se o errado é o km ou o lugar: SP-255 km 77,5 e 141,83,
SP-322 km 431,009 e 442,37, SP-330 km 103,8 e 105,5 (Norte), SP-333 km 110,48 e 110,66.

**ANTT e PRF, o mesmo equipamento.** As duas listas trazem a mesma BR e o mesmo km, digitados à parte, e o km casa as duas
(`sources/prf_concessions.py`). Antes só valia a posição, a até 150 m: dos 52 equipamentos da PRF que entraram como "o que faltava na
ANTT" até 27/12, 32 já estavam no pacote, no mesmo km, 13 deles a mais de 2 km dali. Agora o que a ANTT já trouxe não entra de novo.
Quando as duas põem o equipamento a mais de 2 km uma da outra, os vizinhos de km dizem qual está certa: em seis (BR-101 km 7,9 no ES,
BR-116 km 497,22, 701,9 e 702,05 em MG e 143,49 em SP, BR-476 km 152,05 no PR) é a PRF, e em cinco deles a coordenada da ANTT é a
de outro radar da lista, a até 213 m. O limite que não existe em placa também sai (`plate_kmh`): a ANTT dava 10 km/h para carro e 80
para caminhão no km 40,9 da BR-101, em Joinville, que o Inmetro, a PRF e o OSM dão como de 100.

### Limite da ANTT que o medidor do Inmetro desmente (2026-12-28)

A lista de radares da ANTT traz o limite do carro e o do caminhão, digitados à mão. Dos 1.180 radares ativos com BR e km (lista de
29/09/2026), 850 têm um medidor do Inmetro em dia no mesmo km (a até 50 m; cópia de 08/11/2026): em 821 o limite do carro é o do
medidor, em 5 o medidor mostra o do caminhão e em 24 mostra outro número. Até 27/12 saía sempre o da ANTT.

Quem desempata é quem mais diz o limite do lugar (`inmetro_status.Witnesses`): a planilha da PRF, no mesmo km da mesma BR, e o radar
do OSM a até 60 m. Se eles repetem um dos dois números, e só um, vale esse; senão o radar sai sem limite, como no DER-SP.

| Radar | ANTT | Inmetro | PRF | OSM | Sai |
|---|---|---|---|---|---|
| BR-060 km 391 (GO) | 60 | 80 | 80 | 80 | 80 |
| BR-101 km 40,9 (SC) | 10 | 100 | 100 | 100 | 100 |
| BR-101 km 58,805 (RJ) | 60 | 50 | 50 | 50 | 50 |
| BR-101 km 198,801 (SC) | 40 | 60 | 60 | 60 | 60 |
| BR-101 km 415, os dois sentidos (RJ) | 100; caminhão, 80 | 80 | 80 | — | 80 |
| BR-116 km 106,1 (SP) | 110 | 100 | 100 | 100 | 100 |
| BR-116 km 121,8 (PR) | 80 | 60 | 60 | — | 60 |
| BR-163 km 837,2 (MT) | 40 | 60 | 60 | — | 60 |
| BR-262 km 443,73 (MG) | 60 | 40 | — | 40 | 40 |
| BR-262 km 474,75 (MG) | 60 | 80 | — | 80 | 80 |
| BR-277 km 0,95 (PR) | 40 | 60 | 60 | — | 60 |
| BR-050 km 182,1 e 182,2 (MG) | 50 | 70 | 50 | 50 no segundo | 50 |
| BR-116 km 70,165 (RJ) | 60 | 40 | 50 | 60 | 60 |
| BR-163 km 694,2 (MT) | 60 | 50 | 60 | — | 60 |

Sem limite ficam dez: BR-101 km 79,1, 181,15, 182,89 e 184,34 no ES; BR-040 km 129,3, BR-262 km 355,94 e BR-381 km 326,425 em MG;
BR-116 km 70,255 e 108,17 no RJ; BR-060 km 101,2 em GO. O medidor com duas velocidades, uma por faixa ou por sentido (16 dos 7.806 em
dia numa rodovia), confere com qualquer uma delas: o da BR-116 em Ubaporanga, MG, mostra 30 numa faixa e 60 na outra.

### Santo André — a lista da Semob (2026-12-25)

A página "Fiscalização Eletrônica de Trânsito" do Observatório da Mobilidade liga um PDF com texto (`sources/santo_andre.py`, código
`SANTO-ANDRE`). O caminho do arquivo leva o mês da edição (`2026/09`), por isso o endereço é procurado na página. As seções dizem o que
cada equipamento faz: velocidade (radar fixo e lombada eletrônica) e avanço de sinal com velocidade entram como `FIXED`; avanço de sinal
sem velocidade, como `RED_LIGHT`; a parada sobre a faixa e a restrição de caminhões vão para o `cameras_fiscalizacao.csv`
(`SANTO-ANDRE:CAM`). Os pontos de coleta de imagens (muralha) e as câmeras de videomonitoramento, no fim do PDF, não entram. O servidor não
declara licença.

**Aferição:** a lista traz a série de cada equipamento de velocidade, e o Inmetro registra a mesma (`inmetro_serials.py`): os 42 pontos de
velocidade acham, todos, um medidor na mesma rua. Em 10 deles a última aprovação é de setembro de 2023 a janeiro de 2024: ficam **de fora**,
como em Juiz de Fora, e não com `active=0`, que apagaria o radar do OSM a até 30 m (5 dos 10 têm um a até 16 m, publicado hoje como ativo).
Na Rua Jorge Beretta, 212, a lista diz 40 km/h e o medidor, 50: sai sem limite.

**Coordenada:** falta o `-` ou o ponto decimal em várias (`-23692717`, `46.507112`), refeito porque a cidade toda é sul e oeste. Quatro
linhas estão noutro bairro e saem pela rua citada (`street_check.py`): Av. dos Estados com Telavive e com Ayrton Senna (2,7 km e 850 m),
Santos Dumont x Firestone C/B (2,9 km) e Oratório x Dardanelos (237 m).

Leitura da edição de setembro de 2026 com o Inmetro de 08/11/2026, e distância ao radar mais perto de `brasil/radares.csv` publicado em
2026-12-20:

| Tipo | Pontos | A até 50 m | De 50 a 200 m | Novos (> 200 m) | Limites que discordam |
|---|---|---|---|---|---|
| Velocidade (`FIXED`) | 31 | 20 | 2 | 9 | 0 |
| Avanço de sinal (`RED_LIGHT`) | 24 | 2 | 0 | 22 | — |

Vão junto 44 locais no `cameras_fiscalizacao.csv` (41 de parada sobre a faixa e 3 de restrição de caminhões). Conferidos no mapa, 5 pontos
(Estrada do Pedroso, Cesário Bastos, Av. dos Estados 5001, Maravilhas x Beirute e Toledo de Camargo 5464) ficam sobre a rua citada, a até
37 m, e o limite da via no OSM, onde há, é o mesmo.

**Alcance:** abre dos EUA (5 de 5 nós do check-host.net em 2026-12-25), onde roda o GitHub Actions; de quase todos os outros países, o
tempo esgota. Fica fora do túnel; se o Actions passar a falhar, entra em `TUNNEL_HOSTS`.

### Joinville — os estudos técnicos da Prefeitura, confirmados pelo Inmetro (2026-12-25)

A página "Estudos Técnicos - Equipamentos de Fiscalização Eletrônica" liga 114 PDFs, o levantamento técnico de cada local (Resolução
Contran 798/2020), e 2 resumos bienais sem coordenada, que não entram (`sources/joinville.py`, código `JOINVILLE`). Radar, lombada
eletrônica (40 km/h) e radar semafórico medem velocidade: todos `FIXED`. O servidor não declara licença.

**Só o que o Inmetro confirma:** o estudo diz onde o aparelho é instalado, não se ele ainda opera. Entra o ponto que tem um medidor com a
aferição em dia no mesmo endereço (`inmetro_places.py`, a mesma regra de Juiz de Fora), e no sentido certo: o estudo com uma coordenada
por sentido exige o de cada uma; o de um sentido só exige esse quando o Inmetro o usa naquele endereço, mesmo vencido (se ali o Inmetro dá
outro nome ao sentido, vale o endereço). Faixa em dia com velocidade diferente da do estudo: sai sem limite (1 caso, Albano Schmidt 1078,
com uma faixa de 40 e outra de 60).

**Download:** o servidor é lento (mediana 0,3 s, alguns arquivos 10 a 20 s), e os 114 somam uns 50 MB. A primeira geração baixa todos, em
série (2 a 3 minutos); o texto fica em `data/raw/joinville/estudos.json`, guardado no cache do Actions, e as seguintes pedem só a página,
os estudos novos e até 10 dos guardados há mais de 30 dias. Há um teto de 10 minutos, e um servidor fora do ar não é insistido (5 falhas
seguidas); faltando mais de 5 estudos, a fonte usa a última cópia inteira e o que baixou fica para a próxima.

Leitura de 2026-12-25 com o Inmetro de 08/11/2026: 119 pontos nos estudos, 105 radares. Ficam de fora 10 pontos sem medidor em dia no mesmo
endereço e sentido e 4 repetidos (os dois sentidos com a mesma coordenada). Entre os 10, o sentido norte/sul da São Paulo 4434 (aferição
vencida em 2025) um "140 m antes da" rua e um "próximo a" uma mecânica, que não dão número nem cruzamento para casar. Distância ao radar mais perto
de `brasil/radares.csv` publicado em 2026-12-20:

| Tipo | Radares | A até 50 m | De 50 a 200 m | Novos (> 200 m) | Limites que discordam |
|---|---|---|---|---|---|
| Velocidade (`FIXED`) | 105 | 70 | 19 | 16 | 0 |

Quase todos os de até 200 m são o radar `INMETRO` de hoje, posto pelo endereço, que passa à coordenada do estudo. Conferidos no mapa, 5
pontos (Almirante Jaceguay 3261, Marquês de Olinda 2795, Marquês de Olinda x XV de Novembro, Albano Schmidt 5164 e Santos Dumont 6880)
ficam a até 10 m da rua citada, e o limite do radar publicado ou da via no OSM, onde há, é compatível. Os 105 ficam a até 42 m de uma rua
citada.

**Alcance:** abre dos EUA e de quase todos os nós do check-host.net (2026-12-25): fica fora do túnel.

### São Luís — a lista da SMTT, não integrada (2026-12-25)

A SMTT publica em PDF a lista dos equipamentos com coordenada e série. Ficou **de fora**: o site recusou o pedido de um cliente genérico (403
do Cloudflare), o `robots.txt` dele veda as pastas onde o arquivo está e, fora do Brasil, o check-host.net recebeu 403 em todos os nós. Não
se troca a identificação do cliente para passar. A edição de 2026 lida antes da recusa tem 58 coordenadas; 18 delas ficam a mais de 200 m de
qualquer radar publicado (medida crua, sem os filtros nem a conferência no mapa). Para integrar, falta a autorização ou um endereço de dados
da própria SMTT.

### Relações de fiscalização do OSM: o radar é o aparelho (2026-12-28)

Além do nó `highway=speed_camera`, o OSM descreve o radar por uma relação `type=enforcement`. Pela documentação
([Relation:enforcement](https://wiki.openstreetmap.org/wiki/Relation:enforcement)), `device` é o aparelho, `from` é o lugar
da placa de aviso, antes dele, e `to`, onde a fiscalização acaba. `enforcement=maxspeed` é um radar comum; o radar de trecho,
que mede a velocidade média entre dois pontos, é `enforcement=average_speed`.

O gerador lia outra coisa: todo `maxspeed` com `from` e `to` virava radar de trecho, na posição do `from`. Medido nos
extratos de novembro (1.058 relações, 36 delas desativadas: 613 `maxspeed`, 319 `traffic_signals`, 110 `access`, nenhuma
`average_speed`) e na edição de 2026-12-27:

* os 445 `SECTION` publicados tinham de 1 a 693 m do começo ao fim: nenhum é radar de trecho;
* em 176 deles o aparelho também estava no arquivo, como `FIXED`, a 56 m na mediana e a até 693 m: um radar, dois avisos;
* nos 192 aparelhos com duas relações (velocidade e avanço de sinal), saía ainda um `RED_LIGHT` no mesmo `from`.

Agora sai um radar por aparelho, na posição dele, com o limite da relação se o nó não trouxer; o que mede velocidade é `FIXED`
mesmo que também pegue o avanço de sinal, como nas listas da CET, de Curitiba e de Santo André. Sem aparelho marcado (30
relações), fica a ponta onde a fiscalização acaba. Com os mesmos extratos, os pontos de radar do OSM passam de 10.440 para
9.999: nenhum radar de trecho, 150 avanços de sinal em vez de 331, e nenhum lugar perde o radar, fora um aparelho que o próprio
nó diz desativado (`disused:highway`) e um medidor de altura (`enforcement=maxheight`), que não é radar.

O sentido do trânsito vai do `from` ao `to`, e bate com a via de mão única onde os nós estão em 453 de 472 relações. Não é
usado: o radar do OSM continua sem sentido, que avisa dos dois lados. Também não é usada a posição do nó: 5.909 dos 9.976 radares
do OSM estão dentro de uma pista de mão única, mas, onde a lista oficial tem radar nos dois sentidos, em 14 de 78 lugares o OSM
só tem o nó de um lado, e com sentido o outro lado perderia o aviso.

### Pontos de atenção do OSM (2026-11-08)

Ideia tirada dos apps de alerta Super Tripper (Pod e Dash), que além dos radares avisam de perigos na via e de pontos de
atenção. A base deles não serve: mistura a SCDB.info (comercial; os termos proíbem repassar os dados), o OSM e o DNIT
sem dizer a origem de cada ponto. O que entrou aqui vem só do OSM:
`osm_pbf.load_hazards`, arquivo `pontos_atencao.csv` por estado (pacote schema 9). Etiquetas: `railway=level_crossing`
(passagem de nível), `highway=speed_display` (painel de velocidade) e `hazard=*` (os valores da wiki agrupados em curva,
cruzamento perigoso, travessia de animais, área escolar e queda de barreira; o resto vira `HAZARD`).

Leitura dos extratos de 2026-11-08 (38 s nas cinco regiões): 19.174 pontos, 17.391 passagens de nível, 793 `HAZARD`,
467 curvas, 332 painéis de velocidade, 116 áreas escolares, 31 travessias de animais, 31 quedas de barreira e 13
cruzamentos perigosos. Ficaram de fora: semáforos (`highway=traffic_signals`, mais de 12 mil só no Norte, Nordeste e
Centro-Oeste, que não pedem aviso), travessias de pedestre e placas de pare e de dê a preferência.

Também da análise dos mesmos apps, as recomendações de uso para quem faz app (aviso pela distância na rota, filtro de
sentido só com GPS preciso, grupos de alerta, dois avisos por radar) estão em docs/PARA_APPS.md, "Para quem faz app de alerta".

### Limites como trechos (2026-11-08)

`<UF>/limites_trechos.csv` no zip `pardal-<UF>.zip` da release (pacote no schema 10; decidido em 2026-11-08: só na
release, não no repositório, porque somam ~172 MB e mudam a cada geração com o OSM; no zip, SP cai de 29,0 para 6,1 MB, MG de
30,6 para 7,3 MB, PR de 11,7 para 2,7 MB). No `catalogo.json` publicado, a entrada `limit_lines` traz `release_asset`,
`asset_path`, `bytes`, `sha256` e `count` (o `publish.rewrite_catalog` troca o `file` do build por esses dois campos). O
limite como a via, não como pontos. Colunas
`limit_kmh,source,estimated,limit_low_kmh,direction_deg,highway,oneway,wkt`; o `limites.csv` não mudou. Código em
`datakit/limit_lines.py` (juntar, cortar, escrever), `osm_pbf.load(..., lines_out=)` (vias do OSM) e `rio.py`, `cet_sp.py`,
`antt_placas.py` (trechos oficiais).

**Do OSM.** Cada via com limite, sinalizado ou estimado, na mesma passada que gera os pontos e com as mesmas regras de
estimativa (`maxspeed`, `maxspeed:forward/backward`, zona sem número, classe da via; tronco/primária/secundária sem `lit`
esperam o fim da leitura para saber se é cidade). Diferenças dos pontos, de propósito:
- *Mão única* (`oneway=yes/-1`, e também autoestrada e rotatória, que o OSM sobreentende): a linha vem desenhada no sentido do
  trânsito (`oneway=-1` é virada) e só vale o limite do sentido que existe; `maxspeed:backward` numa via `oneway=yes` é
  ignorado (os pontos o emitem). `direction_deg` fica vazio: a mão única já diz o sentido, e a coluna `oneway=1` avisa.
- *Mão dupla com `maxspeed:forward` ≠ `backward`*: uma linha por sentido, cada uma desenhada no sentido do trânsito, com
  `direction_deg` = rumo médio. O sentido sem valor ganha a estimativa de sempre, também como linha de um sentido só (os pontos
  a emitem sem sentido).
- `highway` (classe da via) e `oneway` (`1`/`0`) vão para o CSV porque o app (ou o roteador) costuma saber a classe e a mão da
  via em que está: ajudam a escolher entre duas vias paralelas e a não casar uma rua com uma marginal. Nas fontes oficiais
  que não os informam, as duas colunas ficam vazias.
- *Geometria*: Douglas-Peucker a 3 m por via, coordenadas com 5 casas (~1,1 m). Medido em SP (280.926 vias, 110.080 km, antes de
  juntar): sem simplificar 70,4 MB; a 1 m 48,6; a 2 m 40,7; a 3 m 36,8; a 5 m 32,9; a 8 m 30,2 MB. Em 30.000 vias sorteadas, o
  maior desvio de um vértice original para a linha simplificada a 3 m foi de 3,0 m (mediana 1,7 m). Ficou 3 m: abaixo disso o
  arquivo cresce 10-30% sem ganho para casar a via (a largura de uma pista é maior).
- *Juntar* (`limit_lines.join`): vias que se encontram numa ponta (id do nó no OSM, a coordenada nas fontes oficiais) com o mesmo
  limite, fonte, estimativa, classe e sentido viram uma linha só, até 5 km. Só se junta onde exatamente duas pontas se
  encontram (num nó com três vias iguais não dá para saber qual segue); linha de mão única ou de um sentido só junta no
  sentido do trânsito. SP: 280.926 linhas → 155.372 (-45%), 36,8 → 29,2 MB. O teto de 5 km evita uma linha de centenas de km
  que o app teria de ler inteira para casar uma posição.

**Das fontes oficiais.** Rio: o trecho de logradouro da prefeitura (a geometria já vinha na camada que gera os pontos); CET de
São Paulo: a geometria das vias de trânsito rápido (70) e arteriais (50) da classificação viária do GeoSampa; ANTT: a placa vale
da posição dela até a próxima do mesmo sentido (máx. 10 km), como nos pontos, e a rota do SNV é cortada onde qualquer
trecho começa ou termina: valor igual nos dois sentidos dá uma linha sem sentido, diferente (ou um sentido só) dá uma linha por
sentido, desenhada no sentido do trânsito (crescente do km = como o SNV está desenhado, decrescente = ao contrário), com
`direction_deg` = rumo médio. Pontos e linhas de cada fonte saem da mesma leitura (`rio._segments`, `cet_sp._classified_features`
guardam as respostas na execução; a ANTT baixa o arquivo das placas duas vezes). As linhas oficiais têm cópia guardada própria
(`Rio trechos (linhas)`, `CET-SP limites (linhas)`, `ANTT placas (trechos)` em `data/raw/fontes/`); sem cópia e sem a fonte, a falha
vira aviso (não barra o `publish.py`) e o estado sai só com as linhas do OSM, sem corte. Não há reserva pela edição publicada
(ela só tem os pontos oficiais).

**Corte do OSM pelo oficial** (`limit_lines.cut`), no espírito do `override_limits`: cada linha do OSM é medida a cada 20 m, e o
ponto fica de fora se há uma amostra de um trecho oficial a até 50 m (o mesmo raio dos pontos) **e** de orientação compatível
(rumos até 30° de diferença, módulo 180°: uma rua que cruza a via oficial não é cortada). Oficial sem sentido (Rio, CET) cobre
qualquer sentido; oficial de um sentido só (ANTT) cobre a via de mão única do mesmo sentido, e a de mão dupla só quando
os dois sentidos têm trecho oficial ali (como nos pontos: com placa de um sentido só, o OSM fica). As sequências de pontos
sem cobertura viram linhas novas (simplificadas a 1 m); sobra com menos de 40 m sai. Medido em SP (155.372 linhas do OSM, 110.000
km) com as linhas oficiais de SP (11.830: ANTT 1.157 + CET 10.673):

| Oficial | raio / ângulo | OSM tocado | cortadas | inteiras fora | km antes → depois |
|---|---|---|---|---|---|
| ANTT | 50 m / 30° | 9.845 | 2.388 | 1.603 | 5.809 → 3.837 |
| ANTT | 25 m / 30° | 9.845 | 1.769 | 937 | 5.809 → 4.226 |
| ANTT | 50 m / 90° (sem orientação) | 9.845 | 3.193 | 2.118 | 5.809 → 3.767 |
| CET | 50 m / 30° | 16.202 | 7.538 | 6.054 | 6.025 → 3.407 |
| CET | 25 m / 30° | 16.202 | 6.782 | 5.559 | 6.025 → 3.526 |
| CET | 50 m / 90° | 16.202 | 9.776 | 7.069 | 6.025 → 3.219 |
| ANTT + CET | 50 m / 30° (o do build) | 23.961 | 9.786 | 7.593 | 10.929 → 6.399 |

Escolhido 50 m / 30°: o raio dos pontos, e a orientação evita cortar a rua transversal e a paralela que cruza (a 90° o corte
passa a levar também as transversais). Dos 10.929 km de OSM tocados em SP, o corte tira 4.530 km, e a CET leva a maior parte porque a classificação viária cobre as avenidas e o OSM as desenha em duas pistas (duas linhas de mão única por
linha oficial). No Brasil (lido com as linhas oficiais da ANTT e da CET; as do Rio ficaram de fora, ver abaixo): 46.965 km
de OSM tocados → 28.553 km. O Rio não foi medido: o servidor da prefeitura (`pgeo3`) respondeu com erro e timeout durante a
medição de 2026-11-08, e RJ saiu sem corte pelo Rio. A medição do corte do Rio fica para o build.

**Tamanho** (CSV; medido sem build, chamando `osm_pbf.load` nos cinco extratos de 2026-11-08 e as funções do pacote; os pontos
são só os do OSM, sem os oficiais, então o `limites.csv` real é um pouco maior):

| UF | linhas | `limites_trechos.csv` | linhas estimadas | pontos do OSM (`limites.csv`) |
|---|---|---|---|---|
| SP | 159.701 | 29,0 MB | 80.871 | 16,4 MB |
| MG | 93.197 | 30,6 MB | 46.480 | 15,1 MB |
| RS | 54.562 | 13,5 MB | 27.472 | 8,2 MB |
| PR | 48.808 | 11,7 MB | 22.199 | 6,9 MB |
| BA | 34.403 | 13,3 MB | 25.309 | 7,8 MB |
| RJ | 25.846 | 6,7 MB | 14.813 | 3,4 MB |
| GO | 29.804 | 6,3 MB | 19.383 | 4,5 MB |
| Brasil (27 UFs) | 663.631 | 171,9 MB | 359.672 | 101,0 MB |

O maior arquivo é o de MG, com 30,6 MB (teto de 95 MB). Os trechos pesam cerca de 1,7 vez os pontos (a geometria são ~1,1 milhão
de vértices só em SP). Não há versão em `brasil/`: a soma, 172 MB, passaria do teto, e o app baixa o estado. Metade das linhas
é estimada (`estimated=1`): se o arquivo pesar demais para o app, a coluna deixa filtrar. Tempo (nesta máquina): a passada
do OSM com as linhas levou 145 s para o recorte de SP, 188 s para o sudeste inteiro, 4,3 GB de memória no pico; juntar e
cortar leva segundos por estado.

**Fora do escopo.** Os limites oficiais de outros órgãos (DER-SP, Goinfra) vêm como pontos, sem geometria de trecho; vias sem
`maxspeed` e fora da rede principal (residencial, serviço, estrada sem classe) continuam sem linha nem estimativa, como nos
pontos. Uma via do OSM de mão dupla com oficial de um sentido só fica inteira (nos dois sentidos).

### Câmeras de fiscalização sem velocidade (2026-11-08)

`estados/<UF>/cameras_fiscalizacao.csv` (pacote no schema 11): `lat,lng,kind,source,active`. O CET de São Paulo, a BHTrans e a
Setran de Curitiba listam locais de câmeras que fiscalizam outras infrações; o gerador as descartava (`cet_sp._enforces`: só V e
A; `bh._kind`; `municipal.parse_curitiba`). Agora vão para um arquivo à parte, para não misturar com radar de velocidade. O
`radares.csv` não mudou. O mesmo local pode estar nos dois: dos 615 locais do CET com outra infração, 610 também são radar de
velocidade ou de avanço de sinal.

**Códigos do CET** (tabela `Enquadramentos` do mesmo relatório Power BI, com a legenda de cada código, lida em 2026-11-08; o
dicionário do CSV do GitHub manda consultar essa tabela): V velocidade e A avanço de sinal (radares.csv); `EXD`/`EXE` faixa
exclusiva (direita/esquerda) → `BUS_LANE`; `CPD`/`CPE` conversão proibida (direita/esquerda) → `NO_TURN`; `P` parada sobre a
faixa de pedestres → `STOP_ON_CROSSWALK`; `R` rodízio → `ROAD_ROTATION`; `Z` (ZMRC), `VR` (VER) e `PR` (faixa proibida,
caminhão à esquerda) → `TRUCK_RESTRICTION`; `F` (ZMRF, fretados) → `CHARTER_RESTRICTION`; `MT` motocicletas →
`MOTORCYCLE_RESTRICTION`; `S` trânsito seletivo → `OTHER` (2 locais). Todo código da base tinha legenda; um código novo cai em
`OTHER`.

**BHTrans** (tipo do controlador): conversão-retorno em local proibido → `NO_TURN`, invasão de faixa exclusiva (MOVE) →
`BUS_LANE`. **Curitiba** (títulos dos ícones da página da Setran): Parada na faixa → `STOP_ON_CROSSWALK`, Conversão proibida →
`NO_TURN`, Retorno proibido → `NO_U_TURN`, Conversão obrigatória → `MANDATORY_TURN`, Faixa Exclusiva → `BUS_LANE`, Peso Bruto Total
→ `TRUCK_RESTRICTION`.

**Escolhas.** Uma linha por local e infração, não uma lista com `;` (o app filtra por `kind` e liga/desliga o grupo; um local
com cinco infrações vira cinco linhas de ~45 bytes, e conversão à direita e à esquerda são uma linha só). Só locais em operação
(`active` é sempre `1`; a coluna fica por simetria com o `radares.csv`): os 1.195 locais desativados do CET não ajudam um app de
alerta. `source` com código próprio (`CET-SP:CAM`, `BHTRANS:CAM`, `CURITIBA:CAM`): a reserva pela edição publicada procura radares
no `brasil/radares.csv` pelas partes da coluna `source`, e com o código do radar essas câmeras voltariam como radar.

**Onde passam.** Ficam fora do `SourceData.cameras` das três fontes (ali viram radar na mescla, entram na trava de queda do
`publish.py` e na cópia guardada da fonte). `BuildContext.enforcement_cameras` as lê à parte, depois de `official()`: o CET
reaproveita a tabela que a leitura dos radares guardou em `data/raw/cet_sp_locais.json` (sem segunda consulta ao Power BI),
a BHTrans e a Setran leem o CSV e a página uma vez só por execução (`bh._csv_text`, `municipal._curitiba_html`) para os
radares e para as câmeras. Cada fonte tem cópia guardada própria (`CET-SP (outras câmeras)`, `BHTRANS (outras câmeras)`,
`Curitiba (outras câmeras)`); sem cópia, a falha vira aviso, não falha (o arquivo não tem reserva pela edição). Só as fontes
ligadas no build são lidas.

**Contagens** (2026-11-08): CET de São Paulo 615 locais ativos, 1.306 linhas (`ROAD_ROTATION` 388, `TRUCK_RESTRICTION` 384,
`CHARTER_RESTRICTION` 174, `STOP_ON_CROSSWALK` 170, `BUS_LANE` 158, `MOTORCYCLE_RESTRICTION` 19, `NO_TURN` 11, `OTHER` 2); BHTrans
(MG) 51 locais (`NO_TURN` 28, `BUS_LANE` 23); Curitiba (PR) 234 locais, 320 linhas (`STOP_ON_CROSSWALK` 223, `NO_TURN` 44,
`NO_U_TURN` 20, `MANDATORY_TURN` 17, `BUS_LANE` 12, `TRUCK_RESTRICTION` 4). Total: 1.677 linhas, 900 locais. O Rio publica
em PDF seções de faixa exclusiva, carga e conversão sem coordenada (`rio.parse_list` as descarta); não entram.

### Contornos das UFs (2026-11-08)

`brasil/ufs.geojson` e a chave `ufs_geojson` do `catalogo.json` (`datakit/build_ufs.py`): uma feição por UF (`uf`, `name`) com a
malha oficial do IBGE já usada no recorte, simplificada (shapely, `simplify(tol, preserve_topology=True)`) e com quatro casas. Medido
nas 27 UFs: contorno cheio 1.001 KB; tolerância 0,002° → 836 KB; 0,005° → 457 KB; 0,01° → 250 KB; 0,02° → 132 KB. Casas decimais
(4 ou 5) não mudaram o tamanho. Escolhida a 0,02° (132,9 KB; alvo ≤ ~150 KB). Erro: o maior desvio de um vértice do contorno
original para o simplificado é de 3,0 km (no Pará; a tolerância é de 0,02°, ~2,2 km, e a preservação da topologia passa um pouco
dela); no sentido inverso, 0,1 m. É para o app escolher os pacotes pela posição, não para decidir a divisa: perto dela (uns 5 km) o
app deve olhar também os estados vizinhos. Sem `shapely` ou sem a malha, o arquivo não sai.

## Sentido dos radares e das placas (2026-09-29)

`direction_deg` em radares e limites: rumo do trânsito fiscalizado (graus a partir do norte),
vazio = os dois sentidos ou desconhecido. Como cada fonte informa o sentido e como vira rumo:

| Fonte | Campo | Conversão para rumo | Medição |
|---|---|---|---|
| ANTT — Radar | `sentido` Crescente/Decrescente (+ `rodovia`, `uf`) | Rota do SNV da BR: direção em que o km cresce no ponto (±50 m), +180° no decrescente | km da ANTT cresce no mesmo sentido do SNV em todas as concessões; lado da pista confirma o sentido em 96% dos radares a 25-80 m do eixo |
| DNIT — PNCV | `Faixas` (`P-C-n` crescente, `P-D-n` decrescente) | Idem, SNV | 927 de 1.774 com um sentido só; lado da pista confirma em 95-100% a > 15 m do eixo |
| DER-GO | `Sentido-CD` (Crescente/Decrescente), `Código SRE`, `Complemento` (km), da lista de equipamentos em PDF | Malha estadual da Goinfra (KMZ do mapa rodoviário, `SRE-GO_2025.kmz`): trechos por SRE com km inicial/final, km de cada vértice pelo comprimento (até 2026-11-19, o FeatureServer `MalhaEstadual_gdb`, com os mesmos campos). Ver "DER-GO — lista oficial" abaixo | Trecho desenhado do km inicial ao final em 599 de 604 pontos (km impresso a até 500 m de um dos dois lados); sentido igual ao da cópia anterior em 260 de 280 pares; lado da pista confirma em 96% a 25-80 m do eixo (27 de 28) e 91% a 15-80 m |
| Artesp (concessões SP) | `Sentido` Norte/Sul/Leste/Oeste (nominal da rodovia) | Só com o radar claramente sobre uma pista de mão única do OSM (a pista do outro sentido 6 m ou mais além), e o nominal não pode contrariar essa pista; em via de mão dupla, vazio (ver a conferência abaixo) | — |
| DER-SP (rede própria) | `Faixas` (`N-1`, `S-1`, `L-1`, `O-1`) | Idem Artesp; "N-1, S-1" = os dois sentidos | Ver "Conferência do sentido em SP" abaixo |
| CET-SP (radares da capital) | Descrição "(CENTRO/BAIRRO)" ou "(BAIRRO/CENTRO)"; pares de lugares ("RAPOSO/MARGINAL") sem sentido utilizável | Mesma regra da Artesp: sentido da pista de mão única em que o radar está; centro/bairro (rumo que se afasta ou se aproxima do marco zero) só confere. Com par de lugares, vale a pista sozinha | Ver a conferência abaixo |
| OpenStreetMap | `direction` do radar | **Não usado** (`osm_pbf.USE_OSM_DIRECTION = False`). Código pronto: graus e pontos cardeais direto; `forward`/`backward` pela direção do way no nó | 1.587 dos 9.888 radares do OSM têm `direction`. Nas BRs (radar a > 15 m do eixo) o lado da pista confirma o sentido em só 38% dos 88 casos (DNIT 97%, ANTT 89%, DER-GO 90%, DER-SP 78%); a < 40 m de um radar oficial com sentido, 1 em cada 3 aponta o contrário. Muitos mapeadores marcam para onde a câmera olha |
| ANTT — Sinalização (placas) | `sentido` Crescente/Decrescente | SNV, como os radares | Por km de rodovia: 4.845 km com o mesmo limite nos dois sentidos (ponto sem sentido), 3.690 km com limites diferentes (antes descartados; agora um ponto por sentido), 1.871 km com placa de um sentido só (antes valia para os dois; agora só para o sentido dela) |

Vazio pode ser "os dois sentidos" ou "não dito", e a diferença conta quando duas linhas caem no mesmo ponto. A ANTT lista 192
radares como "Crescente/Decrescente" (29/09/2026), e 9 deles dividem o ponto com outra linha, de um sentido só (BR-376/PR
km 45,1; BR-101/ES km 107,08): até 27/12/2026 saíam só com esse sentido, e quem vinha do outro lado não era avisado. Agora a
linha que diz "os dois" (ANTT) ou que tem faixas das duas pistas (DNIT) leva essa informação até a junção (`both_ways`), e o
radar sai sem sentido.

A medição do "lado da pista": no Brasil se anda pela direita, então num trecho de pista dupla
o radar do sentido crescente fica à direita do eixo (olhando para onde o km cresce). Perto do
eixo (< 15 m) o próprio eixo do SNV/Goinfra é impreciso e a concordância cai para 63-86%; com o
radar claramente numa das pistas ela sobe para 94-100%, o que mostra que o erro está no eixo,
não no sentido informado. O rumo em si vem da tangente da via e não depende desse deslocamento.

### Conferência do sentido em SP (2026-09-29)

Artesp, DER-SP e CET dão só o sentido nominal, então a conferência usou a posição do radar,
sem olhar o sentido: com o radar claramente sobre uma pista de mão única do OSM (a pista do
outro sentido a 6 m ou mais além), o sentido daquela pista é a referência.

| Fonte | Concordância (radar sobre pista de mão única inequívoca) |
|---|---|
| DER-SP / Artesp | 609 de 701 = 87% |
| CET-SP | 297 de 319 = 93% |

Nos casos em que discordam, a coordenada põe o radar numa pista e o sentido nominal manda para
a outra, e não há como saber qual dos dois erra. Regra adotada (`osm_pbf.resolve_probes`): nesses
casos o radar fica sem sentido (vale para os dois). Depois da regra, a mesma conferência dá
625 de 626 (DER-SP/Artesp) e 295 de 296 (CET) = 100%, com 849 e 373 radares com sentido (75 e 23
ficaram sem sentido pela regra).

Tentativa de conferir o nominal em via de mão dupla pela quilometragem: malha do DER-SP (KMZ do
"Sistema Rodoviário Estadual", trechos com km inicial/final, orientados pela ligação com o trecho
seguinte; o km calculado bate com o impresso no radar em 708 de 738) mais a planilha "Malha
Rodoviária" da Artesp (qual sentido nominal é o crescente em cada trecho). Resultado: 81% de
concordância com a posição em pista de mão única, pior que os 87% do método pela via do OSM;
a geometria está certa, o que erra é o próprio sentido nominal em ~13-19% dos radares. Sem
referência independente para a via de mão dupla, a regra final (`osm_pbf.POSITION_CONFIRMS`)
só publica o sentido confirmado pela posição: sentido errado faz o radar sumir para quem passa,
sentido vazio só avisa nos dois sentidos. Em via de mão dupla não há referência
independente: o lado da via não serve, porque as coordenadas ficam a poucos metros do eixo
(concordância de 46-82%, casos demais perto do eixo para concluir).

### Sentido pelo lado da via de mão dupla: medição (2026-10-07)

Pergunta: dá para dar sentido aos radares que não têm, pelo lado do eixo da via em que o ponto
está? No Brasil se anda pela direita, então numa via de mão dupla o poste à direita do eixo
(olhando num sentido) fiscalizaria aquele sentido. Só medição: nada mudou nos pacotes.

Gabarito: os 3.679 radares dos pacotes de 2026-10-06 que já têm `direction_deg`. Para cada um,
o trecho de via do OSM mais perto (até 40 m; vias de veículo, extratos regionais da Geofabrik
da mesma geração), o lado do eixo e o rumo inferido, contra o sentido conhecido (certo se a
menos de 90°).

- 2.471 têm uma pista de mão única como via mais perto (o caso que `resolve_probes` já cobre;
  conferência: o sentido da pista bate em 2.321, 94%).
- 1.187 ficam numa via de mão dupla: é o caso medido. 18 caíram numa transversal (eixo a mais
  de 45° do sentido) e 3 não têm via a 40 m.

Acerto em via de mão dupla, por distância do ponto ao eixo do OSM:

| Fonte | 0-3 m | 3-6 m | 6-10 m | 10-15 m | 15-25 m | Total |
|---|---|---|---|---|---|---|
| DNIT | 78% (88) | 91% (139) | 90% (147) | 87% (46) | 80% (5) | 88% (426) |
| ANTT | 65% (62) | 80% (88) | 79% (111) | 88% (43) | 67% (9) | 77% (313) |
| DER-GO | 60% (177) | 83% (147) | 90% (89) | 73% (15) | 100% (2) | 75% (433) |
| Todas | 66% (330) | 84% (377) | 86% (350) | 82% (108) | 72% (18) | 79% (1.187) |

Por classe da via: `trunk` 87% (642), `primary` 79% (400), `secondary` 71% (80), `tertiary` 27%
(11), `residential` 17% (30). Rente ao eixo o lado é sorte; em rua de bairro, o ponto mais perto
costuma ser outra rua.

Melhor recorte (escolhido entre ~100, o que infla o número): DNIT em `trunk`/`primary`, de 6 a
15 m do eixo, 171 de 178 = 96,1% (limite inferior de Wilson 95%: 92,1%; metades sorteadas de
94,4% a 98,9%). Concentrado no RS (84 de 84) e SC (25 de 25); no ES, 15 de 19.

Por que não serve: os radares do DNIT sem sentido no pacote **não** são de sentido
desconhecido. Na planilha do PNCV, 973 fiscalizam faixas de um sentido só, 783 fiscalizam
faixas dos dois sentidos (`P-C-n` e `P-D-n`) e 18 não informam; os sem sentido são quase todos
os de dois sentidos, e o vazio está certo (vale para os dois). Dos 870 sem sentido, 275 cairiam
no recorte acima: dar um sentido a eles faria o radar sumir para quem passa no outro. Nas fontes
que não informam sentido nenhum (OSM, Inmetro, Detran-DF, prefeituras), os radares são urbanos,
o gabarito não tem como medi-los, e o que ele mostra em via urbana (`secondary` 71%,
`residential` 17%) fica longe dos 95%.

Recomendação: **não adotar**. O vazio continua significando "os dois sentidos ou
desconhecido". A medição confirma, por um terceiro caminho, que o sentido do DNIT de um sentido
só está certo (88-91% a 3-15 m do eixo, com o erro do eixo do OSM somado).

### CET-SP — radares da capital (2026-09-29)

Fonte: "Locais fiscalizados" da página Fiscalização Eletrônica do Trânsito da CET
(cetsp.com.br), um relatório Power BI público atualizado todo dia, lido pela API pública do
relatório (`sources/_powerbi.py`, tabela `tblFiscalizacaoEletronica`: código do local,
coordenada, descrição, enquadramentos, velocidade, ativação/desativação). 2.125 locais, 931
ativos; 905 fiscalizam velocidade (V, 867, com limite) ou avanço de sinal (A, 38). 627 já
estavam no pacote pelo OSM (a < 30 m), 278 são novos. Os locais só de rodízio, faixa
exclusiva, conversão proibida etc. ficam de fora. Alternativa descartada: o pacote `radarsp` (ciclocidade),
que tem um dicionário de locais de 2024 montado a partir de pedido por LAI; a fonte da CET é
a original e está atualizada.

**Reserva (desde 2026-11-08):** a CET também publica a mesma base em CSV no GitHub
(`github.com/cetsp-dados/dados-fiscalizacao-eletronica`, `Base_Locais_Fiscalizados.csv`, desde
2026-10-27, com dicionário de dados): mesmos campos e nomes, mais número de série, faixas, captura e
redutor; enquadramentos separados por ";" e datas em AAAA-MM-DD. É atualizada à mão (em 2026-11-08:
2.074 locais e a última ativação/desativação em 2026-10-20, contra 2.127 e 2026-11-05 no Power BI).
`cet_sp._rows_with_fallback` lê as duas e usa o CSV só quando o Power BI falha ou quando a data mais
recente de ativação/desativação do CSV é mais nova que a do Power BI (aviso no build nos dois casos);
se as duas falharem, a cópia da última leitura boa em `data/raw/`. O portal de dados abertos da
prefeitura (`dados.prefeitura.sp.gov.br`, conjunto "Fiscalização Eletrônica - Locais Fiscalizados",
CC-BY) tem a mesma base em XLSX/CSV mensal, mas atrasada (a mais nova é de 06/2026): não é usado.

### Auditoria das junções (2026-09-30)

Simulada com os dados de antes das junções (sem a CET), com `data/audit/juncoes_<UF>.csv`:

| Junção | Pares | Distância mediana / p90 | Limites diferentes | Outros |
|---|---|---|---|---|
| Entre órgãos | 11 | 18 / 28 m | 0 | — |
| OSM + OSM (≤ 8 m) | 141 | 6 / 8 m | 1 (1%) | 14 com um lado radar de trecho (vira trecho) |
| OSM + oficial (≤ 30 m) | 1.692 | 14 / 26 m | 61 de 686 (9%; ANTT 23, Detran-DF 13, Rio 8) | 22 pontual x trecho (vira trecho); 15 com situação diferente (oficial inativo: DER-SP cancelado 7, DNIT com aferição vencida 7) |

Os pares com limite diferente estão à mesma distância que os outros (mediana 18 m): é o mesmo
equipamento com limite divergente entre as fontes; vale o oficial. Situação diferente: vale o
oficial (mesma lógica dos desativados da CET). As regras ficam como estão.

Busca de vizinhos (2026-09-30): as junções usavam uma grade de células quadradas em graus e só
olhavam as 8 células em volta; como o grau de longitude encolhe com a latitude, pares a
leste-oeste perto do raio escapavam (em teste sintético com o ponto na borda da célula, desde
23° S). Agora `datakit/common/spatial.py` abre as células que cobrem o raio nos dois eixos; o
mesmo valeu para a margem da sonda de sentido no OSM e para a caixa das linhas com km (SNV, malha
do DER-GO). Refeitas as junções sobre os radares já publicados, apareceram só 4 pares a mais
(OSM + oficial em DF, PI e SP; OSM + OSM no RS): o efeito era raro, mas não mais.

### Em que UF fica cada ponto (2026-09-30)

Antes cada UF recortava as listas pelo próprio polígono (malha simplificada do IBGE): o que caía
fora de todos sumia de todos os pacotes — ponte, orla, ilha (os 12 radares da ANTT na Ponte
Rio-Niterói, a até ~2,8 km do polígono do RJ) — e o que caía em dois polígonos sobrepostos saía
nos dois. Agora `datakit/common/ufassign.py` decide uma vez por ponto: o polígono que contém; se
nenhum, a UF mais perto a até 5 km; se nada a 5 km, nenhuma. Ponte/túnel fica com a UF de
qualquer uma das pontas. Sobre a linha de base (2,86 milhões de pontos, 0,9 s): só 24 pontos de
limite mudam, os que saíam em PE e PB ao mesmo tempo (ficam na PB). Os pontos que estavam fora
de todos os polígonos só aparecem no próximo build.

Build de conferência (GO, RJ e SC, mesmos extratos do OSM) contra o build anterior: GO sai com
os mesmos radares e estruturas; o RJ ganha os 12 radares da ponte (9 posições; 4 juntados ao OSM)
e 6 radares do OSM na orla, 1.731 pontos de limite fora de todo polígono (Rio 1.365, ANTT 86 na
ponte, OSM no resto) e 88 pontes/túneis; SC ganha 175 limites e 3 estruturas na orla/ilha. Saem
7 limites do OSM no RJ e 3 em SC, agora cobertos por um limite oficial a até 50 m. Os pacotes
passaram a sair direto da memória (sem os tiles intermediários); a volta pelos tiles arredondava
as coordenadas e juntava por acaso alguns pontos de limite a ~1 m um do outro (10 nos 3 estados),
que agora ficam os dois.

### Radar de órgão estadual ou municipal fora da UF do órgão (2026-10-01)

Nos dados publicados em 01/10/2026 (17.800 radares; 6.983 de órgão estadual, distrital ou
municipal), 4 estavam numa UF que não é a do órgão. Distância até o polígono da UF do órgão:

| Fonte | Caiu em | Coordenada | Distância da UF do órgão |
|---|---|---|---|
| DETRAN-DF | GO | -15.58148, -47.34271 | 0,1 km |
| DER-SP | MG | -22.26290, -46.59110 | 10,0 km |
| DER-SP | PR | -23.18713, -49.96888 | 16,0 km |
| DER-SP | SC | -27.88159, -50.65344 | 380,1 km |

Órgão estadual não fiscaliza a 10 km para dentro do estado vizinho: os três do DER-SP são
coordenada errada na fonte. Regra (`_drop_far_from_home` em `datakit/build.py`): radar de órgão
de outra UF fica se estiver a até 5 km da UF do órgão (a mesma folga da divisa); mais longe, sai,
e o build registra no log. Fontes federais e o OSM não entram na regra.

O campo `coverage.level` do catálogo contava esses radares: SC, PR e MG saíam com cobertura
estadual por causa de um radar do DER-SP cada, e o DF saía só como "federal" porque o Detran-DF
não era contado. Agora o nível só conta órgão da própria UF, e o Detran-DF conta como estadual.

`coverage.sources` não segue a regra do nível: lista toda fonte que tem pelo menos um radar no pacote da UF,
da própria UF ou de fora. Conferido em 16/11/2026 no catálogo publicado de 08/11/2026: o `SEINFRA-BA` consta em PE
porque 1 radar dele (FIXED, 50 km/h, -9,40037 -40,52278, na margem pernambucana do São Francisco, em frente a
Juazeiro) cai dentro do polígono de PE, a 1,7 km do de BA (menos que os 5 km de `_drop_far_from_home`, então
não é descartado como coordenada errada). Os outros 77 do SEINFRA-BA estão em BA (74 sozinhos e 3 juntados ao OSM), e
os 78 da fonte fecham sem repetição. Não é defeito do montador do `coverage`: nada atribui fonte por bbox, ele só
lê a coluna `source` do `radares.csv` da UF. Quem consome o `coverage.sources` para decidir "que fontes valem para
este estado" deve ler como "fontes presentes no pacote" e usar o `level` para a esfera de cobertura própria da UF.

### Endereços do Inmetro geocodificados pelo CNEFE do IBGE (2026-10-01)

O CNEFE do Censo 2022 (`ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/
Censo_Demografico_2022/Arquivos_CNEFE/CSV/`, um CSV por UF e um por município) traz, para cada
um dos 106,8 milhões de endereços do país, tipo, título e nome do logradouro, número, latitude,
longitude e o nível da coordenada (`NV_GEO_COORD`: 1 e 2 são do próprio endereço). É o
geocodificador nacional com número de porta que faltava. Licença específica do CNEFE não
confirmada (dado público do IBGE, como a malha das UFs já usada).

Medidores fixos e válidos do Inmetro só com endereço, no país: 7.311 locais distintos. Como o
endereço vem escrito:

| Forma | Locais | |
|---|---|---|
| Rua + número ("AV. CABO BRANCO, Nº 2300") | 3.054 | 41% |
| Cruzamento ("AV. T 7 X AV. CASTELO BRANCO") | 1.849 | 25% |
| Setor de Brasília ("VIA M2 QNM 20") | 260 | 3% |
| Quadra e lote (quase só Goiás) | 142 | 1% |
| "A 23 m da rua tal" | 108 | 1% |
| Outro (ponto de referência, "em frente a…") | 1.898 | 25% |

Goiás é atípico (707 locais: 260 de Brasília, 166 cruzamentos, 130 quadra/lote, só 78 com
número); SP tem 2.572 locais, 1.265 com número.

Medição em quatro capitais que têm lista oficial com coordenada, para ter com o que comparar.
Rua + número: o nome da rua é normalizado (sem acento, abreviaturas expandidas, sem o tipo do
logradouro) e procurado no CNEFE do município (igual, ou parecido com o mesmo último nome); o
ponto é o do número mais próximo na rua, interpolando entre o menor e o maior. Cruzamento: o par
de endereços mais próximos entre as duas ruas, se ficarem a até 80 m um do outro. Distância do
ponto obtido até o radar publicado mais perto (qualquer fonte):

| Cidade | Locais | Rua + número, com número a até 20 de um endereço do CNEFE | Cruzamento |
|---|---|---|---|
| Belo Horizonte | 119 | 56: mediana 26 m, 80% a ≤ 50 m, 92% a ≤ 100 m | 4: mediana 72 m |
| Fortaleza | 106 | 54: mediana 25 m, 61% a ≤ 50 m, 77% a ≤ 100 m | 26: mediana 32 m, 73% a ≤ 50 m, 88% a ≤ 100 m |
| Recife | 71 | 16: mediana 22 m, 62% a ≤ 50 m, 87% a ≤ 100 m | — |
| João Pessoa | 74 | 26: mediana 14 m, 84% a ≤ 50 m, 88% a ≤ 100 m | 17: mediana 26 m, 82% a ≤ 50 m |
| Soma | 370 | 152: 72% a ≤ 50 m, 86% a ≤ 100 m, 91% a ≤ 200 m | 47: 72% a ≤ 50 m, 85% a ≤ 100 m |

Funil nas quatro: dos 370 locais, 220 têm número; a rua foi achada em 200 (91%; 188 com o nome
igual); em 152 há endereço no CNEFE com número a até 20 do procurado. Sem esse filtro (os 200):
57% a ≤ 50 m e 75% a ≤ 100 m. Dos 64 cruzamentos, as duas ruas foram achadas em 53 e ficam a até
80 m em 47.

Leitura: a distância mede o erro por baixo, porque parte dos locais do Inmetro não está em lista
nenhuma (o que sobra a mais de 200 m pode ser radar que falta na base, não erro). Mesmo assim é
outra ordem de precisão em relação ao "rodovia + km" medido antes (SNV: mediana 226 m, 34% a
≤ 100 m): aqui a mediana fica entre 14 e 32 m. **Não medido:** cidades sem lista oficial, onde
não há com o que comparar, e as formas de Goiás e de Brasília (quadra/lote e setor).

**Virou fonte do gerador** (`datakit/inmetro_addresses.py`, `sources/cnefe.py`,
`common/address.py`). Regra: o ponto do endereço nunca move um radar conhecido. A até 100 m de um
radar de velocidade (ativo antes de inativo), só o confirma: a fonte ganha `+INMETRO` e o limite
é preenchido se faltava; radar inativo de fonte sem situação própria (OSM, DNIT, DER-GO,
Detran-DF) volta a ativo. Longe de todos, vira radar novo com fonte `INMETRO`; dois locais do
Inmetro a até 30 m um do outro são um só.

Desde 28/12/2026, o limite que só o OSM dá baixa para o do medidor, se é maior. Nos 983 locais com os dois limites, 75 diferem;
nos 25 destes com radar de órgão a até 60 m, o menor é um dos limites do órgão em 17 e o do OSM, em 13. O caso comum é a via que
a prefeitura baixou: em 21 dos 26 locais em que o OSM diz mais e não há radar de órgão perto, são 60 no OSM e 50 no medidor em dia
(Fortaleza, Osasco, Ponta Grossa, Itajaí).

País inteiro, sobre os 17.800 radares publicados em 01/10/2026:

| | |
|---|---|
| Locais com "rua + número" ou cruzamento | 4.693 |
| Localizados pelo CNEFE | 2.938 (2.111 pelo número, 827 pelo cruzamento) |
| Radares conhecidos confirmados | 835 (50 ganharam limite, 1 voltou a ativo) |
| Radares novos | 1.714 (1.397 com limite), em 197 municípios |

Por UF, os novos: SP 678, PR 197, SC 164, MG 143, RS 123, GO 82, MS 54, MT 54, CE 35, BA 33, PA
23, PB 16, PE 16, TO 14, RJ 13, PI 12, RO 12, RN 10, AP 9, AM 8, MA 7, RR 6, ES 5; nenhum em AC,
AL, DF e SE. Cidades com mais: Joinville 102, Maringá 63, Guarulhos 63, Taubaté 42, Campinas 38,
Cascavel 37, Jacareí 34, Jundiaí 31. O DF fica de fora porque os endereços de Brasília são por
setor, forma que o leitor não trata.

Conferência com a fonte já integrada, nas cinco cidades com lista oficial completa (São Paulo,
que não entrou na medição acima, e as quatro de antes): 483 locais localizados, mediana de 23 m
até o radar publicado mais perto, 89% a ≤ 100 m, 6% entre 100 e 300 m, 4% a mais de 300 m. Ou
seja, nessas cidades cerca de 1 em cada 10 locais viraria "radar novo" sem que a lista oficial o
confirme: é o tamanho do erro esperado entre os novos. No resto do país (2.432 locais) a
distribuição tem dois grupos: 23% a ≤ 100 m de um radar conhecido, 5% entre 100 e 300 m e 71% a
mais de 300 m. Erro de posição encheria a faixa do meio; o grupo de longe é radar que a base
não tinha.

A conferência em São Paulo achou um erro do leitor de endereços, corrigido: a vírgula de um
decimal ("A MAIS 24,7 METROS DO NUMERO 966") e uma distância ("2 METROS APÓS A AV. …") eram lidas
como número de porta e punham o radar no número 5 ou 7 da avenida, a centenas de metros.

**Ruas de mesmo nome (2026-12-28).** Um município tem mais de uma rua com o mesmo nome (a Avenida
Londres e a Praça Londres, as duas Ruas S de Itaitinga), e o cadastro tem endereço com a coordenada
errada. O leitor juntava tudo numa lista só: a mediana dos endereços com o número caía no meio de
duas ruas, e a interpolação ia de uma até a outra. Dos 2.255 locais com número achado, 342 têm
endereços de número parecido em mais de um lugar; 23 pontos saíam a mais de 300 m do que saem agora,
12 deles a mais de 1 km (São Paulo: "AVENIDA BRASIL X RUA COLOMBIA" a 12 km, no cruzamento das
vielas de mesmo nome). Dos 17 radares do Inmetro publicados em 27/12 a mais de 45 m de qualquer via,
7 eram isto; os outros são a posição da casa num terreno grande ou numa rua que o OSM não tem. Agora os
endereços a até 20 números do procurado são separados por lugar (vizinhos a até 200 m) e o ponto sai
de um lugar só, escolhido por prova: o tipo escrito ("AV." não é a praça), o bairro citado, o único
com o número exato ou, sem nenhum exato, o único com números dos dois lados. Sem prova, nenhum
ponto. Quem julgou as regras foram os radares de outras fontes, quando há um a até 100 m de um só dos
lugares: o número exato acerta 90 de 97, os dois lados 6 de 6, o tipo 7 de 7 (o bairro decide 11
casos e quase nenhum tem radar por perto para julgar); "o número mais perto" acerta 3 de 5 e "o
lugar com mais endereços" 5 de 13, e por isso não entram. No país: 2.854 pontos iguais, 172 mudam
até 100 m, 34 mudam mais (10 passam a coincidir com radar conhecido; antes, nenhum) e 45 somem.

**A casa e a rua (2026-12-28).** O ponto do cadastro é o da casa, e o medidor fica na rua: metade dos
pontos está a 7 m ou mais da rua do endereço, e 110, a mais de 45 m (terreno grande, esquina). Em 53
endereços a casa fica mais perto de outra rua do que da citada (em 42 a menos de 15 m de uma transversal),
e o alerta saía na rua errada: o radar da Avenida Brasília, 4689, em Curitiba, saía na Rua Jacob Teides
Sobrinho. Agora o endereço com número leva a rua, e a leitura do extrato do OSM acha o ponto dela mais perto
da casa (`street_check.Frontage`): a até 100 m, o radar sai ali; mais longe, ou se o OSM não tem rua com esse
nome, fica na casa. Com o OSM e o Inmetro de novembro, 2.100 dos 2.221 endereços vão para a rua, 120 deles
por 30 m ou mais. Contra os 549 que têm um radar de órgão a até 300 m, a distância mediana cai de 20 para
17 m (304 chegam mais perto, 71 se afastam); dos 14 que andam 45 m ou mais, 12 chegam mais perto e 1 se
afasta. Contra os radares do OSM, 27 e 5 dos 32 que andam isso. Acima de 100 m a prova se perde (contra o
OSM, 9 chegam mais perto e 7 se afastam), e daí o limite. O cruzamento fica onde estava: o ponto já está
entre as duas ruas, e pô-lo numa delas não o aproxima de radar nenhum (mediana de 33 m antes e depois).
Custa cerca de 40 segundos a mais na leitura dos cinco extratos.

**O leitor de endereços (2026-12-28).** As expressões que leem o texto não contavam com o acento nem com as outras formas de
escrever a mesma coisa. Número: "NÚMERO 1315" (só "NUMERO"), "próximo ao nº 2838", "N.º 301", "NR. 1334", "PRÓX. 1944",
"PX 6557", "DEFRONTE 9515" e "AV. BENTO GONÇALVES 9515". Cruzamento: "CRUZ. R. SANTOS", "CRUZAMENTO C/", "INTERSEÇÃO",
"ESQ. RUA X", "C/ RUA X", "/ RUA X", e o sentido pelas iniciais no meio ("AV. IPIRANGA L/O X RUA SILVA SÓ"). Dos 8.333
locais com aferição em dia em 08/11, 4.955 eram lidos e 3.060, localizados; agora, 5.735 e 3.870. Os 810 a mais caem como os
que já saíam: dos 529 pelo número, 295 a até 100 m de um radar de outra fonte, 36 entre 100 e 300 m e 198 mais longe; dos 281
cruzamentos, 191, 26 e 64 (dos 831 de antes, 361, 45 e 425). Nos radares do país são cerca de 320 confirmados e 230 novos a
mais. Ficam de fora, por errarem mais, a distância até uma rua ("a 46 metros da ALAMEDA X": 66, 15 e 15 de 96) e o "próx. da
rua tal" (27, 7 e 31 de 65). O número depois de uma barra é o da rua escrita depois dela: "RUA ISRAEL, LATERAL DO MERCADO
SUPERPASSOS / AVENIDA SÃO PEDRO, 1332", em Chapecó, saía no 1332 da Rua Israel, a 2,8 km da esquina das duas.

**A cidade do Rio fica como estava**, com os endereços que já eram lidos: pôr mais radares dela pelo cadastro do IBGE espera
uma decisão. Para ela: dos 73 locais que o leitor novo localizaria na cidade, 71 ficam a até 50 m e 72 a até 100 m de um radar
da lista da prefeitura lida em 08/11 (a que ainda tinha os que o geocodificador dela deixou de achar em 01/12) ou do OSM, e o
outro, a 245 m. Eles poriam um radar em 26 lugares onde a edição de 27/12 não tem nenhum a até 100 m. Para ligar, basta
apagar `_AS_BEFORE` em `inmetro_addresses.py`.

Custo: o cadastro de 295 municípios soma 1,1 GB e é baixado uma vez (o Censo não muda); com os
arquivos em `data/raw/cnefe/`, a geocodificação do país leva cerca de 2 minutos.

### Build depois da revisão do gerador (2026-09-30)

Build completo (27 UFs, mesmos extratos do OSM) contra o anterior: 0 falhas; radares 17.748 →
17.798, limites 2.844.362 → 2.861.115, estruturas 127.107 → 127.467; nenhuma UF caiu mais de 5%.
Diferenças: pontos na ponte/orla/ilha fora do polígono antigo que antes sumiam (47 radares, 8.491
limites, 342 estruturas); troca de UF na divisa pela malha oficial do IBGE (7 radares, 1.826
limites, 100 estruturas, quase todos a < 5 km da divisa); limites do OSM com sentido (3.524
pontos); radares com a situação do próprio órgão em vez da do Inmetro (BHTRANS+OSM,
DNIT+ANTT); um radar do OSM a 29,7 m de um oficial, antes não achado, juntado; e pares de pontos
a ~1 m que o arredondamento intermediário juntava por acaso. Junções auditadas: OSM + oficial
2.460 (mediana 13 m, 76 com limite diferente), OSM + OSM 150, entre órgãos 42.

### Limite por sentido no OSM (2026-09-30)

Vias com `maxspeed:forward` / `maxspeed:backward` (placa diferente em cada sentido), medidas nos 5
extratos: 2.218 ways (814 km), quase tudo no Sul (1.854 ways, 618 km). 1.958 deles (689 km) não
têm `maxspeed` — saíam com o limite estimado pela classe (670 km) ou sem limite (19 km); em 1.523
os dois sentidos têm valores diferentes. Outros 223 (85 km) têm `maxspeed` e um sentido diferente.
Agora saem pontos com `direction_deg` pelo rumo do way (forward = sentido do desenho, backward =
o contrário; o lado sem tag própria fica com o `maxspeed`). Mesmo valor nos dois sentidos = limite
comum, sem sentido. Um sentido só sinalizado e sem `maxspeed`: o outro continua com a estimativa.

### Malha das UFs: a oficial do IBGE (2026-09-30)

A malha vinha de um espelho no GitHub (geodata-br-states). Comparada com a API de malhas do IBGE
(v3, `intrarregiao=UF`):

| Malha | Tamanho | Vértices | Sobreposição entre UFs | Radares ANTT fora de todo polígono | Radares de órgão estadual/municipal fora da UF do órgão (6.981) |
|---|---|---|---|---|---|
| Espelho (antiga) | 5,6 MB | 137.335 | PE × PB | 12 | 5 |
| IBGE intermediária | 0,25 MB | 12.933 | nenhuma | 13 | 7 |
| **IBGE máxima** (adotada) | 1,0 MB | 51.981 | nenhuma | 8 | 4 |

Os 3 radares do DER-SP que caem em SC, PR e MG estão fora de SP em qualquer malha (coordenada da
fonte). Com a máxima, 1.878 dos 2,86 milhões de pontos publicados mudam de UF, todos na divisa
(PR/SC, PE/PB, BA/TO, MG/ES, MT/RO, DF/GO…); a área de cada UF muda menos de 0,7%.

### Radar repetido entre OSM e fonte oficial (2026-09-29)

A mescla por coordenada (5 casas, ~1 m) deixava passar o mesmo radar mapeado no OSM e publicado
por um órgão: 2.502 dos 10.420 radares do OSM ficavam a até 30 m de um oficial (CET-SP 812,
DNIT 488, DER-SP 451, ANTT 336, Fortaleza 243, BH 211...) e saíam em dobro no CSV/GPX/KML.
`model.absorb_osm` junta cada um ao oficial compatível mais perto (ativo antes de inativo; avanço
de sinal só com avanço de sinal; sentidos opostos não), herdando do OSM só o limite que falte e
o fim do trecho. Oficiais não se juntam entre si (radares de um e de outro sentido no mesmo km), fora o radar que o DER-SP lista
duas vezes ("DER-SP — o mesmo radar nas duas listas") e o que dois órgãos publicam (abaixo).

Outras junções (`model.merge_cross_agency`, `model.collapse_osm`): o mesmo radar publicado por
dois órgãos (11 pares a <= 30 m: Detran-DF/DNIT 10, ANTT/DNIT 1) vira um, com a posição de quem
tem sentido; dois radares do OSM a <= 8 m (278 pares) viram um. De 8 a 30 m, os ~1.550 pares do
OSM e os ~560 do mesmo órgão ficam: são quase sempre um equipamento por pista, por faixa ou por
aproximação de cruzamento. A coluna `source` junta as fontes com `+` (ex. `DNIT+OSM`).

Qual posição fica (medido nos 1.695 pares, contra o eixo das malhas oficiais com km: SNV,
Goinfra, DER-SP): ao longo da via as duas diferem pouco (mediana 9-13 m, p75 ~20 m; irrelevante
para o aviso, que começa centenas de metros antes). Para o lado da pista, a oficial é melhor: cerca
de metade dos radares do OSM está desenhada sobre a própria via (< 4 m do eixo: DNIT 53%, ANTT 47%,
DER-GO 55%, contra 23-32% dos oficiais), e, com sentido conhecido, a posição oficial fica do lado
certo da pista em 64% (DNIT, ANTT) e 59% (DER-GO), com 11-14% do lado errado; o OSM, 36-44%. No
DER-SP as duas empatam (54% x 50%). Por isso fica a posição oficial.

Limites do DER-DF (`Rodovias_2025`, campo `velocidade_max`, DERGeo): não usados. É um valor por
trecho inteiro de rodovia (geralmente o limite geral da via); onde já havia limite sinalizado a até
30 m, concorda em só 311 de 876 pontos (35%).

A CET também lista os locais desativados: radar do OSM a até 20 m de um deles, sem local ativo
a 30 m, fica `active=0` (`model.deactivate_near`); medido: 13 a 22 casos, quase todos
desativados em 2023-2024.

Sem sentido publicado: Rio (SMTR), BH, Detran-DF, DER-PE, Fortaleza, Recife, João Pessoa e os
limites do Rio e da CET-SP (trechos de rua, valem para os dois sentidos).

## DER-SE: a lista refeita (2026-12-28)

O órgão refez a planilha entre 10 e 28/12/2026: resumo, aba RADAR (129) e aba LOMBADA (20), o lugar num link curto do Google Maps
e nenhuma coluna de velocidade. O leitor antigo não acharia nenhum radar nela, mesmo com o site aberto. Comparada com a lista de
08/11 pela posição: 104 radares seguem no lugar (a até 60 m), 45 são novos ou mudaram, 26 saíram. Os 104 ficam com o limite que a
lista de novembro dava (`sources/der_se_limites.csv`); os 45 dependem do medidor do Inmetro, pela rodovia e o km, ou saem sem limite.

O site recusa a VPN do Actions desde 10/12, mas a planilha é do Google e abre de qualquer lugar: com a página recusada, o gerador lê
o último endereço visto nela (`SHEET`, em `sources/der_se.py`).
