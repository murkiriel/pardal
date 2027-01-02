# Para quem faz app de alerta

Sugestões para usar os arquivos num aplicativo que avisa o motorista, tiradas do que funciona nos apps de alerta
que já existem:

- **Baixe por estado e confira.** O `catalogo.json` traz, por estado, cada arquivo com `bytes`, `sha256` e a data de
  geração (`built_at`). Baixe só quando o `sha256` mudar e confira o arquivo antes de trocar o que o aparelho já tem; assim
  o app funciona sem internet e não fica com um arquivo pela metade. Mostre ao usuário quando a base estiver velha.
- **Avise pela distância na rota, não por raio.** Com rota, projete os radares sobre ela antes de sair e avise o
  próximo à frente pela distância ao longo da rota (uns 500 m): o radar de uma rua paralela ou de um viaduto não
  dispara. Sem rota, use um raio pequeno e só os radares à frente do veículo.
- **Sentido.** Quando `direction_deg` vem preenchido, ignore o radar se o rumo do veículo diferir dele em mais de
  60°, mas só com o GPS preciso (precisão de 15 m ou melhor) e em movimento: parado ou com GPS ruim, o rumo não é
  confiável. Vazio = avisar nos dois sentidos (vazio pode ser "os dois sentidos" ou "sentido desconhecido"; ver
  "Sentido do radar").
- **Escolha os pacotes pela posição.** O `brasil/ufs.geojson` traz o contorno de cada estado (simplificado: erra até ~3 km
  na divisa). Ache o estado pelo ponto dentro do polígono; a menos de ~5 km de uma divisa, ou fora de todos os polígonos (mar,
  ponte), tenha também os pacotes vizinhos. Em vez de baixar o `brasil/` inteiro, baixe só o estado onde o usuário está e os
  vizinhos da rota.
- **Limite pela via, não pelo ponto.** O `limites_trechos.csv` do estado (no zip da release, entrada `limit_lines` do
  catálogo) traz o trecho da via com o limite: encaixe a posição
  (GPS) no trecho mais perto cuja direção combine com o rumo do veículo (diferença de até uns 30°, e, onde `direction_deg`
  vier preenchido, só o trecho do seu sentido: a linha vem desenhada no sentido do trânsito). Com mais de um trecho a poucos
  metros (vias paralelas, marginal, viaduto), prefira a fonte oficial (`ANTT`, `RIO`, `CET-SP`) ao `OSM`, o valor sinalizado
  (`estimated=0`) ao estimado (`estimated=1`), e mantenha o trecho em que você já estava enquanto ele ainda combinar (evita
  alternar de via a cada leitura do GPS). `highway` e `oneway` ajudam a desempatar quando o app sabe a classe da via. Onde
  não há trecho (estados sem arquivo, vias sem limite nem estimativa), use os pontos do `limites.csv` como antes.
- **Grupos de alerta que o usuário liga e desliga:** radar de velocidade (`FIXED`, `SECTION`), avanço de sinal
  (`RED_LIGHT`), perigos na via (lombadas, buracos, passagens de nível, curvas), pontos de atenção (pedágio, área
  escolar, travessia de animais, radar portátil) e câmeras de outras infrações (`cameras_fiscalizacao.csv`: faixa exclusiva,
  conversão proibida, rodízio; por `kind`).
- **Confie mais no radar com duas fontes.** `source` com `+` é o sinal mais forte. Radar que vem de uma fonte só tem a posição
  tão boa quanto a lista dela: a tabela de posição do [QUALIDADE.md](QUALIDADE.md#posição-onde-o-openstreetmap-também-marcou-um-radar)
  mostra em quais isso é menos certo.
- **Fale pouco.** Dois avisos por radar (longe e perto) bastam, e silêncio se o veículo já estiver abaixo do limite;
  `active = 0` não deve avisar.
- **Atualize só o que mudou.** O anexo `mudancas.csv` da release diz os radares novos, retirados, movidos e alterados desde a
  anterior ([formato](FORMATO.md#arquivos-que-vão-só-na-release)); para sincronizar, o `sha256` do catálogo continua sendo o
  que vale.
