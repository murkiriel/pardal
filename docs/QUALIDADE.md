# Qualidade dos radares

Números da edição de 01/01/2027. Este arquivo é escrito pelo gerador a cada publicação no repositório, a partir dos próprios arquivos publicados (`gerador/scripts/quality.py`): quem quiser refaz a conta.

## Por estado

Só radares ativos.

| UF | Radares | Com limite | Com sentido | Duas fontes ou mais | Só OpenStreetMap | Só pelo endereço | Fora do OpenStreetMap |
|---|---|---|---|---|---|---|---|
| AC | 5 | 20% | 0% | 0% | 0% | 0% | 100% |
| AL | 92 | 91% | 11% | 11% | 34% | 0% | 55% |
| AM | 20 | 100% | 0% | 15% | 30% | 40% | 55% |
| AP | 8 | 100% | 0% | 0% | 0% | 62% | 100% |
| BA | 638 | 85% | 6% | 17% | 34% | 6% | 50% |
| CE | 687 | 80% | 2% | 20% | 62% | 5% | 21% |
| DF | 2.493 | 45% | 1% | 6% | 5% | 0% | 89% |
| ES | 234 | 94% | 42% | 11% | 48% | 1% | 41% |
| GO | 1.314 | 96% | 52% | 7% | 19% | 6% | 74% |
| MA | 168 | 89% | 8% | 6% | 57% | 4% | 37% |
| MG | 2.391 | 85% | 6% | 12% | 41% | 5% | 49% |
| MS | 240 | 95% | 8% | 5% | 29% | 29% | 65% |
| MT | 308 | 96% | 28% | 6% | 31% | 26% | 62% |
| PA | 133 | 100% | 28% | 14% | 39% | 17% | 47% |
| PB | 267 | 99% | 21% | 22% | 31% | 6% | 58% |
| PE | 506 | 84% | 4% | 17% | 34% | 3% | 51% |
| PI | 68 | 74% | 9% | 6% | 49% | 22% | 46% |
| PR | 1.515 | 94% | 9% | 23% | 41% | 14% | 39% |
| RJ | 1.145 | 92% | 6% | 8% | 61% | 1% | 31% |
| RN | 140 | 84% | 39% | 15% | 33% | 4% | 52% |
| RO | 85 | 71% | 8% | 16% | 28% | 16% | 69% |
| RR | 32 | 100% | 0% | 34% | 31% | 25% | 34% |
| RS | 785 | 86% | 10% | 17% | 54% | 16% | 33% |
| SC | 970 | 94% | 17% | 33% | 41% | 12% | 37% |
| SE | 277 | 89% | 3% | 8% | 31% | 1% | 61% |
| SP | 5.001 | 82% | 22% | 25% | 35% | 15% | 42% |
| TO | 135 | 99% | 13% | 7% | 16% | 14% | 77% |
| **Brasil** | 19.657 | 82% | 15% | 16% | 35% | 9% | 51% |

## Como ler

- **Com limite**: o radar tem a velocidade em `limit_kmh`. Avanço de sinal não mede velocidade e costuma ficar sem.
- **Com sentido**: `direction_deg` preenchido. Vazio quer dizer os dois sentidos ou sentido desconhecido.
- **Duas fontes ou mais**: duas listas independentes põem o radar ali. É o sinal mais forte de que ele existe.
- **Só OpenStreetMap**: ninguém oficial confirma, o que não quer dizer que esteja errado.
- **Só pelo endereço** (`source=INMETRO`): o aparelho tem aferição em dia, mas a posição vem do endereço. Medida nas cinco capitais que publicam a coordenada: 23 m do lugar na mediana e até 100 m em 89% dos casos.
- **Fora do OpenStreetMap**: o que um aplicativo que só usa o OpenStreetMap não avisaria.

## Comparação com o OpenStreetMap sozinho

Dos 19.657 radares ativos, 12.839 estão em alguma fonte além do OpenStreetMap, e 10.022 deles (78%) não estão no OpenStreetMap: não há nele um radar a até 30 m. No outro sentido, 6.818 radares vêm só do OpenStreetMap.

## Posição: onde o OpenStreetMap também marcou um radar

Quem mapeia no OpenStreetMap vê o radar na rua. Aqui, para cada fonte: quantos radares dela têm um radar do OpenStreetMap a até 500 m e, desses, em quantos os dois estão no mesmo lugar (até 50 m).

| Fonte | Radares ativos | Com radar do OSM por perto | Desses, no mesmo lugar |
|---|---|---|---|
| CET-SP | 908 | 784 | 87% |
| CURITIBA | 308 | 264 | 84% |
| PMF | 196 | 162 | 78% |
| EPTC | 101 | 68 | 78% |
| DER-SP | 1.206 | 460 | 75% |
| DNIT | 1.398 | 671 | 75% |
| DER-PE | 170 | 67 | 73% |
| INMETRO | 3.149 | 1.409 | 73% |
| TRANSALVADOR | 102 | 56 | 71% |
| ANTT | 927 | 530 | 71% |
| DER-GO | 805 | 123 | 68% |
| BHTRANS | 360 | 281 | 49% |
| PCR | 79 | 30 | 37% |
| RIO | 319 | 152 | 34% |
| DETRAN-DF | 2.333 | 702 | 28% |
| DER-MG | 564 | 109 | 20% |

Número baixo não diz quem está errado, nem que os dois são o mesmo radar. Diz onde a posição merece menos confiança e onde vale conferir: o radar que vem só de uma fonte do fim da lista. Há motivos conhecidos: o cadastro do Detran-DF é de 2019; o DER-MG publica só a rodovia e o km; o Rio, só o endereço.

Com menos de 30 casos por perto, sem percentagem: AGETO-TO, DER-SE, DETRAN-MA, JOINVILLE, JUIZ-DE-FORA, MOGI-SP, PMJP, PRF, SANTO-ANDRE, SEINFRA-BA, SEMTRAN-PVH.

## Quando cada fonte foi lida

Data da última leitura boa. Fonte fora do ar fica com a cópia, e a data não anda. A data é a da leitura, não a do cadastro: um órgão pode publicar hoje um arquivo de anos atrás (o do Detran-DF é de 2019).

| Última leitura | Fontes |
|---|---|
| 08/12/2026 | ANTT placas, ANTT placas (trechos) |
| 23/12/2026 | ANTT, ANTT (pedágios) |
| 31/12/2026 | RIO |
| 01/01/2027 | AGETO-TO, BHTRANS, BHTRANS (outras câmeras), CET-SP, CET-SP (outras câmeras), CET-SP limites, CET-SP limites (linhas), Curitiba (outras câmeras), DER-GO, DER-MG, DER-PE, DER-SE, DER-SP, DETRAN-DF, DETRAN-MA, DNIT, DNIT (buracos, ICM), EPTC, JOINVILLE, JUIZ-DE-FORA, MOGI-SP, PRF (acidentes com moto), PRF (multas de velocidade), PRF (radares das concessões), PRF (trechos de radar portátil), Rio trechos, Rio trechos (linhas), SANTO-ANDRE, SANTO-ANDRE (outras câmeras), SEINFRA-BA, SEMTRAN-PVH, SIE-SC (radar portátil), TRANSALVADOR, capitais |

## Radares por fonte

Um radar com duas fontes conta nas duas.

| Fonte | Radares ativos |
|---|---|
| OSM | 9.635 |
| INMETRO | 3.149 |
| DETRAN-DF | 2.333 |
| DNIT | 1.398 |
| DER-SP | 1.206 |
| ANTT | 927 |
| CET-SP | 908 |
| DER-GO | 805 |
| DER-MG | 564 |
| BHTRANS | 360 |
| RIO | 319 |
| CURITIBA | 308 |
| PMF | 196 |
| DER-PE | 170 |
| DER-SE | 149 |
| JOINVILLE | 104 |
| TRANSALVADOR | 102 |
| EPTC | 101 |
| PCR | 79 |
| SEINFRA-BA | 78 |
| PMJP | 76 |
| AGETO-TO | 58 |
| SANTO-ANDRE | 52 |
| PRF | 45 |
| SEMTRAN-PVH | 37 |
| DETRAN-MA | 33 |
| MOGI-SP | 33 |
| JUIZ-DE-FORA | 17 |

## O que estes números não dizem

- **Quantos radares faltam.** Não há um cadastro nacional com coordenada contra o qual conferir. O radar que nenhuma fonte publica não está aqui, e não há como contar o que não se vê.
- **Se cada radar está no lugar.** Não houve conferência em campo. As listas oficiais têm erros de coordenada; o gerador tira o que consegue provar que está errado (`gerador/FONTES.md`).
- **Estados com pouca fonte.** Em AC, AL, AM, AP, ES, MS, MT, PA, PI, RN, RR, só há lista federal, além do OpenStreetMap: os radares estaduais e municipais desses estados são os que mais devem faltar.
