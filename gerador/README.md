# Gerador do Pardal

Código que gera os arquivos deste repositório (`brasil/`, `estados/` e `catalogo.json`) a
partir das fontes abertas listadas no README principal.

## Requisitos

- Python 3.12 (é com ele que as versões são travadas e testadas, aqui e no Actions; o numpy fixado
  não instala abaixo do 3.11) e o binário `curl` no PATH (a PBH barra o TLS do Python, o curl passa)
- `pip install --require-hashes -r requirements.txt` (pyosmium, requests, openpyxl, shapely, numpy,
  pyshp, pypdf e as dependências deles)
- ~2 GB de disco para os extratos do OpenStreetMap e cerca de 1 h de processamento

## Como rodar

Da pasta `gerador/`:

```
python run.py datakit.build --all        # baixa as fontes e gera data/dist/ (27 UFs + Brasil)
python run.py datakit.build --uf GO      # só um estado
python scripts/publish.py               # monta brasil/, estados/ e catalogo.json na raiz do repositório
python -m unittest discover -s datakit/tests -t .
```

Verificação de estilo e de tipos (ferramentas em `requirements-dev.txt`, configuração em
`ruff.toml` e `mypy.ini`):

```
pip install --require-hashes -r requirements-dev.txt
python -m ruff check datakit scripts run.py
python -m mypy datakit scripts
```

Os testes e essas duas verificações rodam também no GitHub a cada push que mexe no código
(`.github/workflows/testes.yml`).

**Dependências travadas.** As dependências diretas ficam em `requirements.in` (gerador) e
`requirements-dev.in` (mais ruff e mypy), nas versões testadas. Os `requirements.txt` e
`requirements-dev.txt` são gerados deles pelo `uv`, com todas as dependências (inclusive as
transitivas) em versão exata e com o sha256 de cada arquivo do PyPI; os workflows instalam com
`--require-hashes`, então um pacote trocado no PyPI ou uma dependência nova faz a instalação falhar em
vez de entrar calada. Não edite os `.txt` à mão: mude o `.in` e gere de novo, da pasta `gerador/` (o
comando também está no topo de cada `.txt`):

```
uv pip compile requirements.in --generate-hashes --python-version 3.12 \
  --python-platform x86_64-unknown-linux-gnu -o requirements.txt
uv pip compile requirements-dev.in --generate-hashes --python-version 3.12 \
  --python-platform x86_64-unknown-linux-gnu -o requirements-dev.txt
```

**Atualizar o pypdf** pede uma conferência a mais: os testes usam trechos de texto, não os PDFs, e uma versão
que separe as palavras de outro jeito faz um leitor perder linhas sem erro nenhum. Antes de juntar, baixe os PDFs do
dia (Rio, SIE-SC, AGETO-TO, Detran-MA, SEINFRA-BA, SEMTRAN Porto Velho e GOINFRA) e compare o que o `parse` de cada
fonte tira deles na versão velha e na nova. Medido em 2026-12-24, da 6.21.4 para a 7.2.0 e para a 7.4.2: as mesmas
3.084 linhas nos 7 PDFs; do texto, só mudou o espaço entre as palavras do cabeçalho em três deles.

As actions dos workflows ficam fixadas pelo SHA do commit, com a tag no comentário
(`actions/checkout@<40 caracteres>  # v7.0.1`): uma tag pode ser movida, o SHA não. Para atualizar
uma action, resolva a tag nova (`gh api repos/<dono>/<action>/git/ref/tags/<tag>`; se for tag
anotada, siga até o commit) e troque o SHA e o comentário. O teste `PinnedBuild`
(`datakit/tests/test_publish.py`) barra action sem SHA, `pip install` sem `--require-hashes` e
pacote sem versão exata ou sem hash.

`build --all` já gera os radares em GeoJSON, KML e GPX; para gerá-los de novo sobre um
`data/dist/` existente: `python run.py datakit.build_formats`. Limites e estruturas saem só em
CSV; o `scripts/to_geojson.py` (na raiz do repositório) converte qualquer um para GeoJSON (testado em
`datakit/tests/test_to_geojson.py`).

Os extratos do OSM ficam em `data/raw/`. A cada build o gerador confere na Geofabrik se há
versão mais nova e só então baixa de novo; `--osm-local` usa os guardados sem conferir (útil
para repetir um build com os mesmos dados). Desde 20/11/2026 a Geofabrik guarda cada região em
subpasta (`brazil/<região>/<região>-latest.osm.pbf`); os arquivos guardados em `data/raw/` mantêm os
nomes de sempre. Se o link `<região>-latest.osm.pbf` falhar, o gerador tenta os
`<região>-AAMMDD.osm.pbf` da listagem da subpasta, do mais novo ao mais velho (no máximo 3), e usa o
primeiro que responder; um 404 passa ao próximo sem esperar (em 22/11/2026 o datado do dia estava na
listagem mas dava 404). Registra um aviso (é o mesmo arquivo; não bloqueia a publicação). Se nenhum
abrir, fica o arquivo guardado, também com aviso.

## Como funciona

| Módulo | Papel |
|---|---|
| `datakit/build.py` | Orquestra: fontes → mescla → UF de cada ponto → pacote por UF → catálogo → Brasil → formatos |
| `datakit/context.py` | O estado de uma execução (OSM da região, fontes oficiais, SNV, Inmetro, malha das UFs) e o contrato das fontes: cada fonte oficial expõe `fetch(ctx) -> SourceData` (radares, limites, locais desativados). As câmeras de fiscalização sem velocidade (CET, BHTrans, Curitiba) e os trechos oficiais de limite não passam pelo `SourceData`: têm leitura e cópia guardada próprias (`enforcement_cameras`, `national`) |
| `datakit/sources/` | Uma fonte por arquivo (OSM, DNIT, ANTT, placas ANTT, Inmetro, SNV, DERs, AGETO-TO, Detran-MA, SEINFRA-BA, Rio, BH, Detran-DF, capitais, EPTC de Porto Alegre, Transalvador, SEMTRAN de Porto Velho, Prefeituras de Mogi das Cruzes, de Juiz de Fora, de Santo André e de Joinville, CNEFE do IBGE) |
| `datakit/common/model.py` | Formato das linhas e a mescla: radar do OSM a até 30 m de um oficial compatível vira um só (o oficial); radar do OSM num local desativado pela CET fica inativo; limite oficial tira o do OSM a < 50 m (placa de um sentido só tira o do OSM só quando há placa dos dois sentidos) |
| `datakit/common/lrs.py` | Quilometragem das BRs pelas rotas do SNV (DNIT) e de linhas com km só nas pontas (malha da Goinfra) |
| `datakit/common/direction.py` | Sentido dos radares e das placas: "crescente/decrescente" (ANTT, DNIT, DER-GO) vira rumo pela geometria com km; o sentido nominal de SP (Norte/Sul/Leste/Oeste) vira rumo pela via do OSM mais próxima |
| `datakit/street_check.py` | Lista de prefeitura com a coordenada noutro bairro: o ponto longe de toda via com o nome da rua que a fonte cita sai |
| `datakit/road_check.py` | Lista de rodovia (ANTT, DER-SP, planilha da PRF) com a coordenada errada: sai o radar longe da rodovia que a fonte cita e desmentido pelos vizinhos de km. O radar que o DER-SP lista duas vezes no mesmo km vira um só, na posição que se sustenta |
| `datakit/inmetro_status.py` | Radar ativo/inativo pela validade da aferição no Inmetro, nas BRs fora de concessão; radar confirmado sem limite (o PNCV do DNIT não traz) ganha a velocidade nominal do medidor; o DER-SP e a ANTT, com situação própria, só o limite que faltar, pelo km das planilhas deles, e o DER-SP perde o limite que o medidor do mesmo km desmente |
| `datakit/inmetro_addresses.py` | Medidores do Inmetro que só têm endereço: o ponto vem do cadastro de endereços do IBGE (`sources/cnefe.py`, "rua + número" ou cruzamento; `common/address.py` lê o texto), e o de "rua + número" vai da casa para a rua (`street_check.py`). A até 100 m de um radar conhecido só o confirma (`+INMETRO` na fonte, limite se faltava ou se o do OSM é maior); longe de todos vira radar novo, fonte `INMETRO` |
| `datakit/build_formats.py` | Radares em GeoJSON, KML e GPX a partir dos CSVs |
| `datakit/limit_lines.py` | Limites como trechos de via (`limites_trechos.csv`): junta as vias contíguas de mesmos atributos, corta do OSM o que um trecho oficial de direção compatível cobre (a até 50 m) e entrega as linhas ao pacote |
| `datakit/build_ufs.py` | `brasil/ufs.geojson`: contorno simplificado de cada UF (malha do IBGE) e a chave `ufs_geojson` do catálogo |
| `datakit/build_sqlite.py` | O pacote de cada UF num banco SQLite (`pardal-<UF>.sqlite.zst`, só na release; a entrada `sqlite` do catálogo): gravado das listas do pacote (`build_pack.py`), conferido contra os CSVs da geração e compactado (`build_catalog.py`). Também gera os bancos a partir dos CSVs já publicados (`python run.py datakit.build_sqlite --states ../estados ...`). Formato em [`docs/FORMATO_SQLITE.md`](../docs/FORMATO_SQLITE.md) |
| `scripts/publish.py` | Confere falhas, quedas e tamanhos e copia `data/dist/` (que já tem a estrutura `brasil/`, `estados/`, `catalogo.json`) para a raiz do repositório |
| `scripts/release.py` | Monta os anexos e a nota da release; `scripts/gps.py` (iGO, Garmin, TomTom), `scripts/changes.py` (o que mudou) e `scripts/quality.py` (medidas por estado) são as partes dela e do publish |
| `datakit/failures.py` | Registro das fontes que falharam na execução |

Cada download tenta 3 vezes quando a falha é passageira (conexão caiu, 5xx), com no máximo 20 s
para abrir a conexão. Um servidor que não abre conexão nem assim é dado como fora do ar pelo resto
da execução (as próximas requisições a ele falham na hora).

Cada fonte atualiza quando dá e, se falhar, fica como estava (`datakit/source_cache.py`): toda
leitura boa é guardada em `data/raw/fontes/<fonte>.pickle`, e quando a fonte falha (portal fora do
ar, mudança de formato, uma base interna da fonte que falhou, resultado vazio quando a cópia
tinha dados, ou mais de 10% e 20 itens a menos que ela, seja em radares, em radares com limite ou em
limites) o build usa essa cópia, registra um **aviso** (`warnings`, com a data da cópia) e as
outras fontes seguem normalmente. O aviso aparece no build e no `publish.py` mas não bloqueia a
publicação. O mesmo vale para as fontes que guardam arquivos: extratos do OSM, SNV, CNEFE, Inmetro
por UF e radares da CET.

Sem cópia guardada (fonte nunca lida com sucesso naquela máquina, ou cache do Actions apagado), o
último recurso é a **edição publicada** (`datakit/edition.py`): os radares e os limites oficiais que
a fonte tinha em `brasil/radares.csv` e `brasil/limites.csv` (pela coluna `source`; o código é o
nome da fonte no `OFFICIAL`, ou os de `SOURCE_CODES` do módulo). Também vira aviso. O build usa a
raiz deste repositório; `--edition <pasta>` aponta outra e `--no-edition` desliga. Só uma fonte sem
cópia **e** sem linhas na edição (fonte nova no primeiro dia, ou bases que não vão para os CSVs de
radares e limites, como os trechos da PRF) vira **falha**: é pulada, listada no fim do log e no
campo `failures` do `data/dist/catalogo.json`, e o `publish.py` não monta sem `--accept-failures`.
A exceção é o módulo com `OPTIONAL = True`, de uma cidade só: se ela não responder antes da primeira publicação, a geração do
país sai sem ela, com aviso.

O catálogo publicado tem, em `source_dates`, a data do dado de cada fonte: a do dia em que foi lida
com sucesso, que continua a mesma enquanto ela cai na cópia ou na edição. Passados 60 dias sem
leitura boa, o aviso ganha "ATENÇÃO: dado de N dias" (não bloqueia; a fonte pode ter mudado de
endereço).

Cada build grava `data/audit/juncoes_<UF>.csv` com todos os radares juntados (duplicatas entre
órgãos, OSM com oficial, OSM com OSM): distância, fontes, tipos, limites, sentido e situação dos
dois lados — para conferir as junções.

`python scripts/check_sources.py` testa, em segundos, se cada fonte responde de onde se está
rodando (útil antes de um build em máquina nova ou na nuvem).

O `publish.py` também escreve o `docs/QUALIDADE.md` (medidas por estado, refeitas dos arquivos montados;
`scripts/quality.py`). Com `--commit`, ele põe no commit só `brasil/`, `estados/`, `catalogo.json` e esse arquivo —
nunca outras mudanças pendentes no repositório.

O `publish.py` não monta os arquivos se:
- o build ainda está rodando ou caiu no meio (`data/dist/BUILD_EM_ANDAMENTO`, que o build cria
  ao começar e apaga ao terminar; sem opção para passar por cima: rode o build de novo),
- algum arquivo a publicar passa de 95 MB (o GitHub recusa acima de 100 MB; o build já registra
  isso como falha), inclusive o banco SQLite compactado de cada estado, que vai só na release,
- alguma fonte falhou no build (`--accept-failures` para montar assim mesmo), ou
- alguma contagem de algum estado caiu demais em relação ao `catalogo.json` já publicado, ou o estado ficou sem o
  banco SQLite que tinha (`--accept-drop`). Só barra a queda que passa da porcentagem **e** do mínimo de itens; arquivo
  que sai do catálogo conta como zero:

| Contagem | Queda máxima | Mínimo de itens perdidos |
|---|---|---|
| radares, limites, limites estimados, estruturas, limites por trecho | 5% | 50 |
| lombadas, pontos de atenção, câmeras de fiscalização | 10% | 20 |
| pedágios | 10% | 5 |
| trechos de radar portátil | 20% | 20 |
| trechos com buracos (levantamento mensal do DNIT) | 60% | 50 |
| trechos com acidentes de moto (ano da PRF) | 50% | 20 |

A queda da contagem de **radares** ainda é conferida no mapa, porque ela cai também quando sai uma repetição (o DER-SP listava
290 radares duas vezes, e o OSM dava a placa de aviso além do aparelho). O `publish.py` compara o `radares.csv` publicado com o
novo: conta como perdido o radar ativo sem nenhum outro, da mesma fonte e sem sentido oposto, a até 300 m. Se os perdidos ficam
dentro dos mesmos 5% ou 50, a queda vira aviso; se não, barra. A fonte tem de ser a mesma porque o radar do OSM na esquina não
substitui o que a prefeitura deixou de responder.

O banco SQLite de cada estado não precisa de trava própria de contagem: o build confere que ele tem, por tipo, o mesmo
número de registros dos CSVs da geração (e o `integrity_check`); se não tiver, o estado sai sem o banco e a falha
(`sqlite <UF>`) barra a publicação. O sha256 dele é conferido como o dos CSVs.

## Publicação automática

O workflow `.github/workflows/gerar-dados.yml` gera os dados todo dia numa máquina do GitHub
Actions. Dispara às 03:17 e às 09:17 em Brasília e só gera se ainda não houve uma execução
bem-sucedida no dia (UTC): se o build falhar ou o GitHub pular um disparo, o seguinte tenta de novo
(o GitHub também atrasa disparos agendados, às vezes em horas). Cada geração roda os testes e o build
completo; o que ela publica depende do modo (`scripts/routine.py mode`):

- **release**, todo dia: o `publish.py` monta na cópia de trabalho, sem commit, e o
  `release.py --release-only --skip-if-same --create` cria a release só se algum sha256 mudou em
  relação à última release;
- **commit**, uma vez por semana: na primeira geração agendada que passar a partir do domingo (00:00
  em Brasília), se o `catalogo.json` do repositório for de antes dele (se o domingo falhar, segunda
  tenta de novo, e assim por diante): o `publish.py --commit` faz o commit e o `release.py --push --create` o manda e
  cria a release;
- **recommit**: o mesmo, ainda que os dados não tenham mudado, quando o catálogo do repositório aponta para uma release que
  não existe;
- **none**: disparo à mão sem "publish" marcado, ou fora do repositório `murkiriel/pardal`: monta e
  confere, sem publicar.

O catálogo do repositório traz o endereço e o sha256 dos anexos da release da mesma geração: um sem o outro é publicação pela
metade. Por isso o commit sai por último, com os anexos montados e conferidos contra o catálogo e a etiqueta do dia livre; se
outro commit chegou ao repositório durante a geração, o dos dados vai em cima dele. A criação da release tenta 3 vezes; se
nem assim ela sair, a geração seguinte vê que falta (**recommit**) e refaz os dois.

À mão (Actions → Gerar dados → Run workflow), com "publish" marcado o modo é sempre commit, em
qualquer dia, mas sai uma release por dia: se a do dia já existe, o disparo para no começo e diz isso.
"accept_failures" e "accept_drop" passam as opções de mesmo nome ao `publish.py`. As
travas valem em todos os modos: fonte que falhou sem cópia guardada, estado que perdeu dados demais (a tabela acima) ou
arquivo acima de 95 MB mesmo compactado fazem o job falhar sem publicar nada. Dia sem dado novo (os
mesmos sha256) não vira commit nem release. O log do build, a auditoria das junções e o catálogo ficam
nos artefatos da execução por 30 dias.

As cópias das fontes (`data/raw/` sem os extratos do OSM) ficam no cache do Actions e são salvas
logo depois do build, mesmo quando o build ou a publicação falham. Com o build diário o cache é
usado todo dia; o GitHub só apaga um cache que fica 7 dias sem uso.

**Só a geração corrente é reproduzível.** O código, as actions (por SHA) e as
dependências (com hash) ficam travados, então dá para repetir a geração de hoje com o mesmo
ambiente; mas as entradas são lidas ao vivo (portais dos órgãos, extratos `-latest` da Geofabrik) e
não são arquivadas, e as cópias guardadas das fontes vivem só no cache do Actions, que o GitHub
apaga depois de 7 dias sem uso (cada build grava uma cópia nova e as antigas param de ser usadas).
Uma geração antiga não se refaz:
quem precisa do dado de uma data guarda a release dela (as diárias ficam 90 dias; as semanais, no
histórico do repositório e na release, para sempre).

Arquivo publicado acima de 95 MB (o GitHub recusa a partir de 100 MB) sai compactado: o build
grava `<arquivo>.gz` no lugar dele e o catálogo aponta para o `.gz`, com `bytes` e `sha256` do
compactado e `uncompressed_bytes` com o tamanho original (`build_brazil.compress_oversized`). Só se
nem compactado couber o build registra falha e o `publish.py` não monta.

Cada publicação vira também uma **release** (`dados-AAAA-MM-DD`), com a nota das contagens por
estado (e a diferença para a geração anterior) e os anexos `pardal-<UF>.zip`, `pardal-brasil.zip`,
`pardal-brasil-radares.zip`, `pardal-<UF>.sqlite.zst` (o banco de cada estado, nas gerações depois de 2026-11-11),
`catalogo.json` e `SHA256SUMS.txt`; cada zip leva o `LICENCA-DADOS.txt` (ODbL, ©
colaboradores do OpenStreetMap e as fontes do pacote). Vão ainda o `pardal-gps.zip` (os radares para iGO, Garmin e
TomTom, `scripts/gps.py`) e o `mudancas.csv` (o que mudou nos radares desde a release anterior, `scripts/changes.py`,
com o resumo na nota). Esses dois ficam fora do catálogo, e a falta de um deles vira aviso no log, sem segurar a
release (`scripts/release.py`; roda também
à mão depois de um `publish.py --commit`, com `--push --create`). O link
`https://github.com/Murkiriel/pardal/releases/latest/download/pardal-SP.zip` sempre aponta para a
versão mais recente. Releases com mais de 90 dias são apagadas, menos as semanais (as que foram
para o repositório) e a mais nova (`scripts/routine.py prune`).

Aviso de falha: uma geração agendada que falha ou é cancelada (é como termina o job que passa do
`timeout-minutes`) abre a issue "Geração falhando" no repositório (ou comenta nela, se já estiver aberta), com a data e
o link da execução; a primeira que passar comenta
e fecha a issue (job `notify`, `scripts/routine.py notify`). Disparos à mão não mexem nela.

Alerta de fonte parada: quando uma fonte cai numa cópia antiga, o build grava no `catalogo.json` do
build (`data/dist/`, não vai para o repositório) o campo `stale`, `[{"source", "copy_date", "reason"}]`,
junto do aviso (`failures.warn(..., copy_date=...)`). O job `generate` lê esse campo (`routine.py stale`)
e passa ao `notify` as fontes com cópia de 3 dias ou mais (`STALE_DAYS`); com elas a issue abre mesmo com a geração
verde e só fecha quando não há falha nem fonte parada. O corpo da issue diz o que está parado hoje e desde quando, e é
reescrito a cada geração, o que não manda aviso a ninguém; comentário novo só quando a lista muda ou a geração falha. As
notas da release já traziam os avisos, mas só nos dias com release.

**Publicação parada** (workflow `.github/workflows/vigia.yml`, `scripts/routine.py watch`, desde 24/12/2026). Os dois avisos acima
são um job da própria geração e só falam quando ela roda. Se o workflow estiver desligado, com erro no arquivo ou sem
disparar, nada falha e ninguém é avisado, enquanto a release velha continua no ar. O vigia é outro workflow, todo dia às
20:41 em Brasília, e olha só o resultado: com 3 dias (`STOPPED_DAYS`) sem release nova, abre a issue "Publicação parada". Ela diz
se o workflow da geração está ligado, como terminou a última execução agendada, o que conferir, em ordem, e o dia em que o GitHub
desliga os agendamentos (60 dias sem commit no repositório, o que para também o vigia; o commit semanal recomeça a conta). Lembra
uma vez por semana e fecha sozinha quando sai release nova. O limite veio das releases: nos 43 intervalos entre 08/11 e 24/12/2026,
a maior folga foi de 70,6 horas (19 a 22/11, uma falha que a outra issue já avisava) e a segunda, de 48,2. Ele fica acima das duas, e
o vigia não teria aberto nenhuma vez à toa.

As máquinas do Actions ficam nos EUA, e o DNIT, o Inmetro, a API de malhas do IBGE, a AGETO-TO, o DER-SE e a lista de radares do Rio (CET-Rio) não aceitam conexão de fora do Brasil
(o portal da ANTT às vezes devolve uma página de bloqueio, a página da Setran de Curitiba deixa a conexão
sem resposta em dias alternados, o www.gov.br, das páginas da PRF, corta a conexão de fora desde 21/11/2026, e a SIE-SC não
abre conexão para as máquinas do Actions desde 08/12/2026): o tráfego para esses servidores (`TUNNEL_HOSTS`), e só para eles,
sai por um túnel WireGuard com saída no Brasil. A configuração do túnel fica no segredo `MULLVAD_WG_CONF` do repositório
(Settings → Secrets and variables → Actions). Se o segredo faltar ou nenhum servidor responder (chave revogada, conta vencida), o
job avisa e segue sem ele: essas fontes caem nas cópias guardadas (ou na edição publicada). Para consertar, gere outra
configuração WireGuard na conta da Mullvad (servidor no Brasil) e troque o segredo.

**O servidor da VPN troca sozinho** (`scripts/tunnel.py`, desde 24/12/2026). De 08 a 10/12/2026 os sites passaram a barrar o
servidor da configuração: o túnel subia e saía por São Paulo, mas o IBGE respondia 403 (e o DER-MG, que usa a lista de municípios
dele, caía junto) e a PRF, o DER-SE e o DNIT não abriam conexão. Como a chave da conta vale em todos os servidores da Mullvad, o
passo do túnel abre cada site pelo servidor da configuração e, se mais de um não atender, tenta os outros do Brasil, começando
pelos de outro provedor. O log diz quantos sites abriram por servidor e quais ficaram fechados; se nenhum servidor basta, fica o
melhor, com aviso. No empate, cada dia ganha um provedor: em 27/12 os de Fortaleza não abriam Curitiba e os da Eisenia não abriam a
SIE-SC, e assim cada uma é lida dia sim, dia não. Um site com página que denuncia o bloqueio sem erro (a CET-Rio) tem a sua verificação em `CHECKS`.

## Correções à mão

`correcoes.csv` guarda o que alguém conferiu e a fonte ainda não diz: um alerta que o piloto marcou como errado no
app, um radar em que dois cadastros oficiais discordam. No fim da montagem de cada estado o build aplica as linhas dele
(`datakit/corrections.py`) e diz no log o que fez: o radar sai, ou troca de limite, situação, sentido ou tipo. A posição não se
corrige: radar posto no lugar errado sai. O código da fonte (`source`) continua o mesmo.

**A linha vale só para o radar como ele estava quando foi conferido**, com as colunas dele no `radares.csv`. Se a fonte mudar (o radar
sai, anda, muda de limite, de situação, de sentido ou de tipo, ou outra fonte passa a confirmá-lo), a linha deixa de valer sozinha, o
dado novo fica como veio e o aviso sai no log e nas notas da release, até alguém apagar a linha ou conferir de novo.

| Coluna | O que é |
|---|---|
| `id` | O `pardal_id` do alerta exportado pelo app: a regra do id estável (`docs/FORMATO_SQLITE.md`) sempre com a fonte e a posição, a coluna "Sem id da fonte", que é o que o CSV traz. Tem de bater com a própria linha, o que pega erro de cópia |
| `uf` e `lat`, `lng`, `kind`, `limit_kmh`, `source`, `active`, `direction_deg` | O estado e o radar como estava publicado |
| `action`, `value` | `remove` (ali não há radar; `value` vazio) ou o campo a trocar e o valor certo: `limit_kmh`, `active` (`0`: existiu e foi desligado), `direction_deg` ou `kind`. `value` vazio apaga o limite ou o sentido. Dois campos do mesmo radar: duas linhas |
| `reason` | A prova, em poucas palavras: "placa de 40 na pista", "estudo técnico de 2026: 40" |
| `date` | O dia da revisão (AAAA-MM-DD) |
| `confirmed_by` | `ON_SITE` (visto no local) ou `DOCUMENT` (documento do órgão); nunca o nome de alguém |

Para revisar um alerta:

1. No arquivo que o app exporta, pegue o `pardal_id` e o estado.
2. `python run.py datakit.corrections --uf SP --id <pardal_id>` imprime a linha do radar na edição publicada, com a ação em branco. Se
   não achar, o radar já mudou; `--near=LAT,LNG` mostra os que estão em volta.
3. Confira. Alerta marcado é relato, não prova: vale o que se viu no local ou o que o órgão publica. Na dúvida, não corrija.
4. Complete a linha, cole no fim do `correcoes.csv` e rode os testes. Linha com erro (id que não bate, limite que não existe em placa,
   motivo ou data faltando, nome no lugar de quem confirmou) para os testes e o build, em vez de ser pulada em silêncio.

**O arquivo exportado pelo app não entra no repositório**: ele diz onde a moto estava, quando e a que velocidade. Aqui entra só a linha
revista, sem nome, hora nem caminho.

## Convenções

**Idioma**

- Nomes de arquivos e pastas de dados (publicados e intermediários): português, sem acento, sem
  espaço (`radares.csv`, `limites_estimados.csv`, `estados/GO/`).
- Código: nomes de variáveis, funções, classes, módulos e pastas de código em inglês
  (`publish.py`, `BuildContext`, `merge_cameras`); siglas como são (`dnit`, `cet_sp`, `der_go`).
  Opções de linha de comando também (`--accept-drop`).
- Formato dos dados: colunas dos CSVs, valores (`FIXED`, `BRIDGE`, `OSM:class`) e chaves do JSON
  em inglês.
- Comentários, docstrings, documentação, mensagens de log e de erro, notas das releases, nomes dos
  passos do workflow e mensagens de commit: português.

**Versão do formato (`schema`)**

O `catalogo.json` e o `manifesto.json` de cada pacote têm o campo `schema`, a versão do formato.
Ela sobe quando muda algo que um leitor feito para a versão anterior não entenderia: uma chave
ou coluna renomeada ou removida, um nome ou caminho de arquivo que muda, um valor que muda de
significado. Não sobe quando só entram dados novos, ou chaves e colunas novas que um leitor
antigo pode ignorar. Numa mudança que exige subir a versão, primeiro o gerador passa a escrever
o formato novo junto com o antigo, depois quem lê (o app) passa a usar o novo, e só então o
antigo sai e a versão sobe.

## Mais

- `FONTES.md` — investigação das fontes: o que entrou, o que foi medido e descartado.
- `PENDENCIAS.md` — o que ainda falta e o que destrava cada item.
- Licença do código: MIT (`LICENSE`). Os dados gerados seguem a ODbL 1.0 (ver README da raiz).
