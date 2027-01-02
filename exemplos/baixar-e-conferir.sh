#!/usr/bin/env bash
# Baixa o pacote de um estado da release mais recente, confere o sha256 e abre.
#   ./baixar-e-conferir.sh GO
set -euo pipefail
uf=${1:?uso: baixar-e-conferir.sh UF (ex.: GO)}
base=https://github.com/Murkiriel/pardal/releases/latest/download

curl -sSfL -O "$base/pardal-$uf.zip" -O "$base/SHA256SUMS.txt"
sha256sum -c --ignore-missing SHA256SUMS.txt      # para aqui se o arquivo não conferir
unzip -o -q "pardal-$uf.zip"
echo "radares (linhas, com o cabeçalho): $(wc -l < "$uf/radares.csv")"
echo "arquivos em $uf/:"
ls "$uf"
